"""Bounded Phase 5 plus sparse GHZ comparison of actual independent SCW3 checkers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
from queue import Empty, Queue
import re
import signal
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import benchmark_clifford_witness as archive
from tools import clifford_contract_v2 as v2
from tools import clifford_witness_v3 as v3
from tools import clifford_witness_binary as wire
from tools import verify_clifford_scw3_lean as source

BASE = "a8bb98ef26f96c5e2eb22a964dc5f1c2c6936d3c"
MODES = ("python-v2-json", "python-v3-json", "python-v3-SCW3",
         "lean-phase9-source", "lean-compiled-direct", "lean-compiled-instrumented")
SOURCES = (
    "tools/benchmark_scw3_lean.py", "tools/benchmark_clifford_witness.py",
    "tools/benchmark_clifford_contract_v2.py", "tools/clifford_contract_v2.py",
    "tools/clifford_certificate.py", "tools/clifford_affine.py", "tools/clifford_research.py",
    "tools/clifford_witness_v3.py", "tools/clifford_witness_producer.py",
    "tools/clifford_witness_linear.py", "tools/clifford_witness_binary.py",
    "tools/verify_clifford_scw3_lean.py",
)


def need(condition, diagnostic):
    if not condition:
        raise ValueError(diagnostic)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def sparse_ghz():
    n = 1000
    all_bits = (1 << n) - 1
    request = {
        "schema": v2.REQUEST_SCHEMA, "policy": v2.POLICY, "circuit": {
            "qubits": n, "initial_basis": 0,
            "gates": [["h", [0]], *[["cx", [i-1, i]] for i in range(1, n)], ["z", [n-1]]]},
        "amplitude_queries": [0, 2, all_bits],
        "probability_queries": [{"wires": [n-1, 0, n//2, 1], "outcome": i} for i in (0, 1, 15)],
    }
    expected = {
        "status": "PASS", "request_sha256": sha(v2.canonical(request)),
        "selected_affine_signed_amplitudes": [[1, 1], [0, 0], [-1, 1]],
        "exact_common_dyadic_marginal_by_outcome": [[1, 1]] + [[0, 0]]*14 + [[1, 1]],
    }
    return ("signed-GHZ-sparse", n, 0), request, expected


def inventory():
    cases, digest = archive.read_archive(archive.helpers())
    return [*cases, sparse_ghz()], digest


def timed(stages, key, function):
    start = perf_counter_ns()
    try:
        return function()
    finally:
        stages[key] = perf_counter_ns() - start


def parser_and_verifier(mode):
    if mode == "python-v2-json":
        return v2.build_certificate, v2.canonical, v2.parse_certificate, v2.verify
    if mode == "python-v3-json":
        return v3.build_certificate, v3.canonical, v3.parse_certificate, v3.verify
    return v3.build_certificate, wire.encode, wire.decode, v3.verify


def verify_lean_body(stdout, expected_seal):
    lines = stdout.splitlines()
    need(len(lines) == 2 and re.fullmatch(b"[0-9a-f]{64}", lines[0]) is not None,
         "unexpected two-line Lean digest/body framing")
    digest = lines[0].decode("ascii")
    need(sha(lines[1]) == digest == expected_seal, "Lean canonical seal did not bind expected proof")
    return digest


def execute_observed(cmd, stages, env=None, seconds=20.0):
    start = perf_counter_ns()
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stages["process_spawn_call_ns"] = perf_counter_ns()-start
    start_wait = perf_counter_ns()
    try:
        out, err = proc.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise
    finally:
        stages["process_communicate_wait_exit_ns"] = perf_counter_ns()-start_wait
    return proc.returncode, out, err


def warm_prepare(lean, directory):
    need((directory / "phase9-manifest.json").is_file(),
         "trusted Phase 9 cache/manifest unavailable; benchmark does not initiate Lean compilation")
    return source.prepare(lean, directory)


def phase9_api(args, cp, rq, expected_seal, stages):
    # Wrap only observability. Source entry, warm source/object checks, staging,
    # canonical SHA verification and returned result remain historical code.
    actual_prepare = source.prepare
    actual_bounded_regular = source.bounded_regular
    original_lean_run = source.lean_run

    def observer_prepare(lean, directory):
        need((directory / "phase9-manifest.json").is_file(), "trusted Phase 9 manifest missing")
        return timed(stages, "warm_identity_reuse_ns", lambda: actual_prepare(lean, directory))

    def observer_read(path, cap):
        key = "bounded_certificate_read_ns" if Path(path) == cp else "bounded_request_read_ns"
        return timed(stages, key, lambda: actual_bounded_regular(path, cap))

    def observer_run(cmd, env, seconds):
        # It is mandatory to use the exact checked object cache; no compiler
        # invocation, module rewrite, or unavailable-object fallback.
        need(Path(cmd[-1]) == source.ENTRY, "refusing to compile in benchmark timing path")
        deadline = min(args.deadline, seconds)
        rc, out, err = execute_observed(cmd, stages, env, deadline)
        if rc:
            raise ValueError((out + b"\n" + err).decode("utf-8", errors="replace")[:2000].strip()
                             or f"Lean source process exit {rc}")
        return out

    with ExitStack() as stack:
        stack.enter_context(patch.object(source, "prepare", observer_prepare))
        stack.enter_context(patch.object(source, "bounded_regular", observer_read))
        if args.primary_native_process_observation:
            stack.enter_context(patch.object(source, "lean_run", observer_run))
        else:
            def actual_run_capped(cmd, env, seconds):
                need(Path(cmd[-1]) == source.ENTRY, "refusing to compile in benchmark timing path")
                return timed(stages, "historical_source_process_wall_ns", lambda:
                             original_lean_run(cmd, env, min(args.deadline, seconds)))
            stack.enter_context(patch.object(source, "lean_run", actual_run_capped))
        result = source.verify(args.lean, args.objects, cp, rq)
    need(result["status"] == "VERIFIED_BY_LEAN" and result["authenticated"] is False
         and result["record_sha256"] == expected_seal, "unexpected source Lean verdict")
    return result


def compiler_accept(args, mode, cp, rq, expected_seal, stages):
    exe = args.profile_executable if mode == "lean-compiled-instrumented" else args.compiled_executable
    pin = args.profile_sha256 if mode == "lean-compiled-instrumented" else args.compiled_sha256
    need(exe is not None, "pinned compiled executable unavailable")
    need(timed(stages, "compiled_worker_identity_ns", lambda: sha(exe.read_bytes())) == pin,
         "compiled checker digest mismatch")
    # Scratch path is private to this subprocess, and executable is the
    # caller's explicitly approved local build. This is NOT the release
    # sandbox or general immutable-media handoff.
    rc, out, err = execute_observed([exe, cp, rq], stages, seconds=args.deadline)
    if rc:
        raise ValueError(err.decode("utf-8", errors="replace")[:2000].strip()
                         or out.decode("utf-8", errors="replace")[:2000].strip()
                         or f"compiled Lean exit {rc}")
    digest = timed(stages, "host_output_seal_check_ns", lambda: verify_lean_body(out, expected_seal))
    profile = err.decode("utf-8", "replace")[:12000] if mode == "lean-compiled-instrumented" else None
    return {"status": "VERIFIED_BY_LEAN", "authenticated": False, "record_sha256": digest,
            "instrumented_stderr": profile}


def classify(error, expected, stages):
    if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
        return "TIMEOUT"
    message = str(error).lower()
    if expected != "PASS" and "producer_build_ns" in stages and "wire_encode_ns" not in stages:
        if archive.helpers().resource_error(error):
            return "EXPECTED_RESOURCE_REFUSAL"
    if any(marker in message for marker in ("maximum recursion depth", "maxrecdepth",
                                             "heartbeats", "out of memory", "stack overflow",
                                             "budget exceeded", "failed to allocate")):
        return "RESOURCE_LIMIT"
    if any(mark in message for mark in ("unavailable", "no such file", "manifest missing")):
        return "NOT_RUN_OR_TOOL_UNAVAILABLE"
    if "seal" in message or "digest mismatch" in message:
        return "INTEGRITY_FAILURE"
    return "REJECTED_OR_ERROR"


def child(args):
    if args.cpu is not None:
        os.sched_setaffinity(0, {args.cpu})
    cases, _ = inventory()
    fixture, request, expected = cases[args.case_index]
    mode = args.child
    build, encode, parse, verify = parser_and_verifier(mode)
    st = {}
    row = {"mode": mode, "fixture": fixture, "request_sha256": expected["request_sha256"],
           "expected_outcome": expected["status"], "cpu": args.cpu}
    initial_vmhwm = archive.vmhwm_kib()
    first = perf_counter_ns()
    try:
        cert = timed(st, "producer_build_ns", lambda: build(request))
        need(expected["status"] == "PASS", "expected resource refusal unexpectedly admitted")
        encoded = timed(st, "wire_encode_ns", lambda: encode(cert))
        row.update(output_bytes=len(encoded), output_sha256=sha(encoded),
                   advertised_seal=cert["record_sha256"])
        if mode == "python-v2-json" and "json_v2" in expected:
            need(row["output_sha256"] == expected["json_v2"]["sha256"]
                 and row["output_bytes"] == expected["json_v2"]["complete_bytes"],
                 "legacy v2 JSON drifted from the pinned Phase 5 bytes")
        if mode.startswith("python"):
            parsed = timed(st, "wire_decode_and_validation_ns", lambda: parse(encoded))
            verdict = timed(st, "python_independent_replay_ns", lambda: verify(parsed, request))
            need(verdict["status"] == "VERIFIED" and verdict["authenticated"] is False
                 and verdict["record_sha256"] == cert["record_sha256"]
                 and verdict["request_sha256"] == expected["request_sha256"], "unexpected Python verdict")
            need(parsed == cert, "wire round-trip changed the certificate object")
        else:
            with TemporaryDirectory(prefix="scw3-leancmp-") as stage:
                cp, rq = Path(stage)/"cert.scw3", Path(stage)/"expected.json"
                def stage_bytes():
                    cp.write_bytes(encoded)
                    rq.write_bytes(v2.canonical(request))
                timed(st, "stage_independent_inputs_ns", stage_bytes)
                if mode == "lean-phase9-source":
                    verdict = timed(st, "phase9_verifier_total_ns", lambda:
                                    phase9_api(args, cp, rq, cert["record_sha256"], st))
                else:
                    verdict = timed(st, "compiled_verifier_total_ns", lambda:
                                    compiler_accept(args, mode, cp, rq, cert["record_sha256"], st))
        row["direct_pipeline_total_ns"] = perf_counter_ns() - first
        claims = archive.assert_claim_values(cert, verdict, request, expected)
        row.update(status="PASS", verdict=verdict, compact_state_sha256=sha(v2.canonical(cert["state"])),
                   ordered_claims_sha256=sha(v2.canonical(claims)))
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        row["direct_pipeline_total_ns"] = perf_counter_ns() - first
        row.update(status=classify(exc, expected["status"], st), diagnostic=str(exc)[:2500],
                   error_type=type(exc).__name__)
    import resource
    row.update(stages_ns=st, post_import_vmhwm_kib=initial_vmhwm,
               parent_vmhwm_kib=archive.vmhwm_kib(),
               waited_child_rusage_maxrss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    return row


def launch(args, mode, index, cpu):
    cmd = [sys.executable, "-I", str(Path(__file__).resolve()), "--child", mode,
           "--case-index", str(index), "--deadline", str(args.deadline), "--cpu", str(cpu)]
    for key, value in (("--lean", args.lean), ("--objects", args.objects),
                       ("--compiled-executable", args.compiled_executable),
                       ("--compiled-sha256", args.compiled_sha256),
                       ("--profile-executable", args.profile_executable),
                       ("--profile-sha256", args.profile_sha256)):
        if value is not None:
            cmd += [key, str(value)]
    if args.primary_native_process_observation:
        cmd += ["--primary-native-process-observation"]
    started = perf_counter_ns()
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=True)
    outer_cap = args.deadline + 7.0
    try:
        stdout, stderr = proc.communicate(timeout=outer_cap)
    except subprocess.TimeoutExpired:
        # Scoped to this newly created local benchmark process group.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        return {"status": "TIMEOUT", "diagnostic": "outer per-case subprocess deadline",
                "outer_python_process_ns": perf_counter_ns()-started,
                "case_index": index, "mode": mode, "cpu": cpu}
    elapsed = perf_counter_ns()-started
    if proc.returncode:
        return {"status": "HARNESS_ERROR", "diagnostic": stderr.decode("utf-8", "replace")[:2500],
                "outer_python_process_ns": elapsed, "case_index": index, "mode": mode, "cpu": cpu}
    try:
        row = json.loads(stdout)
    except json.JSONDecodeError:
        row = {"status": "HARNESS_ERROR", "diagnostic": "invalid benchmark child JSON"}
    row.update(outer_python_process_ns=elapsed, case_index=index)
    return row


def comparison(args):
    cases, digest = inventory()
    modes = args.modes or list(MODES[:4])
    sources = SOURCES + tuple(p.relative_to(ROOT).as_posix()
                              for p in [*source.source_plan(), source.ENTRY])
    identities = {path: sha((ROOT / path).read_bytes()) for path in sources}
    observed = {}
    if "lean-phase9-source" in modes:
        if args.lean and args.objects and (args.objects/"phase9-manifest.json").is_file():
            st = {}
            manifest, _ = timed(st, "direct_warm_identity_preflight_ns",
                                lambda: warm_prepare(args.lean, args.objects))
            observed = {**st, "phase9_build_manifest_file_sha256":
                        sha((args.objects/"phase9-manifest.json").read_bytes()),
                        "phase9_build_identity": manifest["identity"],
                        "phase9_objects": manifest["objects"]}
    queue = Queue()
    choices = list(range(len(cases))) if not args.smoke else [0, 6, 20, 21]
    for index in choices:
        queue.put(index)

    def each(cpu):
        ready = []
        while True:
            try:
                index = queue.get_nowait()
            except Empty:
                return ready
            fixture, request, expected = cases[index]
            record = {"index": index, "fixture": fixture, "gate_count": len(request["circuit"]["gates"]),
                      "expected_status": expected["status"], "cpu": cpu,
                      "request_sha256": expected["request_sha256"], "modes": {}, "mode_order": []}
            for r in range(args.trials):
                off = (r+index) % len(modes)
                ordered = modes[off:] + modes[:off]
                record["mode_order"].append(ordered)
                for mode in ordered:
                    arr = record["modes"].setdefault(mode, [])
                    if mode.startswith("lean") and arr and arr[-1]["status"] in (
                            "TIMEOUT", "RESOURCE_LIMIT", "NOT_RUN_OR_TOOL_UNAVAILABLE",
                            "REJECTED_OR_ERROR", "INTEGRITY_FAILURE", "HARNESS_ERROR",
                            "REPLAY_NOT_REPEATED_AFTER_FAILURE"):
                        arr.append({"status": "REPLAY_NOT_REPEATED_AFTER_FAILURE",
                                    "original_status": arr[0]["status"], "mode": mode, "cpu": cpu})
                        continue
                    row = launch(args, mode, index, cpu)
                    arr.append(row)
            accepted = [a for arr in record["modes"].values() for a in arr if a["status"] == "PASS"]
            actual = {(a["compact_state_sha256"], a["ordered_claims_sha256"]) for a in accepted}
            need(len(actual) <= 1, "admitted modes differ on signed state or ordered claims")
            print(f"{index} {fixture[0]} {fixture[1]}q " +
                  " ".join(mode + "=" + values[0]["status"] for mode, values in record["modes"].items()),
                  flush=True)
            ready.append(record)

    with ThreadPoolExecutor(max_workers=len(args.cpus)) as pool:
        rows = sorted((x for arr in pool.map(each, args.cpus) for x in arr), key=lambda x:x["index"])
    need(identities == {path: sha((ROOT/path).read_bytes()) for path in sources},
         "benchmark/formal sources changed while measuring")
    if args.objects is not None and observed:
        need(sha((args.objects/"phase9-manifest.json").read_bytes()) ==
             observed["phase9_build_manifest_file_sha256"], "cache manifest changed during run")
    for path, pin in ((args.compiled_executable,args.compiled_sha256),
                      (args.profile_executable,args.profile_sha256)):
        if path is not None:
            need(sha(path.read_bytes()) == pin, "compiled executable changed")
    report = {
        "schema": "sharkbyte.scw3-independent-checker-benchmark/v1", "public_base": BASE,
        "recorded_utc": datetime.now(timezone.utc).isoformat(), "phase5_archive_file_sha256": digest,
        "source_sha256": identities, "trusted_warm_source_info": observed,
        "modes": modes, "trials": args.trials, "deadline_seconds_per_lean_process": args.deadline,
        "outer_pipeline_process_deadline_seconds": args.deadline+7.0,
        "phase9_observation_override": args.primary_native_process_observation,
        "compiled_executable_sha256": args.compiled_sha256,
        "instrumented_executable_sha256": args.profile_sha256,
        "environment": {"allowed_cpu_ids": sorted(os.sched_getaffinity(0)),
                        "cpu_slots": args.cpus, "system": platform.platform(), "python": sys.version},
        "cold_build_scope": "Object and compiled binary were produced by separate formal build; never compiled by a benchmark row.",
        "cases": rows,
    }
    report["record_sha256"] = sha(v2.canonical(report))
    with args.output.open("xb") as stream:
        stream.write(gzip.compress(v2.canonical(report)+b"\n", mtime=0, compresslevel=9))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lean", type=Path)
    p.add_argument("--objects", type=Path)
    p.add_argument("--compiled-executable", type=Path)
    p.add_argument("--compiled-sha256")
    p.add_argument("--profile-executable", type=Path)
    p.add_argument("--profile-sha256")
    p.add_argument("--primary-native-process-observation", action="store_true",
                   help="separate diagnostic replacing only launcher call with timed Popen/communicate")
    p.add_argument("--modes", nargs="+", choices=MODES)
    p.add_argument("--output", type=Path)
    p.add_argument("--deadline", type=float, default=18.0)
    p.add_argument("--trials", type=int, default=2)
    p.add_argument("--cpus", nargs="+", type=int, default=[0])
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--child", choices=MODES)
    p.add_argument("--case-index", type=int)
    p.add_argument("--cpu", type=int)
    args = p.parse_args()
    if args.child:
        print(json.dumps(child(args), allow_nan=False, sort_keys=True))
        return
    if (args.output is None or args.output.exists() or not 1 <= args.trials <= 4
            or not 3 <= args.deadline <= 120 or not 1 <= len(args.cpus) <= 5
            or len(args.cpus) != len(set(args.cpus)) or not set(args.cpus) <= os.sched_getaffinity(0)):
        p.error("choose a new output, 1–4 trials, 3–120 seconds, and 1–5 eligible CPU slots")
    for attr in ("lean", "objects", "compiled_executable", "profile_executable"):
        value = getattr(args, attr)
        if value is not None:
            setattr(args, attr, value.resolve(strict=True))
    if "lean-phase9-source" in (args.modes or MODES[:4]) and (not args.lean or not args.objects):
        p.error("source route requires a pinned Lean executable and existing trusted object directory")
    for path,pin in ((args.compiled_executable,args.compiled_sha256),
                     (args.profile_executable,args.profile_sha256)):
        if bool(path) != bool(pin) or (path is not None and sha(path.read_bytes()) != pin):
            p.error("compiled checker needs exact approved SHA-256")
    comparison(args)


if __name__ == "__main__":
    main()
