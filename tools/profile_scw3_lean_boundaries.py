"""Separate instrumented Lean stage observations and actual pinned-copy wrapper controls."""
import argparse
from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import benchmark_scw3_lean as compare
from tools import verify_clifford_scw3_compiled as pinned


def record(args):
    cases, archive_sha = compare.inventory()
    files = ("tools/profile_scw3_lean_boundaries.py", "tools/benchmark_scw3_lean.py",
             "tools/verify_clifford_scw3_compiled.py",
             "research/clifford-compiled/ProfiledScw3Entry.lean",
             "research/clifford-compiled/CompiledScw3Entry.lean")
    identities = {name: compare.sha((ROOT/name).read_bytes()) for name in files}
    rows = []
    for i in args.indices:
        fixture, request, expected = cases[i]
        row = {"fixture": fixture, "index": i, "request_sha256": expected["request_sha256"]}
        stages = {}
        row["instrumented_external_context_ns"] = stages
        with TemporaryDirectory(prefix="scw3-lean-profile-") as tmp:
            cp, rq = Path(tmp)/"cert.scw3", Path(tmp)/"expected.json"
            cert = compare.v3.build_certificate(request)
            cp.write_bytes(compare.wire.encode(cert))
            rq.write_bytes(compare.v2.canonical(request))
            try:
                rc, stdout, stderr = compare.execute_observed(
                    [args.profile, cp, rq], stages, seconds=args.deadline)
                if rc:
                    raise ValueError(stderr.decode("utf-8", "replace")[:2000].strip()
                                     or stdout.decode("utf-8", "replace")[:2000].strip()
                                     or f"profile Lean exit {rc}")
                lines = stdout.splitlines()
                compare.need(len(lines) == 3, "unexpected instrumented digest/body/profile framing")
                digest = compare.verify_lean_body(b"\n".join(lines[:2]), cert["record_sha256"])
                times = json.loads(lines[2])
                keys = {"read_ns", "decode_reencode_ns", "request_bind_shape_ns",
                        "extract_original_ns", "translate_check_ns"}
                compare.need(set(times) == keys and all(type(x) is int and x >= 0 for x in times.values()),
                             "invalid direct native timing data")
                row["profile_status"] = "PASS"
                row["direct_instrumented_stages_ns"] = times
                row["verified_seal"] = digest
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                row["profile_status"] = compare.classify(e, "PASS", stages)
                row["profile_diagnostic"] = str(e)[:2500]
            if i in args.wrapper_indices:
                timings = {}
                before = perf_counter_ns()
                try:
                    result = pinned.verify(args.ordinary, args.ordinary_sha256, cp, rq, profile=timings)
                    compare.need(result["status"] == "VERIFIED_BY_COMPILED_LEAN"
                                 and result["input_certificate_sha256"] == compare.sha(cp.read_bytes())
                                 and result["request_sha256"] == expected["request_sha256"]
                                 and result["record_sha256"] == cert["record_sha256"],
                                 "pinned standalone wrapper returned unexpected identity")
                    row["pinned_wrapper_status"] = "PASS"
                    row["pinned_wrapper_verdict"] = result
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
                    row["pinned_wrapper_status"] = "TIMEOUT" if "timed out" in str(e) else compare.classify(e, "PASS", {})
                    row["pinned_wrapper_diagnostic"] = str(e)[:2500]
                row["pinned_wrapper_direct_total_ns"] = perf_counter_ns()-before
                row["pinned_wrapper_existing_profile_ns"] = timings
        rows.append(row)
        print(i, fixture, row["profile_status"], row.get("pinned_wrapper_status", ""), flush=True)
    compare.need(identities == {f: compare.sha((ROOT/f).read_bytes()) for f in files},
                 "profile sources changed during measurement")
    report = {
        "schema": "sharkbyte.scw3-lean-instrumented-boundaries/v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "sources": identities, "phase5_archive_sha256": archive_sha,
        "ordinary_sha256": args.ordinary_sha256, "profile_sha256": args.profile_sha256,
        "fixed_cpu": args.cpu, "instrumented_deadline_seconds": args.deadline,
        "rows": rows, "notes": [
            "A separate profiled executable emits two canonical proof lines plus one telemetry line.",
            "The profiled binary re-runs unchanged guarded acceptance outside the stage timers; its elapsed time is not an ordinary checker latency.",
            "translate_check combines typed proof preparation and checked replay; no residual-by-subtraction claim.",
            "The original compiled host wrapper separately performs actual digest pin + copy + snapshot, bounded subprocess and seal check.",
        ],
    }
    report["record_sha256"] = compare.sha(compare.v2.canonical(report))
    with args.output.open("xb") as stream:
        stream.write(gzip.compress(compare.v2.canonical(report)+b"\n", mtime=0))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", required=True, type=Path)
    p.add_argument("--profile-sha256", required=True)
    p.add_argument("--ordinary", required=True, type=Path)
    p.add_argument("--ordinary-sha256", required=True)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--indices", nargs="+", type=int, default=[0, 3, 13, 14, 21])
    p.add_argument("--wrapper-indices", nargs="+", type=int, default=[0, 14])
    p.add_argument("--cpu", type=int, default=5)
    p.add_argument("--deadline", type=float, default=18.0)
    args=p.parse_args()
    if args.output.exists() or not 3 <= args.deadline <= 120 or args.cpu not in os.sched_getaffinity(0):
        p.error("new output path, bounded deadline and eligible CPU required")
    os.sched_setaffinity(0, {args.cpu})
    for attr, pin in (("ordinary",args.ordinary_sha256), ("profile",args.profile_sha256)):
        path = getattr(args,attr).resolve(strict=True)
        setattr(args,attr,path)
        if compare.sha(path.read_bytes()) != pin:
            p.error(f"{attr} executable digest mismatch")
    record(args)


if __name__ == "__main__":
    main()
