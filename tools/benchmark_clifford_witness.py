"""Re-run the pinned Phase 5 requests through legacy v2 and offline witness verification."""
import argparse
from datetime import datetime, timezone
from importlib import import_module
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/rust-quantum-phase5/benchmark-contract-v2-linux-x86_64.json"
ARCHIVE_RECORD_SHA256 = "f9300d86758134cfbd1450408b64aa07cdb56c2af85e6fcfdde6f4782b9cc26e"
V2_JSON = "v2-json"
WITNESS_JSON = "witness-json"
WITNESS_BINARY = "witness-binary"
MODES = (V2_JSON, WITNESS_JSON, WITNESS_BINARY)
_PHASES = ("producer_build", "wire_encode", "wire_parse", "independent_verify")


def require(predicate, message):
    if not predicate:
        raise RuntimeError(message)


def helpers():
    from tools import benchmark_clifford_contract_v2 as old
    return old


def read_archive(old):
    raw = ARCHIVE.read_bytes()
    body = json.loads(raw)
    claimed = body.pop("record_sha256")
    require(claimed == ARCHIVE_RECORD_SHA256 == old.sha(old.canonical(body)),
            "The archived Phase 5 report does not have the pinned self-hash")
    cases = body["cases"]
    require(len(cases) == len(old.CORPUS) == 21, "Archived corpus length changed")
    expected = []
    for i, (metadata, archived_case) in enumerate(zip(old.CORPUS, cases)):
        family, qubits, length = metadata
        request = old.make_case(*metadata)
        case_hash = old.sha(old.canonical(request))
        require((family, qubits, length) == (archived_case["family"], archived_case["qubits"],
                                             archived_case["generator_length"])
                and case_hash == archived_case["request_sha256"],
                f"Phase 5 request {i} does not match the archive")
        require(archived_case["status"] in {"PASS", "EXPECTED_RESOURCE_REFUSAL"},
                "Unexpected archived policy status")
        expected.append((metadata, request, archived_case))
    return expected, old.sha(raw)


def load_adapter(mode):
    old = helpers()
    if mode == V2_JSON:
        module = import_module("tools.clifford_contract_v2")
        return module.build_certificate, old.canonical, module.parse_certificate, module.verify
    module = import_module("tools.clifford_witness_v3")
    if mode == WITNESS_JSON:
        return module.build_certificate, old.canonical, module.parse_certificate, module.verify
    if mode == WITNESS_BINARY:
        binary = import_module("tools.clifford_witness_binary")
        return module.build_certificate, binary.encode, binary.decode, module.verify
    raise ValueError("Unknown benchmark adapter")


def assert_claim_values(cert, verified, request, archived):
    # Proof is the independent current verifier. This additional regression
    # checks its ordered outputs against the public archived fixture values.
    amps = cert.get("amplitudes", verified.get("amplitudes"))
    probs = cert.get("probabilities", verified.get("probabilities"))
    require(type(amps) is list and type(probs) is list, "No ordered claims exposed for comparison")
    expected_amp = archived["selected_affine_signed_amplitudes"]
    expected_probs = [archived["exact_common_dyadic_marginal_by_outcome"][q["outcome"]]
                      for q in request["probability_queries"]]
    observed_amp = [[claim["sign"], claim["denominator_sqrt2_power"]] for claim in amps]
    observed_probs = [[claim["numerator"], claim["denominator_power_of_two"]] for claim in probs]
    require([a["basis"] for a in amps] == request["amplitude_queries"] and observed_amp == expected_amp,
            "Archived signed amplitude claim mismatch")
    require([{"wires": p["wires"], "outcome": p["outcome"]} for p in probs]
            == request["probability_queries"] and observed_probs == expected_probs,
            "Archived marginal claim mismatch")
    return observed_amp, observed_probs


def benchmark_call(mode, adapter, request, archived):
    old = helpers()
    build, encode, parse, verify = adapter
    stages = {}
    begin = perf_counter_ns()
    started = begin
    phase = _PHASES[0]
    try:
        cert = build(request)
        stages[phase] = perf_counter_ns() - started
        phase = _PHASES[1]
        started = perf_counter_ns()
        wire = encode(cert)
        stages[phase] = perf_counter_ns() - started
        phase = _PHASES[2]
        started = perf_counter_ns()
        parsed = parse(wire)
        stages[phase] = perf_counter_ns() - started
        phase = _PHASES[3]
        started = perf_counter_ns()
        verdict = verify(parsed, request)
        end = perf_counter_ns()
        stages[phase] = end - started
    except (ValueError, RuntimeError, OSError) as exc:
        end = perf_counter_ns()
        stages[phase] = end - started
        resource = old.resource_error(exc)
        expected = archived["status"] == "EXPECTED_RESOURCE_REFUSAL"
        return {
            "status": "EXPECTED_RESOURCE_REFUSAL" if expected and resource else "UNEXPECTED_REFUSAL",
            "error_phase": phase, "error_type": type(exc).__name__, "diagnostic": str(exc),
            "parent_total_ns": end - begin, "stages_ns": stages,
        }

    require(type(wire) is bytes and len(wire) > 0 and cert == parsed,
            "Serialization changed the semantic certificate")
    require(isinstance(verdict, dict) and verdict.get("status") == "VERIFIED"
            and verdict.get("authenticated") is False,
            "Independent replay did not return an unauthenticated verification verdict")
    if verdict.get("request_sha256") is not None:
        require(verdict["request_sha256"] == archived["request_sha256"],
                "Independent replay reports wrong request identity")
    sealed = old.sha(wire)
    if mode == V2_JSON and archived["status"] == "PASS":
        baseline = archived["json_v2"]
        require(sealed == baseline["sha256"] and len(wire) == baseline["complete_bytes"],
                "Replayed v2 JSON bytes differ from archived v2 bytes")
    item = {
        "status": "PASS" if archived["status"] == "PASS" else "UNEXPECTED_ACCEPTANCE",
        "parent_total_ns": end - begin, "stages_ns": stages,
        "output_bytes": len(wire), "output_sha256": sealed, "verdict": verdict,
        "compact_state_sha256": old.sha(old.canonical(cert["state"])),
    }
    if archived["status"] == "PASS":
        amps, probs = assert_claim_values(cert, verdict, request, archived)
        item.update(archived_claims_agree=True, signed_amplitudes=amps, dyadic_probabilities=probs)
    return item


def vmhwm_kib():
    for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
        if line.startswith("VmHWM:"):
            _, count, unit = line.split()
            require(unit == "kB", "Unexpected VmHWM unit")
            return int(count)
    raise RuntimeError("Linux process VmHWM is unavailable")


def memory_child(mode, i):
    # Read only the generated selected request in this process, to avoid
    # counting the historical benchmark archive in the RSS observation.
    old = helpers()
    request = old.make_case(*old.CORPUS[i])
    small_archive = json.load(sys.stdin)
    adapter = load_adapter(mode)
    before = vmhwm_kib()
    measured = benchmark_call(mode, adapter, request, small_archive)
    after = vmhwm_kib()
    require(after >= before > 0, "Invalid child process memory counters")
    return {
        "post_import_and_fixture_vmhwm_kib": before, "observed_workload_vmhwm_kib": after,
        "status": measured["status"], "parent_total_ns_without_process_startup": measured["parent_total_ns"],
    }


def run_memory(mode, i, archived):
    old = helpers()
    minimal = {key: archived[key] for key in (
        "status", "request_sha256", "json_v2", "selected_affine_signed_amplitudes",
        "exact_common_dyadic_marginal_by_outcome",
    ) if key in archived}
    # This timing is a separate cold interpreter observation, not a stage
    # attribution by subtraction from the in-process benchmark.
    started = perf_counter_ns()
    raw = subprocess.check_output([sys.executable, "-I", str(Path(__file__).resolve()),
                                   "--memory-mode", mode, "--case-index", str(i)],
                                  input=old.canonical(minimal), cwd=ROOT, timeout=120)
    wall = perf_counter_ns() - started
    return {**json.loads(raw), "outer_spawn_workload_exit_ns": wall}


def summary(raw):
    names = sorted(set().union(*(trial["stages_ns"].keys() for trial in raw)))

    def stats(values):
        return {"median_ns": statistics.median(values), "min_ns": min(values), "max_ns": max(values),
                "sample_count": len(values)}

    return {
        "statuses": {status: sum(t["status"] == status for t in raw)
                     for status in sorted({t["status"] for t in raw})},
        "stages_ns": {name: stats([t["stages_ns"][name] for t in raw if name in t["stages_ns"]])
                      for name in names},
        "parent_total_ns": stats([t["parent_total_ns"] for t in raw]),
    }


def run_case(i, metadata, request, archived, adapters, trials):
    old = helpers()
    family, qubits, length = metadata
    raw = {mode: [] for mode in adapters}
    warm = {mode: benchmark_call(mode, adapter, request, archived)
            for mode, adapter in adapters.items()}
    orders = list(permutations(adapters))
    random.Random(old.SEED ^ (qubits << 16) ^ length).shuffle(orders)
    actual_orders = []
    paired = []
    for round_no in range(trials):
        order = orders[round_no % len(orders)]
        actual_orders.append(order)
        pair = {}
        for position, mode in enumerate(order):
            result = benchmark_call(mode, adapters[mode], request, archived)
            require(result["status"] == warm[mode]["status"] and
                    result.get("output_sha256") == warm[mode].get("output_sha256"),
                    "Unstable output/status across trials")
            result.update(round=round_no, order_position=position)
            raw[mode].append(result)
            if result["status"] == "PASS":
                pair[mode] = result
        if len(pair) == len(adapters):
            require(len({item["compact_state_sha256"] for item in pair.values()}) == 1,
                    "v2 and witness reports differ on the compact state bytes")
            paired.append({"round": round_no, "vs_v2_json": {
                mode: {"parent_total_ratio": item["parent_total_ns"] / pair[V2_JSON]["parent_total_ns"],
                       "verify_ratio": item["stages_ns"]["independent_verify"]
                       / pair[V2_JSON]["stages_ns"]["independent_verify"]}
                for mode, item in pair.items() if mode != V2_JSON}})
    if WITNESS_BINARY in warm and warm[WITNESS_JSON]["status"] == warm[WITNESS_BINARY]["status"] == "PASS":
        left, right = warm[WITNESS_JSON], warm[WITNESS_BINARY]
        require(left["verdict"] == right["verdict"] and left["signed_amplitudes"] == right["signed_amplitudes"]
                and left["dyadic_probabilities"] == right["dyadic_probabilities"],
                "Witness binary and JSON verify distinct claims or identity")
    modes = {}
    for mode, results in raw.items():
        modes[mode] = {"warmup": warm[mode], "timed_trials": results, "summary": summary(results),
                       "isolated_memory": run_memory(mode, i, archived)}
        require(modes[mode]["isolated_memory"]["status"] == warm[mode]["status"],
                "Isolated memory workload disagreed with timed workload status")
    return {"family": family, "qubits": qubits, "generator_length": length,
            "gate_count": archived["gate_count"], "hadamard_count": archived["hadamard_count"],
            "request_sha256": archived["request_sha256"], "archived_status": archived["status"],
            "case_status": ("PASS" if all(result["status"] == archived["status"] for result in warm.values())
                            else "UNEXPECTED_OUTCOME"),
            "trial_orders": actual_orders, "raw_matched_ratios": paired, "modes": modes}


def source_hashes(old, modes):
    names = (
        "tools/benchmark_clifford_witness.py", "tools/benchmark_clifford_contract_v2.py",
        "tools/clifford_contract_v2.py", "tools/clifford_certificate.py",
        "tools/clifford_research.py", "tools/clifford_affine.py", "tools/clifford_witness_v3.py",
        "tools/clifford_witness_linear.py", "tools/clifford_witness_producer.py",
    )
    if WITNESS_BINARY in modes:
        names += ("tools/clifford_witness_binary.py",)
    return {name: old.identity(ROOT / name) for name in names}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--public-base")
    parser.add_argument("--trials", type=int, default=6)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--without-witness-binary", action="store_true")
    parser.add_argument("--memory-mode", choices=MODES)
    parser.add_argument("--case-index", type=int)
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("This evidence harness records Linux /proc/self/status VmHWM")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    old = helpers()
    if args.memory_mode:
        require(type(args.case_index) is int and 0 <= args.case_index < len(old.CORPUS),
                "Invalid memory case index")
        print(json.dumps(memory_child(args.memory_mode, args.case_index), sort_keys=True))
        return
    if not args.output or args.output.exists() or not 6 <= args.trials <= 24 or args.trials % 6:
        parser.error("Choose 6–24 trials (multiple of six) and a new output file")
    modes = MODES[:2] if args.without_witness_binary else MODES
    require(not args.without_witness_binary or args.smoke,
            "Only a smoke run can omit the witness binary variant")
    adapters = {mode: load_adapter(mode) for mode in modes}
    hashes = source_hashes(old, modes)
    inventory, legacy_hash = read_archive(old)
    cases = []
    for i, (metadata, request, archived) in enumerate(inventory):
        if args.smoke and i not in {0, 6, 20}:
            continue
        case = run_case(i, metadata, request, archived, adapters, args.trials)
        cases.append(case)
        print(f"{case['case_status']} {metadata[0]} {metadata[1]}q "
              f"({', '.join(mode + '=' + value['warmup']['status'] for mode, value in case['modes'].items())})",
              flush=True)
    require(hashes == source_hashes(old, modes), "Measurement sources changed mid-benchmark")
    require(legacy_hash == old.identity(ARCHIVE), "Phase 5 archive changed during measurement")
    report = {
        "schema": "sharkbyte.clifford-witness-benchmark/v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"public_base": args.public_base, "source_file_sha256": hashes,
                   "archived_phase5_path": ARCHIVE.relative_to(ROOT).as_posix(),
                   "archived_phase5_file_sha256": legacy_hash,
                   "archived_phase5_record_sha256": ARCHIVE_RECORD_SHA256},
        "platform": {"system": platform.system(), "architecture": platform.machine(),
                     "kernel_release": platform.release(), "python": platform.python_version(),
                     "python_compiler": platform.python_compiler(),
                     "eligible_cpus": len(os.sched_getaffinity(0))},
        "parameters": {"phase5_seed_base": old.SEED, "warmup_per_mode": 1,
                       "timed_trials_per_case_mode": args.trials, "modes": modes,
                       "stim_rerun": False, "smoke_only": args.smoke},
        "notes": [
            "Original Phase 5 request digests bind all cases. v2 JSON is measured afresh and its output hash must match Phase 5.",
            "Producer builds from an external request. Same-process parent total directly brackets build, encode, parse and verify.",
            "Neither certificate creation nor parsing earns VERIFIED. Independent check receives the unmodified external request.",
            "Per-mode independently spawned Linux process VmHWM includes interpreter/imports and full workload, not a memory bound.",
            "No new Stim runs. Phase 5 Stim terminal oracle results are archived; Stim has no comparable witness transport/checker phase.",
            "No claim of absolute speed outside this host or fixture. Digests are not signatures or attestation.",
        ],
        "case_count": len(cases), "archived_success_count": sum(c["archived_status"] == "PASS" for c in cases),
        "archived_expected_refusal_count": sum(c["archived_status"] == "EXPECTED_RESOURCE_REFUSAL" for c in cases),
        "unexpected_case_count": sum(c["case_status"] != "PASS" for c in cases), "cases": cases,
    }
    report["record_sha256"] = old.sha(old.canonical(report))
    with args.output.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=True)
        handle.write("\n")
    if report["unexpected_case_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
