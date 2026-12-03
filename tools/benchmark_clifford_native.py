"""Paired full-path native/Python v3 and legacy measurements on the Phase 5 corpus."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import benchmark_clifford_witness as prior

NATIVE_JSON = "native-json"
NATIVE_BINARY = "native-SCW3"
MODES = (*prior.MODES, NATIVE_JSON, NATIVE_BINARY)
BASE = "e7d6c2ac6198fe40cfaa1df818eac98a113f6d1e"
RUST_SOURCE = "native/sharkbyte-rust/examples/clifford_witness_native.rs"


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_path(file):
    h = hashlib.sha256()
    with Path(file).open("rb") as stream:
        for segment in iter(lambda: stream.read(65536), b""):
            h.update(segment)
    return h.hexdigest()


def adapter(mode, executable, digest):
    if mode in prior.MODES:
        return prior.load_adapter(mode)
    from tools import clifford_native as native
    wire_mode = prior.WITNESS_JSON if mode == NATIVE_JSON else prior.WITNESS_BINARY
    _, encode, parse, verify = prior.load_adapter(wire_mode)

    def generate(request):
        return native.make_certificate(request, executable, digest)

    return generate, encode, parse, verify


def stages_summary(rows):
    def describe(items):
        return {"min_ns": min(items), "median_ns": median(items), "max_ns": max(items)}

    return {key: describe([r["stages_ns"][key] for r in rows if key in r["stages_ns"]])
            for key in rows[0]["stages_ns"]}


def case_memory(args):
    i, mode = args.case_index, args.memory
    old = prior.helpers()
    request = old.make_case(*old.CORPUS[i])
    archived = json.load(sys.stdin)
    call = adapter(mode, args.worker, args.worker_sha256)
    before = prior.vmhwm_kib()
    sample = prior.benchmark_call(mode, call, request, archived)
    after = prior.vmhwm_kib()
    # RUSAGE_CHILDREN is the maximum RSS of any waited-on child, not a
    # simultaneous family RSS. There is no native worker in Python-only mode.
    import resource
    child_max = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return {"status": sample["status"], "fixture_and_import_peak_kib": before,
            "python_parent_peak_kib": after, "waited_for_child_peak_kib": child_max,
            "inside_pipeline_ns": sample["parent_total_ns"]}


def memory(args, index, mode, archived):
    minimal = {key: archived[key] for key in (
        "status", "request_sha256", "json_v2", "selected_affine_signed_amplitudes",
        "exact_common_dyadic_marginal_by_outcome",
    ) if key in archived}
    cmd = [sys.executable, "-I", str(Path(__file__).resolve()), "--worker", str(args.worker),
           "--worker-sha256", args.worker_sha256, "--memory", mode, "--case-index", str(index)]
    start = perf_counter_ns()
    out = subprocess.check_output(cmd, input=prior.helpers().canonical(minimal),
                                  cwd=ROOT, timeout=90)
    total = perf_counter_ns() - start
    return {**json.loads(out), "outer_fresh_python_process_ns": total}


def report(args):
    corpus, archive_hash = prior.read_archive(prior.helpers())
    adapters = {mode: adapter(mode, args.worker, args.worker_sha256) for mode in MODES}
    files = ("tools/benchmark_clifford_native.py", "tools/benchmark_clifford_witness.py",
             "tools/clifford_native.py", "tools/clifford_witness_v3.py",
             "tools/clifford_witness_linear.py", "tools/clifford_witness_producer.py",
             "tools/clifford_witness_binary.py", "tools/clifford_contract_v2.py",
             "tools/clifford_certificate.py", "native/sharkbyte-rust/Cargo.lock", RUST_SOURCE)
    source = {f: sha_path(ROOT / f) for f in files}
    cases = []
    for i, (fixture, request, archived) in enumerate(corpus):
        def invoke(mode):
            return prior.benchmark_call(mode, adapters[mode], request, archived)
        expected = "PASS" if archived["status"] == "PASS" else "EXPECTED_RESOURCE_REFUSAL"
        warm = {mode: invoke(mode) for mode in MODES}
        trials = {mode: [] for mode in MODES}
        orders = []
        for repeat in range(args.trials):
            phase = (i + repeat) % len(MODES)
            order = MODES[phase:] + MODES[:phase]
            orders.append(order)
            for mode in order:
                trials[mode].append(invoke(mode))
        passed = all(row["status"] == expected
                     for mode in MODES for row in (warm[mode], *trials[mode]))
        same_states = (expected != "PASS" or passed and len({
            row["compact_state_sha256"]
            for mode in MODES for row in (warm[mode], *trials[mode])}) == 1)
        prior.require(passed and same_states, f"native parity/refusal regression on {fixture}: {warm}")
        records = {}
        for mode, rows in trials.items():
            parent = [r["parent_total_ns"] for r in rows]
            m = memory(args, i, mode, archived) if sys.platform.startswith("linux") else None
            prior.require(m is None or m["status"] == expected, "fresh memory run disagreed")
            records[mode] = {"warmup": warm[mode], "trials": rows, "stage_summary": stages_summary(rows),
                             "full_parent_ns": {"min": min(parent), "median": median(parent),
                                                "max": max(parent)}, "isolated_memory": m}
        cases.append({"fixture": fixture, "request_sha256": archived["request_sha256"],
                      "status": expected, "order": orders, "modes": records})
    prior.require(source == {f: sha_path(ROOT / f) for f in files},
                  "source changed during native benchmark")
    prior.require(args.worker_sha256 == sha_path(args.worker), "worker changed during benchmark")
    stamped = {"schema": "sharkbyte-clifford-native-full-pipeline-benchmark/v1",
               "recorded_utc": datetime.now(timezone.utc).isoformat(),
               "base_commit": BASE, "phase5_archive_sha256": archive_hash,
               "source_sha256": source, "worker_sha256": args.worker_sha256,
               "compiler_user_supplied": args.compiler, "trials_per_mode": args.trials,
               "host": {"platform": platform.platform(), "machine": platform.machine(),
                        "cpu_count_reported": os.cpu_count(), "python": sys.version},
               "scope": ("complete host-side certificate production, encode, parse and independent "
                         "verify; native production includes identity and worker spawn; no file I/O "
                         "or outer CLI startup in stage timing; memory captured in fresh process"),
               "cases": cases}
    stamped["record_sha256"] = sha_bytes(prior.helpers().canonical(stamped))
    return stamped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--worker-sha256", required=True)
    parser.add_argument("--compiler")
    parser.add_argument("--trials", type=int, choices=(5, 10, 15), default=5)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--memory", choices=MODES)
    parser.add_argument("--case-index", type=int)
    args = parser.parse_args()
    args.worker = args.worker.resolve()
    if args.memory:
        if not sys.platform.startswith("linux") or args.case_index not in range(21):
            parser.error("memory observations require Linux and a valid case index")
        print(json.dumps(case_memory(args), sort_keys=True))
        return
    if args.output is None or not args.compiler or args.worker_sha256 != sha_path(args.worker):
        parser.error("need output, actual compiler version and matching worker SHA-256")
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report(args), stream, sort_keys=True, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
