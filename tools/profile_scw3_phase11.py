"""Time narrowly scoped Lean SCW3 stages and preserve last-stage timeout diagnostics."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import benchmark_scw3_lean as baseline
from tools import verify_clifford_scw3_lean as historical

ENTRY = ROOT / "research/clifford-phase11/ProfiledScw3Stages.lean"
DEFAULT_CASES = [0, 1, 4, 6, 7, 8, 12, 14, 16, 20, 21]
STAGES = (
    "read_inputs", "decode_reencode", "request_binding_shape", "literal_original",
    "typed_request", "transition_replay", "terminal_pack_binding", "terminal_duals",
    "amplitude_preparation", "projection_marginal_preparation", "final_checked_bridge",
    "unchanged_acceptance_guard_not_part_of_stage_breakdown",
)
BASE = "697cf77"


def packet(stderr):
    complete = {}
    events = []
    started = None
    remainder = []
    for row in stderr.decode("utf-8", "replace").splitlines():
        parts = row.split()
        if len(parts) == 2 and parts[0] == "PHASE11_BEGIN":
            label = parts[1]
            if started is not None or len(complete) >= len(STAGES) or label != STAGES[len(complete)]:
                raise ValueError("inconsistent diagnostic begin-stage order")
            started = label
            events.append(["begin", label])
        elif len(parts) == 3 and parts[0] == "PHASE11_DONE":
            label, ns = parts[1], int(parts[2])
            if started != label or ns < 0:
                raise ValueError("inconsistent diagnostic finish-stage record")
            complete[label] = ns
            events.append(["done", label, ns])
            started = None
        else:
            remainder.append(row)
    return complete, started, events, "\n".join(remainder)[:2600]


def bound_labels(stages):
    return {stage: stages[stage] for stage in STAGES if stage in stages}


def run_case(args, index, cpu):
    cases, _ = baseline.inventory()
    fixture, request, exp = cases[index]
    record = {"index": index, "fixture": fixture, "request_sha256": exp["request_sha256"],
              "expected_status": exp["status"], "pinned_cpu": cpu,
              "gate_count": len(request["circuit"]["gates"])}
    start = perf_counter_ns()
    try:
        cert = baseline.v3.build_certificate(request)
    except (OSError, ValueError, RuntimeError) as exc:
        record.update(producer_build_ns=perf_counter_ns()-start, status=baseline.classify(
            exc, exp["status"], {"producer_build_ns": perf_counter_ns()-start}), diagnostic=str(exc)[:2100])
        return record
    record["producer_build_ns"] = perf_counter_ns()-start
    baseline.need(exp["status"] == "PASS", "expected producer limit unexpectedly admitted")
    start = perf_counter_ns()
    raw = baseline.wire.encode(cert)
    record.update(wire_encode_ns=perf_counter_ns()-start, certificate_bytes=len(raw),
                  certificate_file_sha256=baseline.sha(raw), advertised_seal=cert["record_sha256"])
    with TemporaryDirectory(prefix="scw3-phase11-profile-") as dest:
        cp, rp = Path(dest)/"certificate.scw3", Path(dest)/"expected.json"
        progress=Path(dest)/"progress.txt"
        start = perf_counter_ns()
        cp.write_bytes(raw)
        rp.write_bytes(baseline.v2.canonical(request))
        record["stage_files_ns"] = perf_counter_ns()-start
        env = {k:v for k,v in os.environ.items() if not k.startswith(("LEAN_", "SHARKBYTE_SCW3_"))}
        env.update(LEAN_PATH=str(args.objects), SHARKBYTE_SCW3_CERTIFICATE=str(cp),
                   SHARKBYTE_SCW3_EXPECTED=str(rp), SHARKBYTE_SCW3_PROFILE_EVENTS=str(progress))
        command = ["taskset", "-c", str(cpu), str(args.lean), "--trust=0", str(ENTRY)]
        start = perf_counter_ns()
        proc = subprocess.Popen(command, env=env, cwd=ROOT, start_new_session=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        record["spawn_ns"] = perf_counter_ns()-start
        timed_out = False
        before_wait = perf_counter_ns()
        try:
            stdout, stderr = proc.communicate(timeout=args.deadline)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            stdout, stderr = proc.communicate()
        record["instrumented_process_through_exit_ns"] = perf_counter_ns()-start
        record["communicate_through_exit_ns"] = perf_counter_ns()-before_wait
        try:
            stages, unfinished, events, other = packet(progress.read_bytes() if progress.is_file() else b"")
            stderr_other = (other+"\n"+stderr.decode("utf-8", "replace"))[:2600]
            record.update(completed_intervals_ns=bound_labels(stages), stage_events=events,
                          last_started_unfinished_stage=unfinished, process_status=proc.returncode)
        except ValueError as exc:
            record.update(status="INVALID_PROFILER_TELEMETRY", diagnostic=str(exc))
            return record
        if timed_out:
            record.update(status="TIMEOUT_CENSORED",
                          diagnostic="deadline elapsed in diagnostic Lean subprocess; not a proof rejection")
            return record
        sanitized = stderr_other.replace(dest, "<fixture-directory>").replace(str(ROOT), "<checkout>")
        if proc.returncode:
            diag = (sanitized+"\n"+stdout.decode("utf-8","replace"))[:2600]
            diag = diag.replace(dest,"<fixture-directory>").replace(str(ROOT),"<checkout>")
            record.update(status="LEAN_OR_DIAGNOSTIC_ERROR", diagnostic=diag)
            return record
        try:
            baseline.need(tuple(stages) == STAGES and unfinished is None,
                          "profiler claimed success without every interval including the unchanged guard")
            start = perf_counter_ns()
            record["verified_seal"] = baseline.verify_lean_body(stdout, cert["record_sha256"])
            record["host_exact_seal_check_ns"] = perf_counter_ns()-start
            record["status"] = "PASS"
        except ValueError as exc:
            record.update(status="INTEGRITY_OR_TELEMETRY_FAILURE", diagnostic=str(exc))
    return record


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lean", required=True, type=Path)
    p.add_argument("--objects", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--deadline", default=18.0, type=float)
    p.add_argument("--cases", nargs="+", default=DEFAULT_CASES, type=int)
    p.add_argument("--cpus", nargs="+", default=[0,1], type=int)
    args = p.parse_args()
    allowed = os.sched_getaffinity(0)
    if args.output.exists() or not 3 <= args.deadline <= 120 or len(args.cpus) != len(set(args.cpus)) \
            or not 1 <= len(args.cpus) <= 4 or not set(args.cpus) <= allowed:
        p.error("choose new output, 3–120s bounds, and 1–4 distinct allowed CPUs")
    cases, archive_sha = baseline.inventory()
    if len(args.cases) != len(set(args.cases)) or not set(args.cases) <= set(range(len(cases))):
        p.error("unknown or repeated case index")
    args.lean = args.lean.resolve(strict=True)
    args.objects = args.objects.resolve(strict=True)
    receipt_path=ROOT/"evidence/rust-quantum-phase10/clean-lean-linux-x86_64.json"
    receipt_bytes=receipt_path.read_bytes()
    archive_receipt=json.loads(receipt_bytes)
    expected_objects={Path(k).stem:v for k,v in archive_receipt["generated_olean_sha256"].items()}
    def inspect_objects():
        return {p.stem: baseline.sha((args.objects/(p.stem+".olean")).read_bytes())
                for p in historical.source_plan()}
    lean_identity=baseline.sha(args.lean.read_bytes())
    baseline.need(archive_receipt["status"]=="PASS" and len(expected_objects)==19
                  and lean_identity==archive_receipt["compiler_sha256"]
                  and historical.check_version(args.lean)==archive_receipt["compiler"],
                  "archived compiler identity changed")
    baseline.need(inspect_objects()==expected_objects,
                  "trusted rebuilt Phase 9 objects differ from authoritative recorded hashes")
    files = [Path(__file__).resolve(),ENTRY,*historical.source_plan(),historical.ENTRY,
             ROOT/"tools/benchmark_scw3_lean.py",ROOT/"tools/verify_clifford_scw3_lean.py"]
    identities = {f.relative_to(ROOT).as_posix():baseline.sha(f.read_bytes()) for f in files}
    jobs=Queue()
    for i in args.cases:
        jobs.put(i)

    def consume(cpu):
        rows=[]
        while True:
            try:
                i=jobs.get_nowait()
            except Empty:
                return rows
            row=run_case(args,i,cpu)
            rows.append(row)
            print(i,row["fixture"],row["status"],row.get("last_started_unfinished_stage","-"),
                  row.get("diagnostic","")[:180],flush=True)

    with ThreadPoolExecutor(max_workers=len(args.cpus)) as pool:
        rows=sorted((r for result in pool.map(consume,args.cpus) for r in result),key=lambda r:r["index"])
    baseline.need(identities == {f.relative_to(ROOT).as_posix():baseline.sha(f.read_bytes()) for f in files},
                  "Lean or profile sources changed during measurement")
    baseline.need(inspect_objects()==expected_objects and receipt_bytes==receipt_path.read_bytes(),
                  "authoritative build receipt or trusted object bytes changed")
    report={
        "schema":"sharkbyte.scw3-phase11-profile/v1","parent_public_head_prefix":BASE,
        "recorded_utc":datetime.now(timezone.utc).isoformat(),"source_sha256":identities,
        "phase5_archive_sha256":archive_sha,"literal_diagnostic_lean_sha256":lean_identity,
        "trusted_object_sha256":expected_objects,"authoritative_phase10_build_receipt_file_sha256":baseline.sha(receipt_bytes),
        "cpu_slots":args.cpus,"per_child_deadline_s":args.deadline,"rows":rows,
        "notes":[
            "Separate instrumented literal Lean transcription; every successful profile rechecks independently through unchanged acceptBytes core.",
            "Whole instrumented wall time includes duplicate acceptance guard and is not normal verifier latency.",
            "Timed stages use direct boundaries, never subtract independent medians; timeout location is the last started unfinished stage, not attribution of all wall time.",
            "Final CheckedBridge.check includes another transition replay, binding and claim checks; do not interpret it as projection-only.",
            "Instrumentation can expose a bottleneck on this workload; does not prove a causal speedup of a proposed optimization.",
        ],
    }
    report["record_sha256"]=baseline.sha(baseline.v2.canonical(report))
    with args.output.open("xb") as handle:
        handle.write(gzip.compress(baseline.v2.canonical(report)+b"\n",mtime=0,compresslevel=9))


if __name__=="__main__":
    main()
