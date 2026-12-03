"""Benchmark the isolated affine producer/checker and actual Stim terminal-Z paths."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
SIZES = (10, 20, 50, 100, 1000)
FAMILIES = ("signed-ghz", "signed-full-support-product")
STIM_VERSION = "1.15.0"
NUMPY_VERSION = "2.5.5"
SEED = 7514
SHOTS = 1024
CHECK_ALPHA = 1e-6


def require(test, message):
    if not test:
        raise RuntimeError(message)


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def digest(raw):
    return sha256(raw).hexdigest()


def source_hashes():
    return {name: digest((ROOT / name).read_bytes()) for name in (
        "tools/benchmark_clifford_affine.py", "tools/clifford_affine.py",
        "tools/clifford_research.py", "tools/clifford_certificate.py",
    )}


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def control(n, family):
    if family == "signed-ghz":
        gates = [["h", [0]], *[["cx", [i - 1, i]] for i in range(1, n)], ["z", [n - 1]]]
    elif family == "signed-full-support-product":
        gates = [["h", [i]] for i in range(n)] + [["z", [i]] for i in range(1, n, 2)]
    else:
        raise ValueError("unknown circuit family")
    return {"qubits": n, "initial_basis": 0, "gates": gates}


def queries(n):
    wires = (n - 1, 0, n // 2, 1)  # Intentionally not sorted; lane order is significant.
    selected_basis = (0, 2, (1 << n) - 1)
    marginal_outcomes = (0, 1, (1 << len(wires)) - 1)
    return wires, selected_basis, marginal_outcomes


def expected_amplitude(n, family, basis):
    if family == "signed-ghz":
        if basis == 0:
            return (1, 1)
        if basis == (1 << n) - 1:
            return (-1, 1)
        return (0, 0)
    z_mask = sum(1 << i for i in range(1, n, 2))
    return (1 if (basis & z_mask).bit_count() % 2 == 0 else -1, n)


def expected_probability(family, wire_count, outcome):
    if family == "signed-ghz":
        return (1, 1) if outcome in (0, (1 << wire_count) - 1) else (0, 0)
    return (1, wire_count)


def collect_samples(samples, wires, family):
    require(len(samples) == SHOTS, "Wrong sample count")
    width = len(wires)
    bins = [0] * (1 << width)
    for value in samples:
        require(type(value) is int and 0 <= value < len(bins), "Invalid sample encoding")
        bins[value] += 1
    # This is only a conservative sampling sanity check, not a distribution proof.
    epsilon = math.sqrt(math.log(2 * len(bins) / CHECK_ALPHA) / (2 * SHOTS))
    max_delta = 0.0
    for outcome, frequency in enumerate(bins):
        num, power = expected_probability(family, width, outcome)
        require(num > 0 or frequency == 0, "Observed sample outside analytic support")
        prob = num / (1 << power)
        max_delta = max(max_delta, abs(frequency / SHOTS - prob))
    require(max_delta <= epsilon, "Shot histogram exceeded sanity threshold")
    return {"bins": bins, "max_abs_frequency_delta": max_delta, "hoeffding_epsilon": epsilon}


def measure(operation):
    started = perf_counter_ns()
    result = operation()
    return perf_counter_ns() - started, result


def affine_work(circuit, family, seed):
    from tools.clifford_affine import run
    n, gates = circuit["qubits"], circuit["gates"]
    wires, amplitudes, outcomes = queries(n)
    build_ns, state = measure(lambda: run(n, gates, basis=circuit["initial_basis"]))
    amp_ns, amps = measure(lambda: [state.amplitude(basis) for basis in amplitudes])
    expected = [expected_amplitude(n, family, basis) for basis in amplitudes]
    require(amps == expected, f"Affine signed amplitude mismatch at {family} {n}")
    marginal_ns, probs = measure(lambda: [state.probability(wires, value) for value in outcomes])
    expected_probs = [expected_probability(family, len(wires), value) for value in outcomes]
    require(probs == expected_probs, f"Affine marginal mismatch at {family} {n}")
    sample_ns, samples = measure(lambda: state.sample(wires, SHOTS, seed))
    histogram = collect_samples(samples, wires, family)
    require(state.rank == (1 if family == "signed-ghz" else n), "Unexpected support rank")
    values = {"support_rank": state.rank, "signed_amplitude_queries": amps,
              "dyadic_marginal_queries": probs, "samples": histogram}
    return {"affine_construct_ns": build_ns, "affine_three_signed_amplitude_queries_ns": amp_ns,
            "affine_three_marginal_queries_ns": marginal_ns,
            "affine_terminal_sample_ns": sample_ns}, values, state


def load_stim():
    import numpy
    import stim
    require(stim.__version__ == STIM_VERSION and numpy.__version__ == NUMPY_VERSION,
            "Expected pinned Stim and NumPy versions")
    return stim, numpy


def translate(stim, circuit):
    converted = stim.Circuit()
    bits = circuit["initial_basis"]
    while bits:
        mark = bits & -bits
        converted.append("X", [mark.bit_length() - 1])
        bits ^= mark
    for op, wires in circuit["gates"]:
        converted.append(op.upper(), wires)
    return converted


def build_tableau(stim, circuit, converted, seed):
    simulator = stim.TableauSimulator(seed=seed)
    simulator.set_num_qubits(circuit["qubits"])
    simulator.do(converted)
    return simulator


def stim_probability(simulator, wires, outcome):
    """Exact dyadic terminal-Z marginal by conditioning on selected measured bits."""
    selected = simulator.copy(copy_rng=True)
    exponent = 0
    for lane, wire in enumerate(wires):
        desired = bool(outcome >> lane & 1)
        expectation = selected.peek_z(wire)
        require(expectation in (-1, 0, 1), "Unexpected non-stabilizer Z expectation")
        if expectation == 0:
            selected.postselect_z(wire, desired_value=desired)
            exponent += 1
        elif desired != (expectation < 0):
            return (0, 0)
    return (1, exponent)


def stim_work(circuit, family, seed):
    stim, numpy = load_stim()
    n = circuit["qubits"]
    wires, amplitudes, outcomes = queries(n)
    conversion_ns, converted = measure(lambda: translate(stim, circuit))
    build_ns, simulator = measure(lambda: build_tableau(stim, circuit, converted, seed))
    full_wires = tuple(range(n))
    magnitude_ns, magnitudes = measure(
        lambda: [stim_probability(simulator, full_wires, basis) for basis in amplitudes])
    expected_magnitudes = []
    for basis in amplitudes:
        sign, power = expected_amplitude(n, family, basis)
        expected_magnitudes.append((int(sign != 0), power))
    require(magnitudes == expected_magnitudes, f"Stim basis magnitude-squared mismatch at {family} {n}")
    marginal_ns, probs = measure(lambda: [stim_probability(simulator, wires, value) for value in outcomes])
    require(probs == [expected_probability(family, len(wires), value) for value in outcomes],
            f"Stim marginal mismatch at {family} {n}")

    # Deliberately use Stim's real optimized bulk terminal sampling API, not a
    # Python loop over TableauSimulator measurements. Neither output is dense.
    def setup_sampler():
        measured = converted.copy()
        measured.append("M", wires)
        return measured.compile_sampler(seed=seed)

    compile_ns, sampler = measure(setup_sampler)
    sample_ns, rows = measure(lambda: sampler.sample(SHOTS))
    require(rows.shape == (SHOTS, len(wires)) and rows.dtype == numpy.bool_,
            "Unexpected Stim shot array shape/dtype")
    unpack_ns, samples = measure(lambda: [
        sum(int(value) << lane for lane, value in enumerate(row)) for row in rows])
    histogram = collect_samples(samples, wires, family)
    return {"stim_python_translation_ns": conversion_ns, "stim_tableau_construct_ns": build_ns,
            "stim_three_basis_probability_queries_ns": magnitude_ns,
            "stim_three_marginal_queries_ns": marginal_ns,
            "stim_prepare_compiled_sampler_ns": compile_ns, "stim_terminal_bulk_sample_ns": sample_ns,
            "stim_bool_rows_to_python_ints_ns": unpack_ns}, {
            "basis_probability_queries": magnitudes, "dyadic_marginal_queries": probs,
            "samples": histogram}


def certificate_work(circuit, state):
    from tools.clifford_research import make_certificate
    from tools.clifford_certificate import canonical, verify
    wires, amplitudes, outcomes = queries(circuit["qubits"])
    probabilities = [(list(wires), outcome) for outcome in outcomes]
    build_ns, cert = measure(lambda: make_certificate(
        circuit, state, amplitude_queries=list(amplitudes), probability_queries=probabilities))
    encode_ns, payload = measure(lambda: canonical(cert))
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    require(type(payload) is bytes and payload, "Invalid output from certificate canonicalizer")
    replay_ns, result = measure(lambda: verify(cert, circuit))
    require(isinstance(result, dict) and result.get("status") == "VERIFIED",
            "Verifier rejected constructed certificate")
    return {"certificate_build_ns": build_ns, "certificate_canonical_encode_ns": encode_ns,
            "certificate_verified_replay_ns": replay_ns}, {
            "certificate_canonical_bytes": len(payload), "certificate_sha256": digest(payload),
            "verification_result": result}


def linux_peak_kib():
    # Read the new process's address-space HWM, not getrusage's carry-over
    # from before exec. These are kernel counters, not allocator measurements.
    for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
        if line.startswith("VmHWM:"):
            _, count, unit = line.split()
            require(unit == "kB", "Unexpected proc VmHWM units")
            return int(count)
    raise RuntimeError("Linux process VmHWM counter not available")


def memory_child(family, n, backend):
    circuit = control(n, family)
    if backend == "stim":
        load_stim()
    else:
        import_module("tools.clifford_affine")
        if backend == "certificate":
            import_module("tools.clifford_certificate")
            import_module("tools.clifford_research")
    baseline = linux_peak_kib()
    if backend == "stim":
        stim_work(circuit, family, SEED)
    else:
        _, _, state = affine_work(circuit, family, SEED)
        if backend == "certificate":
            certificate_work(circuit, state)
    peak = linux_peak_kib()
    require(peak >= baseline > 0, "Invalid process peak RSS")
    return {"post_import_peak_kib": baseline, "complete_workload_peak_kib": peak}


def isolated_memory(family, n, backend):
    output = subprocess.check_output(
        [sys.executable, "-I", str(Path(__file__).resolve()), "--memory-child", backend,
         "--memory-size", str(n), "--memory-family", family], cwd=ROOT, timeout=90)
    return json.loads(output)


def summarize_timings(trials):
    keys = trials[0]["timings_ns"].keys()
    require(all(trial["timings_ns"].keys() == keys for trial in trials), "Inconsistent stage labels")
    result = {}
    for key in keys:
        samples = [trial["timings_ns"][key] for trial in trials]
        require(all(type(value) is int and value > 0 for value in samples), "Invalid timer measurement")
        result[key] = {"median_ns": statistics.median(samples), "min_ns": min(samples),
                       "max_ns": max(samples)}
    return result


def benchmark_case(n, family, trials):
    circuit = control(n, family)
    wires, amplitudes, outcomes = queries(n)
    raw = []
    baselines = {}
    for index in range(-1, trials):
        seed = SEED + index + 1
        order = ("affine", "stim") if index % 2 == 0 else ("stim", "affine")
        stages = {}
        for backend in order:
            if backend == "affine":
                values, affine, state = affine_work(circuit, family, seed)
                cert_values, cert = certificate_work(circuit, state)
                stages.update(values, **cert_values)
            else:
                values, stim = stim_work(circuit, family, seed)
                stages.update(values)
        require(affine["dyadic_marginal_queries"] == stim["dyadic_marginal_queries"],
                "Compared backends disagree on selected marginals")
        trial = {"index": index, "seed": seed, "backend_order": list(order), "timings_ns": stages,
                 "affine_terminal_samples": affine["samples"], "stim_terminal_samples": stim["samples"]}
        if index == -1:
            baselines = {"warmup": trial, "certificate": cert, "affine": affine, "stim": stim}
        else:
            require(cert == baselines["certificate"], "Certificate changed between same circuit trials")
            raw.append(trial)
    summary = summarize_timings(raw)
    support_rank = baselines["affine"]["support_rank"]
    gate_count = len(circuit["gates"])
    return {
        "family": family, "qubits": n, "gate_count": gate_count, "support_rank": support_rank,
        "support_cardinality_log2": support_rank, "canonical_circuit_sha256": digest(canonical_json(circuit)),
        "case_measurement_wires": wires, "basis_queries": amplitudes, "marginal_outcomes": outcomes,
        "affine_signed_amplitude_queries": baselines["affine"]["signed_amplitude_queries"],
        "stim_basis_probability_queries": baselines["stim"]["basis_probability_queries"],
        "common_dyadic_marginal_queries": baselines["affine"]["dyadic_marginal_queries"],
        "certificate": baselines["certificate"],
        "separate_rss_processes": {backend: isolated_memory(family, n, backend)
                                   for backend in ("affine", "stim", "certificate")},
        "summary_ns": summary, "raw_trials": raw, "warmup": baselines["warmup"],
        "throughput_from_medians": {
            "affine_construction_gates_per_second": gate_count * 1e9 / summary["affine_construct_ns"]["median_ns"],
            "stim_tableau_construction_gates_per_second":
                gate_count * 1e9 / summary["stim_tableau_construct_ns"]["median_ns"],
            "affine_terminal_shots_per_second": SHOTS * 1e9 / summary["affine_terminal_sample_ns"]["median_ns"],
            "stim_precompiled_terminal_shots_per_second":
                SHOTS * 1e9 / summary["stim_terminal_bulk_sample_ns"]["median_ns"],
        },
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--trials", type=int, default=6)
    parser.add_argument("--sizes", nargs="+", type=int, default=SIZES)
    parser.add_argument("--memory-child", choices=("affine", "stim", "certificate"),
                        help="internal: run one isolated RSS workload")
    parser.add_argument("--memory-size", type=int)
    parser.add_argument("--memory-family", choices=FAMILIES)
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("this evidence harness records Linux proc VmHWM in KiB")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if args.memory_child:
        if args.memory_size not in SIZES or args.memory_family not in FAMILIES:
            parser.error("invalid isolated RSS case")
        print(json.dumps(memory_child(args.memory_family, args.memory_size, args.memory_child),
                         sort_keys=True))
        return
    if (args.output is None or args.output.exists() or len(args.sizes) != len(set(args.sizes))
            or any(n not in SIZES for n in args.sizes)
            or not 6 <= args.trials <= 24 or args.trials % 2):
        parser.error("choose distinct admitted sizes, 6–24 even trials, and a new output path")
    stim, numpy = load_stim()
    stim_module = import_module(stim.TableauSimulator.__module__)
    hashes = source_hashes()
    cases = []
    for n in args.sizes:
        for family in FAMILIES:
            cases.append(benchmark_case(n, family, args.trials))
            print(f"Completed {n} qubits, {family}", flush=True)
    require(hashes == source_hashes(), "Benchmarking sources changed during run")
    report = {
        "schema": "sharkbyte.clifford-affine-benchmark/v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "parameters": {"sizes": list(args.sizes), "seed_base": SEED,
                       "shots_per_trial": SHOTS, "timed_trials_per_case": args.trials,
                       "one_warmup_per_case": True, "histogram_check_alpha": CHECK_ALPHA},
        "platform": {"system": platform.system(), "architecture": platform.machine(),
                     "kernel_release": platform.release(), "python": platform.python_version(),
                     "python_compiler": platform.python_compiler(),
                     "eligible_cpus": len(os.sched_getaffinity(0))},
        "source": {"checkout_head": command("git", "rev-parse", "HEAD"),
                   "source_file_sha256": hashes},
        "stim": {"version": stim.__version__, "numpy_version": numpy.__version__,
                 "native_extension_name": Path(stim_module.__file__).name,
                 "native_extension_sha256": digest(Path(stim_module.__file__).read_bytes()),
                 "python_init_sha256": digest(Path(stim.__file__).read_bytes()),
                 "reference": "https://arxiv.org/abs/2103.02202"},
        "measurement_notes": [
            "One host; alternating timed trial order; no dense amplitude statevectors.",
            "Stim full-basis probability is magnitude squared, not signed amplitude or global phase.",
            "Stim uses a compiled bulk terminal sampler; setup and conversion are separate. Outputs and RNGs differ.",
            "Each separately spawned fresh Linux process reports /proc/self/status VmHWM peak KiB for its complete workload.",
            "Certificate replay has no like-for-like Stim operation. No simulator-wide speedup or ranking is claimed.",
        ],
        "cases": cases,
    }
    report["record_sha256"] = digest(canonical_json(report))
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(report, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
