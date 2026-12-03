"""Compare matrix and experimental exact batch verification on the pinned Phase 2 corpus."""
import argparse
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from itertools import permutations
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PHASE2_TOOL = ROOT / "tools" / "benchmark_rust_quantum_batch.py"
PHASE2_RECORD = ROOT / "evidence" / "rust-quantum-phase2" / "batch-benchmark-linux-x86_64.json"
PHASE2_RECORD_SHA256 = "bb68a382c1c0cb5c604fe2bfcb2a2fc927774c5b171553c37cf76d9a3c795f8a"
EXACT = "exact-integer-experimental/v1"
MATRIX = "matrix-default"
MODES = (MATRIX, EXACT)
SIZES = (1, 10, 100, 1000)


def load_phase2_helpers():
    # An isolated (-I) invocation does not search the sibling tools directory.
    spec = spec_from_file_location("phase2_benchmark_helpers", PHASE2_TOOL)
    helpers = module_from_spec(spec)
    spec.loader.exec_module(helpers)
    return helpers


p2 = load_phase2_helpers()
require = p2.require
sha256 = p2.sha256
canonical_json = p2.canonical_json
hash_path = p2.hash_path


def archived_corpus():
    record = p2.load_json(PHASE2_RECORD)
    reported = record.pop("record_sha256")
    require(reported == PHASE2_RECORD_SHA256 and sha256(canonical_json(record)) == reported,
            "Phase 2 benchmark archive does not match the pinned self-hash")
    parameters = record["parameters"]
    require(parameters["qubits"] == p2.QUBITS and parameters["shots_per_circuit"] == p2.SHOTS
            and parameters["gates_per_circuit"] == p2.DENSE_MAX_GATES
            and tuple(parameters["sizes"]) == SIZES, "Unexpected Phase 2 corpus parameters")
    groups = {group["count"]: group for group in record["groups"]}
    require(set(groups) == set(SIZES), "Phase 2 archive does not contain the full batch size grid")
    corpus = p2.manifest_sources(parameters["seed"], max(SIZES), parameters["gates_per_circuit"])
    return parameters, groups, corpus


def combined_source_hashes():
    return {**p2.source_hashes(), Path(__file__).resolve().relative_to(ROOT).as_posix():
            hash_path(Path(__file__).resolve())}


def verify_mode(receipt, mode, corpus):
    rows = receipt["results"]
    if mode == EXACT:
        require(receipt.get("verification") == EXACT, "Missing exact verification selector in receipt")
        for row, (source, _) in zip(rows, corpus):
            evidence = row["result"].get("exact_verification")
            require(isinstance(evidence, dict) and evidence.get("schema") == EXACT,
                    "Missing or invalid row exact evidence")
            actual_h = sum(line.startswith("h ") for line in source.splitlines())
            require(evidence.get("hadamard_count") == actual_h,
                    "Exact evidence reports wrong Hadamard count")
            for field, tolerance_field, tolerance in (
                ("max_component_error_upper", "component_abs_tolerance_denominator", 10**11),
                ("candidate_norm_squared_error", "norm_squared_abs_tolerance_denominator", 10**10),
            ):
                fraction = evidence[field]
                numerator = fraction["numerator"]
                exponent = fraction["denominator_power_of_two"]
                require(evidence.get(tolerance_field) == tolerance
                        and type(numerator) is int and numerator >= 0
                        and type(exponent) is int and 0 <= exponent <= 5000
                        and numerator * tolerance <= 1 << exponent,
                        f"Exact verification certificate violates its named tolerance: {field}")
    else:
        require("verification" not in receipt
                and all("exact_verification" not in row["result"] for row in rows),
                "Default matrix receipt unexpectedly changed its shape")


def invoke(args, workdir, backend, mode, manifest_path, corpus, digest, worker_digest, gates):
    output = workdir / "receipt.json"
    profile_path = workdir / "profile.json"
    cmd = [str(args.cli), "quantum-batch", str(manifest_path), "--backend", backend,
           "--profile", str(profile_path), "--output", str(output)]
    if backend == "rust-batch":
        cmd += ["--rust-worker", str(args.worker), "--rust-worker-sha256", worker_digest]
    if mode == EXACT:
        cmd += ["--experimental-exact-reference"]
    elapsed, rss = p2.wait4_command(cmd, workdir, timeout=240)
    receipt_bytes = output.read_bytes()
    receipt = json.loads(receipt_bytes)
    rows = p2.validate_receipt(receipt, backend, corpus, digest, worker_digest, gates)
    verify_mode(receipt, mode, corpus)
    profile = p2.load_json(profile_path)
    timings = p2.profile_values(profile, backend, len(corpus), elapsed)
    require(timings["reference_verification_ns"] > 0, "Missing measured verification time")
    result = {"wall_ns": elapsed, "wait4_maxrss_kib": rss, "profile": profile, "stages_ns": timings,
              "output_file_sha256": sha256(receipt_bytes), "output_bytes": len(receipt_bytes),
              "record_sha256": receipt["record_sha256"],
              "maximum_reference_error": max(row["result"]["reference_max_amplitude_error"]
                                             for row in rows)}
    if mode == EXACT:
        result["exact_verification_rows_sha256"] = sha256(canonical_json(
            [row["result"]["exact_verification"] for row in rows]))
    output.unlink()
    profile_path.unlink()
    return result, rows


def ordered_modes(order, cycle):
    # For each backend and each order position the two permutations with that
    # placement have opposite parity. Each verifier runs first exactly once.
    perm = [p2.BACKENDS.index(backend) for backend in order]
    parity = sum(left > right for i, left in enumerate(perm) for right in perm[i+1:]) % 2
    return MODES if (parity + cycle) % 2 == 0 else MODES[::-1]


def mode_key(backend, mode):
    return f"{backend}/{mode}"


def run_group(args, directory, corpus, archived, worker_digest, parameters):
    count = len(corpus)
    workdir = directory / str(count)
    workdir.mkdir()
    manifest = workdir / "batch.json"
    payload = canonical_json([source for source, _ in corpus])
    digest = sha256(payload)
    require(digest == archived["manifest_sha256"], f"Phase 2 manifest hash mismatch at {count}")
    manifest.write_bytes(payload)
    gates = parameters["gates_per_circuit"]
    raw = {mode_key(backend, mode): [] for backend in p2.BACKENDS for mode in MODES}
    warmups = {}
    observed_errors = {}
    python_rows = None
    max_delta = 0.0
    for backend in p2.BACKENDS:
        for mode in MODES:
            key = mode_key(backend, mode)
            values, rows = invoke(args, workdir, backend, mode, manifest, corpus, digest,
                                  worker_digest, gates)
            if python_rows is None:
                python_rows = rows
                request_order_hash = sha256(canonical_json([row["request_sha256"] for row in rows]))
                require(request_order_hash == archived["request_sha256_ordered_digest"],
                        "Phase 2 ordered request list did not match")
            delta = p2.compare_results(python_rows, rows)
            max_delta = max(max_delta, delta)
            values["max_probability_delta_vs_python"] = delta
            warmups[key] = values
            observed_errors[key] = [row["result"]["reference_max_amplitude_error"] for row in rows]

    orders = list(permutations(p2.BACKENDS))
    random.Random(parameters["seed"] ^ count ^ 3).shuffle(orders)
    raw_orders = []
    pairs = {backend: [] for backend in p2.BACKENDS}
    for rnd in range(args.trials):
        order = orders[rnd % len(orders)]
        modes = ordered_modes(order, rnd // len(orders))
        trial_order = []
        for position, backend in enumerate(order):
            by_mode = {}
            for mode_index, mode in enumerate(modes):
                key = mode_key(backend, mode)
                values, rows = invoke(args, workdir, backend, mode, manifest, corpus, digest,
                                      worker_digest, gates)
                require(warmups[key]["record_sha256"] == values["record_sha256"],
                        f"Nondeterministic receipt for {key} at {count} circuits")
                delta = p2.compare_results(python_rows, rows)
                max_delta = max(max_delta, delta)
                values.update({"round": rnd, "backend_pair_order_position": position,
                               "within_pair_order_position": mode_index,
                               "max_probability_delta_vs_python": delta})
                raw[key].append(values)
                by_mode[mode] = values
                trial_order.append(key)
            matrix, exact = by_mode[MATRIX], by_mode[EXACT]
            pairs[backend].append({
                "round": rnd, "first_verifier": modes[0],
                "matrix_wall_ns": matrix["wall_ns"], "exact_wall_ns": exact["wall_ns"],
                "matrix_reference_verification_ns": matrix["stages_ns"]["reference_verification_ns"],
                "exact_reference_verification_ns": exact["stages_ns"]["reference_verification_ns"],
                "exact_over_matrix_wall_ratio": exact["wall_ns"] / matrix["wall_ns"],
                "exact_over_matrix_verification_ratio":
                    exact["stages_ns"]["reference_verification_ns"] / matrix["stages_ns"]["reference_verification_ns"],
            })
        raw_orders.append(trial_order)
    summary = {key: p2.summarize(rows, count) for key, rows in raw.items()}
    for key, rows in raw.items():
        refs = [row["stages_ns"]["reference_verification_ns"] for row in rows]
        summary[key].update(min_reference_verification_ns=min(refs),
                            max_reference_verification_ns=max(refs))
    return {
        "count": count, "manifest_bytes": len(payload), "manifest_sha256": digest,
        "request_sha256_ordered_digest": request_order_hash,
        "max_probability_delta_vs_python_matrix": max_delta,
        "warmup_by_backend_and_verifier": warmups,
        "observed_reference_errors_by_row": observed_errors,
        "raw_trials_by_backend_and_verifier": raw,
        "raw_matched_pairs_by_backend": pairs,
        "summary_by_backend_and_verifier": summary,
        "median_of_matched_exact_over_matrix_ratios": {
            backend: {metric: statistics.median(p[metric] for p in rows)
                      for metric in ("exact_over_matrix_wall_ratio", "exact_over_matrix_verification_ratio")}
            for backend, rows in pairs.items()
        },
        "trial_orders": raw_orders,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--worker", required=True, type=Path)
    parser.add_argument("--worker-sha256", required=True, help="SHA-256 of the trusted local worker")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sizes", nargs="+", type=int, default=SIZES)
    parser.add_argument("--trials", type=int, default=6, help="positive multiple of six")
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    if sys.platform != "linux" or not hasattr(os, "wait4"):
        parser.error("Linux is required for the wait4 peak-RSS measurement")
    if not (6 <= args.trials <= 60 and args.trials % 6 == 0
            and len(set(args.sizes)) == len(args.sizes) and all(size in SIZES for size in args.sizes)):
        parser.error("choose distinct Phase 2 sizes (1 10 100 1000) and 6–60 trials (multiple of six)")
    if args.output.exists():
        parser.error("output record already exists")
    args.cli = args.cli.resolve(strict=True)
    args.worker = args.worker.resolve(strict=True)
    p2.check_installed(args)
    hashes = combined_source_hashes()
    archive_file_digest = hash_path(PHASE2_RECORD)
    worker_digest = hash_path(args.worker)
    require(worker_digest == args.worker_sha256.lower(), "Supplied worker pin does not match")
    parameters, archived, corpus = archived_corpus()
    load_before = os.getloadavg()
    with tempfile.TemporaryDirectory(prefix="sharkbyte-exact-quantum-benchmark-") as directory:
        groups = []
        for count in args.sizes:
            group = run_group(args, Path(directory), corpus[:count], archived[count],
                              worker_digest, parameters)
            groups.append(group)
            print(f"Completed {count} circuits across all six backend/verifier variants", flush=True)
    require(worker_digest == hash_path(args.worker), "Worker changed during benchmark")
    require(hashes == combined_source_hashes(), "Source changed during benchmark")
    require(archive_file_digest == hash_path(PHASE2_RECORD), "Phase 2 archive changed during benchmark")
    report = {
        "schema": "sharkbyte.quantum-exact-benchmark/v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {
            "checkout_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                     text=True).strip(),
            "checkout_head_note": "Measured source-file hashes below identify the executed bytes.",
            "source_file_sha256": hashes, "worker_sha256": worker_digest,
            "worker_bytes": args.worker.stat().st_size,
            "installed_cli_entry_sha256": hash_path(args.cli),
            "archived_phase2_path": PHASE2_RECORD.relative_to(ROOT).as_posix(),
            "archived_phase2_file_sha256": archive_file_digest,
            "archived_phase2_record_sha256": PHASE2_RECORD_SHA256,
        },
        "platform": {**p2.get_platform(), "load_average_before": load_before,
                     "load_average_after": os.getloadavg()},
        "toolchain": {"rustc_verbose_version": subprocess.check_output(
            [args.rustc, "-vV"], cwd=ROOT, text=True).strip(), "cargo_profile": "release"},
        "parameters": {**parameters, "sizes": list(args.sizes),
                       "timed_trials_per_backend_and_verifier_and_size": args.trials,
                       "warmup_trials_per_backend_and_verifier_and_size": 1,
                       "backends": p2.BACKENDS, "verifiers": MODES},
        "method": [
            "Run the installed CLI sequentially outside checkout, using the archived Phase 2 manifest and request hashes.",
            "Pair default matrix and exact invocations adjacent within each backend; all six backend orders balance verifier order.",
            "Complete wall time includes files and profiling. Reference timing is the actual direct command stage.",
            "The profile is not a difference of independent timing medians; ratios use matched runs.",
            "Linux wait4 reports per waited CLI ru_maxrss in KiB, not concurrent process-tree RSS.",
            "Receipt/record hashes identify bytes, not an executor or proof of authenticity.",
        ],
        "groups": groups,
    }
    report["record_sha256"] = sha256(canonical_json(report))
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(report, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
