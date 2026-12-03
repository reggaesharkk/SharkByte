"""Measure controlled offline Clifford cases, external Stim, and two v2 encodings."""
import argparse
import cProfile
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import pstats
import random
import statistics
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
SEED = 7514
SHOTS = 1024
SCHEMA = "sharkbyte-offline-clifford-request/v2"
POLICY = "sharkbyte-clifford-offline-bounded/v1"
CORPUS = (
    ("cluster-chain", 6, 0), ("cluster-chain", 64, 0), ("cluster-chain", 256, 0),
    ("dense-quadratic-phase", 6, 0), ("dense-quadratic-phase", 24, 0),
    ("dense-quadratic-phase", 32, 0), ("dense-quadratic-phase", 33, 0),
    ("repeated-expand-contract", 6, 16), ("repeated-expand-contract", 64, 8),
    ("repeated-expand-contract", 128, 4),
    ("seeded-mixed-clifford", 6, 256), ("seeded-mixed-clifford", 64, 512),
    ("seeded-mixed-clifford", 192, 1024),
    ("long-adjacent-cancellations", 6, 64), ("long-adjacent-cancellations", 128, 1450),
    ("nonzero-basis-signed", 6, 0), ("nonzero-basis-signed", 120, 0),
    ("seeded-inverse-roundtrip", 6, 128), ("seeded-inverse-roundtrip", 96, 1000),
    ("seeded-inverse-roundtrip", 256, 1500),
    ("over-width-control", 1001, 0),
)
PROFILE_CASES = {
    ("cluster-chain", 256), ("dense-quadratic-phase", 32), ("repeated-expand-contract", 128),
    ("seeded-mixed-clifford", 192), ("long-adjacent-cancellations", 128),
    ("nonzero-basis-signed", 120), ("seeded-inverse-roundtrip", 256),
}


def require(predicate, message):
    if not predicate:
        raise RuntimeError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(path):
    return sha(path.read_bytes())


def measure(operation):
    start = perf_counter_ns()
    result = operation()
    return perf_counter_ns() - start, result


def cz(left, right):
    return (["h", [right]], ["cx", [left, right]], ["h", [right]])


def choose_gate(rng, n):
    op = rng.choice(("h", "x", "z", "cx"))
    return [op, rng.sample(range(n), 2 if op == "cx" else 1)]


def make_case(family, n, length):
    # New RNG per case; time and previous cases cannot affect any gate list.
    rng = random.Random(SEED ^ (n << 16) ^ length)
    gates = []
    basis = 0
    if family in ("cluster-chain", "dense-quadratic-phase"):
        gates = [["h", [i]] for i in range(n)]
        edges = ((i, i + 1) for i in range(n - 1)) if family == "cluster-chain" else (
            (i, j) for i in range(n) for j in range(i + 1, n))
        for left, right in edges:
            gates.extend(cz(left, right))
    elif family == "repeated-expand-contract":
        basis = (1 << (n - 1)) | 1
        gates = ([["h", [i]] for i in range(n)] +
                 [["h", [i]] for i in reversed(range(n))]) * length
    elif family == "seeded-mixed-clifford":
        basis = rng.getrandbits(n) | 1
        gates = [choose_gate(rng, n) for _ in range(length)]
    elif family == "long-adjacent-cancellations":
        basis = rng.getrandbits(n) | 1
        for i in range(length):
            a = i % n
            gate = [["h", [a]], ["x", [a]], ["z", [a]], ["cx", [a, (a + 1) % n]]][i % 4]
            gates.extend((gate, gate))
    elif family == "nonzero-basis-signed":
        basis = sum(1 << i for i in range(0, n, 3))
        # Force one negative global sign before expanding and entangling.
        gates = [["z", [0]], *[["h", [i]] for i in range(0, n, 2)],
                 *[["cx", [i, i + 1]] for i in range(0, n - 1, 2)]]
    elif family == "seeded-inverse-roundtrip":
        basis = rng.getrandbits(n) | 1
        forward = [choose_gate(rng, n) for _ in range(length)]
        gates = [*forward, *reversed(forward)]  # Every admitted primitive is self-inverse.
    elif family != "over-width-control":
        raise ValueError("unknown Clifford benchmark family")
    wires = [n - 1, 0, n // 2, 1]
    return {
        "schema": SCHEMA, "policy": POLICY,
        "circuit": {"qubits": n, "initial_basis": basis, "gates": gates},
        "amplitude_queries": sorted({0, basis, basis ^ 1, (1 << n) - 1}),
        "probability_queries": [{"wires": wires, "outcome": out} for out in (0, 1, 15)],
    }


def resource_error(exc):
    text = str(exc).lower()
    return any(part in text for part in ("limit", "budget", "work", "too many",
                                        "too large", "allowed range", "outside admitted", "outside the admitted"))


def expected_stop(operation, resource=False):
    start = perf_counter_ns()
    try:
        operation()
    except (ValueError, RuntimeError, OSError) as exc:
        if resource and not resource_error(exc):
            raise
        return {"status": "RESOURCE_REFUSAL" if resource else "PARSE_REFUSAL",
                "elapsed_ns": perf_counter_ns() - start, "error_type": type(exc).__name__,
                "diagnostic": str(exc)}
    raise RuntimeError("Expected a bounded refusal, not successful processing")


def affine_state(request):
    from tools.clifford_affine import run
    circuit = request["circuit"]
    return run(circuit["qubits"], circuit["gates"], basis=circuit["initial_basis"])


def check_small_exact(request, state):
    from sharkbyte_alpha.quantum_exact import exact_state
    circuit = request["circuit"]
    n = circuit["qubits"]
    if n > 6 or len(circuit["gates"]) > 256:
        return None
    values, h = exact_state({"n": n, "gates": circuit["gates"],
                             "initial_basis": circuit["initial_basis"]})
    expanded = state.enumerate_dense()
    require(len(values) == len(expanded) == 1 << n, "Different small exhaustive state sizes")
    for basis, (num, (sign, rank)) in enumerate(zip(values, expanded)):
        ok = (num == 0) if sign == 0 else (num * sign > 0 and (num * num << rank) == 1 << h)
        require(ok, f"Phase 3 exact signed amplitude disagreement at basis {basis}")
    return {"checked_every_signed_amplitude": len(values), "phase3_h_count": h,
            "exact_numerator_vector_sha256": sha(canonical(values)),
            "affine_signed_vector_sha256": sha(canonical(expanded))}


def ordered_wires(request):
    return request["probability_queries"][0]["wires"]


def frequency_check(samples, expected):
    require(len(samples) == SHOTS, "Unexpected shot count")
    bins = [0] * len(expected)
    for sample in samples:
        require(type(sample) is int and 0 <= sample < len(bins), "Invalid terminal outcome")
        bins[sample] += 1
    eps = math.sqrt(math.log(2 * len(bins) / 1e-6) / (2 * SHOTS))
    max_error = 0.0
    for i, (num, exponent) in enumerate(expected):
        require(num != 0 or bins[i] == 0, "Sample outside the common analytic support")
        max_error = max(max_error, abs(bins[i] / SHOTS - num / (1 << exponent)))
    require(max_error <= eps, "Terminal samples failed conservative empirical sanity check")
    return {"counts": bins, "maximum_frequency_delta": max_error, "sanity_epsilon": eps}


def check_verified(result):
    require(isinstance(result, dict) and result.get("status") == "VERIFIED",
            "Independent certificate replay did not return VERIFIED")


def parse_json_v2(payload):
    from tools.clifford_contract_v2 import parse_certificate
    return parse_certificate(payload)


def profile_call(operation):
    profile = cProfile.Profile()
    started = perf_counter_ns()
    result = profile.runcall(operation)
    elapsed = perf_counter_ns() - started
    stats = pstats.Stats(profile)

    def file_identity(file):
        if file.startswith(str(ROOT) + "/"):
            return Path(file).relative_to(ROOT).as_posix()
        return Path(file).name

    records = []
    for (file, line, function), (primitive, all_calls, internal, cum, _) in stats.stats.items():
        records.append({"file": file_identity(file), "line": line, "function": function,
                        "primitive_calls": primitive, "calls": all_calls,
                        "self_seconds": internal, "cumulative_seconds": cum})
    return {
        "instrumented_wall_ns": elapsed, "pstats_total_internal_seconds": stats.total_tt,
        "primitive_calls": stats.prim_calls, "total_calls": stats.total_calls,
        "top_by_self": sorted(records, key=lambda r: (-r["self_seconds"], r["function"]))[:12],
        "top_by_cumulative":
            sorted(records, key=lambda r: (-r["cumulative_seconds"], r["function"]))[:12],
    }, result


def run_affine(request, seed):
    from tools.clifford_contract_v2 import build_certificate, verify
    from tools.clifford_binary_v2 import decode, encode
    stages = {}

    def take(name, operation):
        stages[name], result = measure(operation)
        return result

    state = take("affine_producer", lambda: affine_state(request))
    wires = ordered_wires(request)
    probs = take("affine_marginal_three", lambda: [
        state.probability(wires, q["outcome"]) for q in request["probability_queries"]])
    amps = take("affine_signed_amplitude_selected", lambda: [
        state.amplitude(basis) for basis in request["amplitude_queries"]])
    samples = take("affine_sample_terminal", lambda: state.sample(wires, SHOTS, seed))
    cert = take("v2_build_certificate", lambda: build_certificate(request, state))
    jbytes = take("json_v2_serialize", lambda: canonical(cert))
    bbytes = take("binary_v2_encode", lambda: encode(cert))
    # Alternate wire parsing order; replay independently verifies each object
    # bound to the same original request. Decoding alone never earns VERIFIED.
    paths = ("json", "binary") if seed % 2 == 0 else ("binary", "json")
    for name in paths:
        serialized, parser = (jbytes, parse_json_v2) if name == "json" else (bbytes, decode)
        decoded = take(f"{name}_v2_parse_and_validate", lambda: parser(serialized))
        require(decoded == cert, "v2 encodings disagree on the semantic certificate object")
        verified = take(f"{name}_v2_independent_replay", lambda: verify(decoded, request))
        check_verified(verified)
    values = {"state": state, "probabilities": probs, "amplitudes": amps,
              "samples": samples, "certificate": cert, "json_bytes": jbytes, "binary_bytes": bbytes}
    return stages, values


def run_stim(request, seed):
    from tools.benchmark_clifford_affine import build_tableau, load_stim, stim_probability, translate
    stim, numpy = load_stim()
    circuit = request["circuit"]
    wires = ordered_wires(request)
    stages = {}

    def take(name, operation):
        stages[name], result = measure(operation)
        return result

    converted = take("stim_translate", lambda: translate(stim, circuit))
    state = take("stim_tableau_execute", lambda: build_tableau(stim, circuit, converted, seed))
    probs = take("stim_marginal_three", lambda: [
        stim_probability(state, wires, q["outcome"]) for q in request["probability_queries"]])

    def compile_sampler():
        measured = converted.copy()
        measured.append("M", wires)
        return measured.compile_sampler(seed=seed)

    sampler = take("stim_compile_sampler", compile_sampler)
    rows = take("stim_sample_bulk", lambda: sampler.sample(SHOTS))
    require(rows.shape == (SHOTS, len(wires)) and rows.dtype == numpy.bool_, "Unexpected shot output")
    samples = take("stim_sample_output_conversion", lambda: [
        sum(int(value) << k for k, value in enumerate(row)) for row in rows])
    return stages, {"probabilities": probs, "samples": samples, "state": state}


def summaries(raw):
    names = raw[0]["stages_ns"].keys()
    require(all(r["stages_ns"].keys() == names for r in raw), "Inconsistent stage keys")
    result = {}
    for name in names:
        recorded = [r["stages_ns"][name] for r in raw]
        require(all(type(n) is int and n > 0 for n in recorded), "Nonpositive benchmark observation")
        result[name] = {"median_ns": statistics.median(recorded), "min_ns": min(recorded),
                        "max_ns": max(recorded)}
    return result


def inventory_v1(request, state):
    from tools.clifford_research import make_certificate
    from tools.clifford_certificate import canonical as canonical_v1, verify
    circuit = request["circuit"]
    cert = make_certificate(circuit, state, amplitude_queries=request["amplitude_queries"],
                            probability_queries=[(q["wires"], q["outcome"])
                                                 for q in request["probability_queries"]])
    check_verified(verify(cert, circuit))
    payload = canonical_v1(cert)
    return {"complete_bytes": len(payload), "sha256": sha(payload),
            "scope": "complete v1 certificate with same circuit and selected claims"}


def benchmark_admitted(family, n, request, trials):
    from tools.clifford_binary_v2 import decode
    from tools.clifford_contract_v2 import verify
    from tools.benchmark_clifford_affine import stim_probability
    raw = []
    warm = None
    baselines = None
    exact_small = None
    expected = None
    wire_cases = ordered_wires(request)
    for index in range(-1, trials):
        seed = SEED + index + 1
        order = ("affine", "stim") if index % 2 == 0 else ("stim", "affine")
        stages = {}
        for kind in order:
            timed, values = run_affine(request, seed) if kind == "affine" else run_stim(request, seed)
            stages.update(timed)
            if kind == "affine":
                affine = values
            else:
                stim = values
        require(affine["probabilities"] == stim["probabilities"], "Stim selected marginal disagreement")
        if index == -1:
            expected = [affine["state"].probability(wire_cases, i) for i in range(1 << len(wire_cases))]
            actual = [stim_probability(stim["state"], wire_cases, i) for i in range(len(expected))]
            require(expected == actual, "Stim full measured marginal disagreement outside timing")
            exact_small = check_small_exact(request, affine["state"])
            if family in ("repeated-expand-contract", "long-adjacent-cancellations",
                          "seeded-inverse-roundtrip"):
                require(affine["state"].rank == 0
                        and affine["state"].amplitude(request["circuit"]["initial_basis"]) == (1, 0),
                        "Round trip did not recover the original positive basis ket")
            baselines = affine
        else:
            require(baselines["json_bytes"] == affine["json_bytes"]
                    and baselines["binary_bytes"] == affine["binary_bytes"],
                    "Certificate bytes changed between repeated identical workloads")
        measured = {
            "index": index, "seed": seed, "backend_order": order, "stages_ns": stages,
            "affine_shots": frequency_check(affine["samples"], expected),
            "stim_shots": frequency_check(stim["samples"], expected),
        }
        if index == -1:
            warm = measured
        else:
            raw.append(measured)

    state, cert = baselines["state"], baselines["certificate"]
    output = {
        "status": "PASS", "support_rank": state.rank,
        "small_phase3_exact": exact_small, "selected_affine_signed_amplitudes": baselines["amplitudes"],
        "exact_common_dyadic_marginal_by_outcome": expected,
        "json_v1_baseline": inventory_v1(request, state),
        "json_v2": {"complete_bytes": len(baselines["json_bytes"]), "sha256": sha(baselines["json_bytes"])},
        "binary_v2": {"complete_bytes": len(baselines["binary_bytes"]), "sha256": sha(baselines["binary_bytes"])},
        "warmup": warm, "timed_trials": raw, "stage_summaries": summaries(raw),
    }
    if (family, n) in PROFILE_CASES:
        affine_profile, profiled_state = profile_call(lambda: affine_state(request))
        require(profiled_state == state, "Profiled producer differed from measured producer")
        checker_profile, result = profile_call(lambda: verify(cert, request))
        check_verified(result)
        output["separate_cprofile_runs"] = {"producer": affine_profile, "independent_checker": checker_profile}
    if family == "cluster-chain" and n == 6:
        jbytes, bbytes = baselines["json_bytes"], baselines["binary_bytes"]
        output["parse_refusals"] = {
            "json_duplicate_member": expected_stop(lambda: parse_json_v2(b'{"schema":0,' + jbytes[1:])),
            "json_noncanonical_suffix": expected_stop(lambda: parse_json_v2(jbytes + b" ")),
            "binary_truncated": expected_stop(lambda: decode(bbytes[:-1])),
            "binary_trailing_byte": expected_stop(lambda: decode(bbytes + b"\x00")),
        }
    return output


def run_case(family, n, length, trials):
    from tools.clifford_contract_v2 import build_certificate
    request = make_case(family, n, length)
    case = {
        "family": family, "qubits": n, "generator_length": length,
        "initial_basis": request["circuit"]["initial_basis"], "gate_count": len(request["circuit"]["gates"]),
        "hadamard_count": sum(op == "h" for op, _ in request["circuit"]["gates"]),
        "request_sha256": sha(canonical(request)), "queries": {k: request[k] for k in
            ("amplitude_queries", "probability_queries")},
    }
    if (family, n) in {("over-width-control", 1001), ("dense-quadratic-phase", 33)}:
        case["status"] = "EXPECTED_RESOURCE_REFUSAL"
        case["attempts"] = {
            "producer": expected_stop(lambda: affine_state(request), resource=True),
            "v2_contract": expected_stop(lambda: build_certificate(request), resource=True),
        }
        return case
    try:
        case.update(benchmark_admitted(family, n, request, trials))
    except (RuntimeError, ValueError) as exc:
        if not resource_error(exc):
            raise
        case.update(status="UNEXPECTED_RESOURCE_REFUSAL", diagnostic=str(exc),
                    error_type=type(exc).__name__)
    return case


def source_hashes():
    return {name: identity(ROOT / name) for name in (
        "sharkbyte_alpha/quantum_exact.py", "tools/benchmark_clifford_affine.py",
        "tools/benchmark_clifford_contract_v2.py", "tools/clifford_affine.py",
        "tools/clifford_certificate.py", "tools/clifford_research.py",
        "tools/clifford_contract_v2.py", "tools/clifford_binary_v2.py",
    )}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=6)
    parser.add_argument("--smoke", action="store_true", help="only run the small cluster and refusal controls")
    args = parser.parse_args()
    if not 6 <= args.trials <= 24 or args.trials % 2 or args.output.exists():
        parser.error("choose 6–24 even trials and a new output path")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from importlib import import_module
    from tools.benchmark_clifford_affine import load_stim
    stim, numpy = load_stim()
    native_stim_module = import_module(stim.TableauSimulator.__module__)
    hashes = source_hashes()
    # Keep the known resource-stop controls in both smoke and full outputs.
    corpus = tuple(row for row in CORPUS if not args.smoke or row in
                   (("cluster-chain", 6, 0), ("dense-quadratic-phase", 33, 0), ("over-width-control", 1001, 0)))
    cases = []
    for family, n, length in corpus:
        result = run_case(family, n, length, args.trials)
        cases.append(result)
        print(f"{result['status']} {family} {n}q", flush=True)
    require(hashes == source_hashes(), "Benchmark sources changed during the measurement")
    statuses = {status: sum(case["status"] == status for case in cases)
                for status in ("PASS", "EXPECTED_RESOURCE_REFUSAL", "UNEXPECTED_RESOURCE_REFUSAL")}
    report = {
        "schema": "sharkbyte.clifford-contract-v2-benchmark/v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "platform": {"system": platform.system(), "architecture": platform.machine(),
                     "kernel_release": platform.release(), "python": platform.python_version(),
                     "python_compiler": platform.python_compiler()},
        "source": {"checkout_head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                   "source_file_sha256": hashes},
        "stim": {"version": stim.__version__, "numpy_version": numpy.__version__,
                 "native_extension": Path(native_stim_module.__file__).name,
                 "native_extension_sha256": identity(Path(native_stim_module.__file__)),
                 "primary_reference": "https://arxiv.org/abs/2103.02202"},
        "parameters": {"seed_base": SEED, "shots_per_trial": SHOTS, "trials_per_case": args.trials,
                       "warmup_per_case": 1, "alternating_backend_and_parser_order": True},
        "notes": [
            "All six-qubit admitted cases compare every signed amplitude to Phase 3 integer evolution.",
            "Stim validates exact terminal marginals and sample sanity on the same wires; no global-sign claim.",
            "Stim sampler compilation and output conversion are separate from bulk shot generation.",
            "JSON-v1 is size inventory only; JSON-v2 and binary-v2 encode the same complete v2 object.",
            "Envelope parsing/validation and checked replay are separate actual timings; no median subtraction.",
            "Separate cProfile runs include profiling instrumentation and are not part of the timed medians.",
        ],
        "status_counts": statuses, "cases": cases,
    }
    report["record_sha256"] = sha(canonical(report))
    with args.output.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, sort_keys=True, indent=2, allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    main()
