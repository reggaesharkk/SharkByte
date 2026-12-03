"""Measure build once and parse/replay independently per request on Phase 5's pinned corpus."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import platform
from queue import Empty, Queue
import random
import statistics
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
MODES = ("v2-json", "witness-json", "witness-binary")
FANOUTS = (1, 10, 100, 1000)
PHASE6_RAW = ROOT / "evidence/rust-quantum-phase6/witness-benchmark-linux-x86_64.json.gz"
PHASE6_RAW_SHA256 = "092173692d17561dc582978dd5dae7ed9f8937ff2128774ecd1a04edffb39414"
PHASE6_CROSSCHECK = ROOT / "evidence/rust-quantum-phase6/exact-crosscheck.jsonl"
# Predeclared 1000-recipient stratum covers all seven admitted families with
# CPU-bounded moderate examples; the rest are unmeasured at 1000.
STRATUM_1000 = {
    ("cluster-chain", 64), ("dense-quadratic-phase", 24), ("repeated-expand-contract", 6),
    ("seeded-mixed-clifford", 192), ("long-adjacent-cancellations", 128),
    ("nonzero-basis-signed", 120), ("seeded-inverse-roundtrip", 6),
}
SOURCES = (
    "tools/benchmark_clifford_fanout.py", "tools/benchmark_clifford_witness.py",
    "tools/benchmark_clifford_contract_v2.py", "tools/clifford_contract_v2.py",
    "tools/clifford_certificate.py", "tools/clifford_affine.py", "tools/clifford_research.py",
    "tools/clifford_witness_v3.py", "tools/clifford_witness_binary.py",
    "tools/clifford_witness_producer.py", "tools/clifford_witness_linear.py",
)


def run_child(p6, old, args):
    os.sched_setaffinity(0, {args.cpu})
    require = p6.require
    archived = json.load(sys.stdin)
    request = old.make_case(*old.CORPUS[args.case_index])
    require(old.sha(old.canonical(request)) == archived["request_sha256"], "Request SHA mismatch")
    build, encode, parse, verify = p6.load_adapter(args.child)
    before = p6.vmhwm_kib()
    t0 = perf_counter_ns()
    try:
        certificate = build(request)
    except (ValueError, RuntimeError, OSError) as exc:
        stop = perf_counter_ns()
        expected = archived["status"] == "EXPECTED_RESOURCE_REFUSAL"
        require(expected and old.resource_error(exc), f"Unexpected producer refusal: {exc}")
        print(json.dumps({
            "status": "EXPECTED_RESOURCE_REFUSAL", "diagnostic": str(exc),
            "build_ns": stop-t0, "parent_total_ns": stop-t0, "parent_cpu": args.cpu,
            "post_import_vmhwm_kib": before, "observed_vmhwm_kib": p6.vmhwm_kib(),
            "parse_calls": 0, "verified_replay_calls": 0,
        }, separators=(",", ":")))
        return
    t1 = perf_counter_ns()
    payload = encode(certificate)
    t2 = perf_counter_ns()
    require(archived["status"] == "PASS", "Expected resource refusal was not preserved")
    require(type(payload) is bytes and bool(payload), "Missing wire payload")
    del certificate

    parsing, checking, both = [], [], []
    for check_no in range(args.fanout):
        started = perf_counter_ns()
        decoded = parse(payload)
        parsed = perf_counter_ns()
        verdict = verify(decoded, request)
        ended = perf_counter_ns()
        parsing.append(parsed-started)
        checking.append(ended-parsed)
        both.append(ended-started)
        require(verdict.get("status") == "VERIFIED" and verdict.get("authenticated") is False
                and verdict.get("request_sha256") == archived["request_sha256"],
                "Fresh verifier failed independently bound replay")
        if check_no != args.fanout - 1:
            del decoded
    finished = perf_counter_ns()
    peak = p6.vmhwm_kib()
    amps, probs = p6.assert_claim_values(decoded, verdict, request, archived)
    output_sha = old.sha(payload)
    if args.child == MODES[0]:
        prior = archived["json_v2"]
        require(output_sha == prior["sha256"] and len(payload) == prior["complete_bytes"],
                "v2 JSON bytes differ from the pinned archive")
    require(peak >= before > 0, "Invalid VmHWM values")
    item = {
        "status": "PASS", "build_ns": t1-t0, "encode_ns": t2-t1, "fixed_production_ns": t2-t0,
        "parent_total_ns": finished-t0, "repeat_direct_ns": finished-t2, "parent_cpu": args.cpu,
        "wire_bytes": len(payload), "wire_sha256": output_sha,
        "wire_bytes_if_each_recipient_gets_one_copy": len(payload) * args.fanout,
        "compact_state_sha256": old.sha(old.canonical(decoded["state"])),
        "verified_claims_sha256": old.sha(old.canonical([amps, probs])),
        "parse_ns": parsing, "replay_ns": checking, "parse_and_replay_ns": both,
        "parse_calls": len(parsing), "verified_replay_calls": len(checking),
        "post_import_vmhwm_kib": before, "observed_vmhwm_kib": peak,
    }
    print(json.dumps(item, separators=(",", ":")))


def sample_runner(old, mode, index, fanout, cpu, metadata):
    started = perf_counter_ns()
    stdout = subprocess.check_output([
        sys.executable, "-I", str(Path(__file__).resolve()), "--child", mode,
        "--case-index", str(index), "--fanout", str(fanout), "--cpu", str(cpu),
    ], cwd=ROOT, input=old.canonical(metadata), timeout=400)
    outer = perf_counter_ns()-started
    return {**json.loads(stdout), "outer_spawn_workload_exit_ns": outer}


def stats(values):
    return {"median": statistics.median(values), "min": min(values), "max": max(values)}


def summarize(trials):
    keys = ["build_ns", "parent_total_ns", "observed_vmhwm_kib"]
    if trials[0]["status"] == "PASS":
        keys += ["encode_ns", "fixed_production_ns", "repeat_direct_ns"]
    summary = {name: stats([t[name] for t in trials]) for name in keys}
    if trials[0]["status"] == "PASS":
        for phase in ("parse_ns", "replay_ns", "parse_and_replay_ns"):
            summary[phase + "_per_recipient"] = stats([statistics.mean(t[phase]) for t in trials])
        summary["wire_bytes"] = trials[0]["wire_bytes"]
        summary["wire_bytes_if_each_recipient_gets_one_copy"] = trials[0]["wire_bytes_if_each_recipient_gets_one_copy"]
    return summary


def estimate(summary):
    base = summary[MODES[0]]
    estimates = {}
    for name in MODES[1:]:
        cur = summary[name]
        overhead = cur["fixed_production_ns"]["median"] - base["fixed_production_ns"]["median"]
        saving = (base["parse_and_replay_ns_per_recipient"]["median"]
                  - cur["parse_and_replay_ns_per_recipient"]["median"])
        estimates[name] = {
            "extra_fixed_build_and_encode_ns": overhead, "estimated_ns_saved_per_receiver": saving,
            "modeled_first_positive_fanout": max(1, int(overhead // saving) + 1) if saving > 0 else None,
            "scope": "linear illustration using this cell's observed stage summary; not a measured crossover",
        }
    return estimates


def cell(p6, old, index, archived, fanout, trials, cpu):
    family, qubits, length = old.CORPUS[index]
    minimalist = {k: archived[k] for k in (
        "status", "request_sha256", "json_v2", "selected_affine_signed_amplitudes",
        "exact_common_dyadic_marginal_by_outcome") if k in archived}
    by_mode = {mode: [] for mode in MODES}
    orders = []
    pairs = []
    initial = list(MODES)
    random.Random(old.SEED ^ index ^ fanout).shuffle(initial)
    for trial in range(trials):
        shift = trial % 3
        cycle = initial if (trial // 3) % 2 == 0 else initial[::-1]
        order = cycle[shift:] + cycle[:shift]
        orders.append(order)
        values = {}
        for pos, mode in enumerate(order):
            record = sample_runner(old, mode, index, fanout, cpu, minimalist)
            p6.require(record["status"] == archived["status"], "Historical admission outcome changed")
            if record["status"] == "PASS":
                p6.require(record["parse_calls"] == record["verified_replay_calls"] == fanout,
                           "Measured fanout did not independently parse and recheck each recipient")
                previous = by_mode[mode]
                p6.require(not previous or record["wire_sha256"] == previous[0]["wire_sha256"],
                           "Wire bytes changed between matched rounds")
            record.update(round=trial, round_position=pos)
            values[mode] = record
            by_mode[mode].append(record)
        if archived["status"] == "PASS":
            p6.require(len({r["compact_state_sha256"] for r in values.values()}) == 1
                       and len({r["verified_claims_sha256"] for r in values.values()}) == 1,
                       "Compared modes did not verify identical state and ordered claims")
            pairs.append({"round": trial, "parent_total_ratios_vs_v2_json":
                          {m: values[m]["parent_total_ns"] / values[MODES[0]]["parent_total_ns"]
                           for m in MODES[1:]}})
    summary = {name: summarize(rows) for name, rows in by_mode.items()}
    return {"case_index": index, "family": family, "qubits": qubits, "generator_length": length,
            "gate_count": archived["gate_count"], "request_sha256": archived["request_sha256"],
            "archived_status": archived["status"], "fanout": fanout, "cpu": cpu, "orders": orders,
            "timed_trials": by_mode, "raw_matched_ratios": pairs, "summary": summary,
            "modeled_break_even": estimate(summary) if archived["status"] == "PASS" else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cpus", nargs="+", type=int)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--public-base", default="e7d6c2ac6198fe40cfaa1df818eac98a113f6d1e")
    parser.add_argument("--child", choices=MODES)
    parser.add_argument("--case-index", type=int)
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--fanout", type=int)
    args = parser.parse_args()
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools import benchmark_clifford_witness as p6
    old = p6.helpers()
    if args.child:
        run_child(p6, old, args)
        return
    if not args.output or args.output.exists() or not 3 <= args.trials <= 12 or args.trials % 3:
        parser.error("choose 3–12 trials (multiple of three) and a new output")
    allowed = sorted(os.sched_getaffinity(0))
    cpus = args.cpus or allowed[:1]
    p6.require(len(cpus) == len(set(cpus)) and all(c in allowed for c in cpus),
               "CPU slots must be distinct and allowed")
    measure_sha = {file: old.identity(ROOT / file) for file in SOURCES}
    inventory, archive_sha = p6.read_archive(old)
    phase6_raw = gzip.decompress(PHASE6_RAW.read_bytes())
    p6.require(old.sha(phase6_raw) == PHASE6_RAW_SHA256, "Prior benchmark archive changed")
    p6raw = json.loads(phase6_raw)
    historical_xcheck_sha = old.identity(PHASE6_CROSSCHECK)
    p6.require(all(row["circuits"] == 2404 for row in
                   (json.loads(line) for line in PHASE6_CROSSCHECK.read_text().splitlines())),
               "Archived source no longer reports the historical 2404 controls")
    pending = Queue()
    keys = []
    for i, (metadata, _, archived) in enumerate(inventory):
        if args.smoke and i not in {0, 6, 20}:
            continue
        admit = archived["status"] == "PASS"
        if args.smoke or not admit:
            fanouts = (1, 10) if args.smoke and admit else (1,)
        else:
            fanouts = FANOUTS if metadata[:2] in STRATUM_1000 else FANOUTS[:3]
        prior = p6raw["cases"][i]
        p6.require(prior["request_sha256"] == archived["request_sha256"],
                   "Historical records identify distinct requests")
        cost = sum(prior["modes"][mode]["summary"]["parent_total_ns"]["median_ns"] for mode in MODES)
        for fanout in fanouts:
            keys.append((cost * fanout, i, fanout, archived))
    # Start predicted long jobs first to balance latency without inflating trial repetitions.
    for _, i, fanout, archived in sorted(keys, key=lambda k: (-k[0], k[1], k[2])):
        pending.put((i, fanout, archived))

    def consume(cpu):
        samples = []
        while True:
            try:
                i, fanout, archived = pending.get_nowait()
            except Empty:
                return samples
            item = cell(p6, old, i, archived, fanout, args.trials, cpu)
            print(f"PASS cpu={cpu} {item['family']} {item['qubits']}q fanout={fanout}", flush=True)
            samples.append(item)

    with ThreadPoolExecutor(max_workers=len(cpus)) as pool:
        batches = pool.map(consume, cpus)
        cells = sorted((item for batch in batches for item in batch),
                       key=lambda item: (item["case_index"], item["fanout"]))
    p6.require(measure_sha == {file: old.identity(ROOT / file) for file in SOURCES},
               "Benchmark sources changed mid-run")
    p6.require(historical_xcheck_sha == old.identity(PHASE6_CROSSCHECK),
               "Historical 2404 crosscheck bytes changed mid-run")
    report = {
        "schema": "sharkbyte.clifford-one-to-many-benchmark/v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"public_base": args.public_base, "source_file_sha256": measure_sha,
                   "phase5_archive_file_sha256": archive_sha,
                   "phase6_uncompressed_record_file_sha256": PHASE6_RAW_SHA256,
                   "phase6_historical_2404_archive_file_sha256": historical_xcheck_sha},
        "platform": {"system": platform.system(), "arch": platform.machine(),
                     "kernel_release": platform.release(), "python": platform.python_version(),
                     "python_compiler": platform.python_compiler(), "allowed_cpu_ids": allowed,
                     "cpu_slots": cpus, "scheduler_scope": "cgroup quota and residual contention not measured"},
        "parameters": {"trials_per_cell_mode": args.trials, "smoke_only": args.smoke,
                       "modes": MODES, "fanouts": FANOUTS, "measured_1000_stratum": sorted(STRATUM_1000),
                       "new_stim_run": False, "historical_2404_repeated": False},
        "notes": [
            "Fresh distinct process per mode/trial; matched cells use the same pinned CPU slot.",
            "Each admitted mode builds and encodes once per trial, then independently parses and replays each recipient in series without verifier caching.",
            "Parent directly brackets build through all checked recipients; no median subtraction for stages or measured totals.",
            "Raw per-recipient arrays retain distinct actual parser and checker durations. Last decoded state is checked against the archive.",
            "Parallel unrelated cells can contend. RSS is one per-process Linux VmHWM peak, not a contractual bound or process-tree sum.",
        ],
        "cells": cells,
    }
    report["record_sha256"] = old.sha(old.canonical(report))
    # Compact arrays are easier to transport; gzip header has no timestamp/name.
    payload = old.canonical(report) + b"\n"
    with args.output.open("xb") as handle:
        handle.write(gzip.compress(payload, compresslevel=9, mtime=0)
                     if args.output.suffix == ".gz" else payload)


if __name__ == "__main__":
    main()
