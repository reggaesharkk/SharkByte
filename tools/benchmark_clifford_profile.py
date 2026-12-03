"""Fresh complete Clifford tests, native boundary timing, and separate hotspot diagnostics."""
import argparse
from contextlib import ExitStack, contextmanager
import cProfile
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import pstats
import statistics
import subprocess
import sys
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BASE = "df2ca4d5abe225d3beb10cb116105c1129e8d2cb"
PYTHON_MODES = ("v2-json", "witness-json", "witness-binary")
NATIVE = ("native-json", "native-SCW3")
PACKED = ("packed-json", "packed-SCW3")
DIAGNOSTIC_CASES = {
    ("cluster-chain", 6), ("cluster-chain", 256), ("dense-quadratic-phase", 32),
    ("seeded-mixed-clifford", 192), ("long-adjacent-cancellations", 128),
    ("seeded-inverse-roundtrip", 256),
}
OLD_ORIGINAL = "native/sharkbyte-rust/examples/clifford_witness_native.rs"
SOURCES = (
    "tools/benchmark_clifford_profile.py", "tools/benchmark_clifford_witness.py",
    "tools/benchmark_clifford_contract_v2.py", "tools/clifford_affine.py",
    "tools/clifford_certificate.py", "tools/clifford_research.py",
    "tools/clifford_contract_v2.py", "tools/clifford_witness_v3.py",
    "tools/clifford_witness_producer.py", "tools/clifford_witness_linear.py",
    "tools/clifford_witness_binary.py", "tools/clifford_native.py",
    "sharkbyte_alpha/rust_quantum.py", "sharkbyte_alpha/rust_batch_process.py",
    "native/sharkbyte-rust/Cargo.toml", "native/sharkbyte-rust/Cargo.lock", OLD_ORIGINAL,
)


def fail_unless(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    return sha(Path(path).read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def adapters(args, mode):
    from tools import benchmark_clifford_witness as prior
    if mode in PYTHON_MODES:
        return prior.load_adapter(mode), None
    from tools import clifford_native as native
    if mode in PACKED:
        executable, digest = args.candidate, args.candidate_sha256
    else:
        executable, digest = args.worker, args.worker_sha256
    _, encode, parse, verify = prior.load_adapter(
        "witness-binary" if mode.endswith("SCW3") else "witness-json")
    profile = {}

    def build(request):
        profile.clear()
        return native.make_certificate(request, executable, digest, profile=profile)

    return (build, encode, parse, verify), profile


def invoke(mode, adapter, profile, request, archived):
    from tools import benchmark_clifford_witness as prior
    answer = prior.benchmark_call(mode, adapter, request, archived)
    if profile:
        fail_unless(profile.get("request_sha256") == archived["request_sha256"],
                    "native profile is bound to another request")
        answer["direct_native_profile"] = dict(profile)
    return answer


class Boundaries:
    """Diagnostic instrumentation of original functions, never used in primary trials."""
    def __init__(self):
        self.anchor = perf_counter_ns()
        self.events = []
        self.labels = []

    def stamp(self, name, start, enclosing):
        duration = perf_counter_ns() - start
        self.events.append({"stage": name, "start_ns": start - self.anchor, "elapsed_ns": duration,
                            "enclosing": enclosing})

    def call(self, label, function):
        def wrapped(*args, **kwargs):
            enclosing = list(self.labels)
            start = perf_counter_ns()
            self.labels.append(label)
            try:
                return function(*args, **kwargs)
            finally:
                self.labels.pop()
                self.stamp(label, start, enclosing)
        return wrapped

    def context(self, label, function):
        @contextmanager
        def wrapped(*args, **kwargs):
            context = function(*args, **kwargs)
            started = perf_counter_ns()
            value = context.__enter__()
            self.stamp(label + "_enter", started, list(self.labels))
            try:
                yield value
            except BaseException:
                started = perf_counter_ns()
                try:
                    if not context.__exit__(*sys.exc_info()):
                        raise
                finally:
                    self.stamp(label + "_exit", started, list(self.labels))
            else:
                started = perf_counter_ns()
                try:
                    context.__exit__(None, None, None)
                finally:
                    self.stamp(label + "_exit", started, list(self.labels))
        return wrapped


def boundary_diagnostic(args, mode, request, archived, expected_digest):
    from tools import clifford_native as native
    from tools import clifford_witness_v3 as v3
    from tools import clifford_contract_v2 as v2

    adapter, profile = adapters(args, mode)
    meter = Boundaries()
    regular_queue = native.Queue

    class MeteredQueue(regular_queue):
        def get(self, *values, **kwargs):
            # Queue receive is on the parent side; child compute and pipe I/O
            # can overlap it. This timer is not Rust CPU time.
            return meter.call("stdout_queue_wait", super().get)(*values, **kwargs)

    def mark_process_provider(function):
        @contextmanager
        def managed(*a, **k):
            inner = {}
            k["profile"] = inner
            with function(*a, **k) as proc:
                out["observer_direct_process_launch_ns"] = inner["process_launch_ns"]
                yield proc
        return managed

    out = {}
    with ExitStack() as context:
        for name, label in (
            ("_admit", "request_admit_copy_hash"), ("_encode", "request_frame_encode"),
            ("_exchange", "process_exchange_with_file_and_thread"), ("_decode", "response_decode_seal_validate"),
            ("finish_worker", "observe_child_exit"),
        ):
            context.enter_context(patch.object(native, name, meter.call(label, getattr(native, name))))
        for name, label in (
            ("_pinned_worker", "pin_copy_hash_and_stage"),
            ("TemporaryFile", "temporary_request_file"),
        ):
            context.enter_context(patch.object(native, name, meter.context(label, getattr(native, name))))
        context.enter_context(patch.object(native, "managed_worker", meter.context(
            "managed_process", mark_process_provider(native.managed_worker))))
        context.enter_context(patch.object(native, "Queue", MeteredQueue))
        context.enter_context(patch.object(v3, "validate_certificate", meter.call(
            "v3_structure_and_digest_validation", v3.validate_certificate)))
        context.enter_context(patch.object(v2, "validate_request", meter.call(
            "v2_external_or_embedded_request_validation", v2.validate_request)))

        old_canonical = v3.canonical
        old_sha256 = native.hashlib.sha256

        def classify_seal(label, function):
            def marked(*a, **k):
                if ("response_decode_seal_validate" in meter.labels and
                        "v3_structure_and_digest_validation" not in meter.labels):
                    return meter.call(label, function)(*a, **k)
                return function(*a, **k)
            return marked

        context.enter_context(patch.object(v3, "canonical", classify_seal(
            "host_certificate_seal_serialize", old_canonical)))
        context.enter_context(patch.object(native.hashlib, "sha256", classify_seal(
            "host_certificate_seal_hash_construction", old_sha256)))
        result = invoke(mode, adapter, profile, request, archived)

    fail_unless(result["output_sha256"] == expected_digest, "diagnostics changed certificate bytes")
    events = sorted(meter.events, key=lambda entry: entry["start_ns"])
    bounds = {e["stage"]: e for e in events if e["stage"] in (
        "response_decode_seal_validate", "host_certificate_seal_serialize")}
    a = bounds["response_decode_seal_validate"]["start_ns"]
    b = bounds["host_certificate_seal_serialize"]["start_ns"]
    # Adjacent endpoints within one invocation, not differences of medians.
    out.update({"host_frame_decode_until_first_seal_ns": b - a, "events_ordered": events,
                "instrumented_pipeline_ns": result["parent_total_ns"],
                "coarse_native_profile": result["direct_native_profile"]})
    return out


def hotspot(operation):
    profile = cProfile.Profile()
    start = perf_counter_ns()
    answer = profile.runcall(operation)
    elapsed = perf_counter_ns() - start
    stats = pstats.Stats(profile)
    records = []
    for (file, line, fn), (primitive, calls, self_secs, cum_secs, _) in stats.stats.items():
        label = Path(file)
        short = label.relative_to(ROOT).as_posix() if label.is_relative_to(ROOT) else label.name
        records.append({"file": short, "line": line, "function": fn, "primitive_calls": primitive,
                        "calls": calls, "instrumented_self_seconds": self_secs,
                        "instrumented_cumulative_seconds": cum_secs})
    ranked = sorted(records, key=lambda r: (-r["instrumented_self_seconds"], r["function"]))
    cum = sorted(records, key=lambda r: (-r["instrumented_cumulative_seconds"], r["function"]))
    return answer, {"instrumented_wall_ns": elapsed, "total_profiled_calls": stats.total_calls,
                    "top_by_self": ranked[:16], "top_by_cumulative": cum[:16]}


def hotspot_diagnostic(adapter, request):
    build, encode, parse, verify = adapter
    cert, producer = hotspot(lambda: build(request))
    wire, serialize = hotspot(lambda: encode(cert))
    decoded, envelope = hotspot(lambda: parse(wire))
    result, checker = hotspot(lambda: verify(decoded, request))
    fail_unless(result.get("status") == "VERIFIED" and result.get("authenticated") is False,
                "diagnostic hotspot replay failed")
    return {"producer": producer, "output_encode": serialize, "output_parse": envelope,
            "independent_checker": checker, "output_sha256": sha(wire)}


def memory_child(args):
    import resource
    from tools import benchmark_clifford_witness as prior
    old = prior.helpers()
    archived = json.load(sys.stdin)
    request = old.make_case(*old.CORPUS[args.case_index])
    mode = args.memory_mode
    adapter, profile = adapters(args, mode)
    before = prior.vmhwm_kib()
    row = invoke(mode, adapter, profile, request, archived)
    return {"status": row["status"], "before_workload_vmhwm_kib": before,
            "parent_vmhwm_kib": prior.vmhwm_kib(), "direct_pipeline_ns": row["parent_total_ns"],
            "waited_child_rusage_maxrss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "output_sha256": row.get("output_sha256")}


def separate_memory(args, index, mode, archived):
    keys = ("status", "request_sha256", "json_v2", "selected_affine_signed_amplitudes",
            "exact_common_dyadic_marginal_by_outcome")
    small_archive = {k: archived[k] for k in keys if k in archived}
    command = [sys.executable, "-I", str(Path(__file__).resolve()), "--worker", str(args.worker),
               "--worker-sha256", args.worker_sha256, "--memory-mode", mode, "--case-index", str(index)]
    if args.candidate is not None:
        command += ["--candidate", str(args.candidate), "--candidate-sha256", args.candidate_sha256]
    start = perf_counter_ns()
    stdout = subprocess.check_output(command, cwd=ROOT, input=canonical(small_archive), timeout=90)
    return {**json.loads(stdout), "outer_python_process_ns": perf_counter_ns() - start}


def summary(samples):
    def describe(values):
        return {"min": min(values), "median": statistics.median(values), "max": max(values)}
    answer = {"parent_total_ns": describe([row["parent_total_ns"] for row in samples])}
    answer["stages_ns"] = {
        name: describe([row["stages_ns"][name] for row in samples])
        for name in samples[0]["stages_ns"]}
    if "direct_native_profile" in samples[0]:
        answer["direct_native_profile"] = {
            name: describe([row["direct_native_profile"][name] for row in samples])
            for name in ("encode_ns", "pin_stage_ns", "worker_process_ns", "decode_seal_ns",
                         "request_bytes", "response_bytes")
        }
    if "output_bytes" in samples[0]:
        answer["output_bytes"] = samples[0]["output_bytes"]
    return answer


def benchmark(args):
    from tools import benchmark_clifford_witness as prior
    modes = PYTHON_MODES + NATIVE + (PACKED if args.candidate else ())
    files = SOURCES + tuple(args.candidate_source or ())
    identity = {file: file_sha(ROOT / file) for file in files}
    archive, archive_sha = prior.read_archive(prior.helpers())
    cases = []
    for i, (fixture, request, archived) in enumerate(archive):
        if args.smoke and i not in {0, 6, 20}:
            continue
        active = {mode: adapters(args, mode) for mode in modes}
        warm = {mode: invoke(mode, *active[mode], request, archived) for mode in modes}
        good = archived["status"] == "PASS"
        trials = {mode: [] for mode in modes}
        orders = []
        for trial in range(len(modes)):
            phase = (trial + i) % len(modes)
            order = modes[phase:] + modes[:phase]
            orders.append(order)
            for mode in order:
                row = invoke(mode, *active[mode], request, archived)
                fail_unless(row["status"] == archived["status"]
                            and row.get("output_sha256") == warm[mode].get("output_sha256"),
                            f"output or status changed across repeated {mode} trials")
                trials[mode].append(row)
        if good:
            fail_unless(len({row["compact_state_sha256"] for row in warm.values()}) == 1,
                        "v2/Python/native compact states differ")
            for mode in NATIVE + (PACKED if args.candidate else ()):
                counterpart = "witness-binary" if mode.endswith("SCW3") else "witness-json"
                fail_unless(warm[mode]["output_sha256"] == warm[counterpart]["output_sha256"],
                            f"{mode} differs from the exact Python witness bytes")
        summaries = {}
        for mode in modes:
            memory = separate_memory(args, i, mode, archived)
            fail_unless(memory["status"] == archived["status"]
                        and memory["output_sha256"] == warm[mode].get("output_sha256"),
                        "isolated memory observation diverged")
            summaries[mode] = {"warmup": warm[mode], "trials": trials[mode],
                               "summary": summary(trials[mode]), "isolated_memory": memory}
        diagnostics = None
        if good and fixture[:2] in DIAGNOSTIC_CASES:
            native_modes = NATIVE + (PACKED if args.candidate else ())
            diagnostics = {
                "direct_boundaries": {mode: boundary_diagnostic(
                    args, mode, request, archived, warm[mode]["output_sha256"]) for mode in native_modes},
                "instrumented_hotspots": {mode: hotspot_diagnostic(active[mode][0], request)
                                          for mode in modes}
            }
        cases.append({"fixture": fixture, "request_sha256": archived["request_sha256"],
                      "status": archived["status"], "order": orders, "modes": summaries,
                      "diagnostics": diagnostics})
        print(f"{archived['status']} {fixture[0]} {fixture[1]}q", flush=True)
    fail_unless(identity == {file: file_sha(ROOT / file) for file in files},
                "profiling source drifted during this run")
    fail_unless(file_sha(args.worker) == args.worker_sha256, "reference worker bytes changed")
    if args.candidate:
        fail_unless(file_sha(args.candidate) == args.candidate_sha256, "candidate worker bytes changed")
    report = {
        "schema": "sharkbyte-clifford-paired-pipeline-profiling/v1",
        "public_base": BASE, "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "source_sha256": identity, "phase5_archive_sha256": archive_sha,
        "original_worker_sha256": args.worker_sha256, "packed_worker_sha256": args.candidate_sha256,
        "compiler_actual": subprocess.check_output([args.rustc, "-vV"], cwd=ROOT, text=True).strip(),
        "host": {"machine": platform.machine(), "kernel": platform.release(), "python": sys.version,
                 "allowed_affinity_cpu_ids": sorted(os.sched_getaffinity(0))},
        "methods": [
            "One warm-up and one balanced order rotation per mode. Primary pipeline timings use original callables.",
            "Diagnostic wrappers and cProfile are separate runs, with timing overhead; never subtracted from primary medians.",
            "Native process wait includes worker execution and IPC; it is not separate Rust CPU timing.",
            "Host parent total directly brackets producer, wire encode, wire parse and independently bound replay.",
            "All output bytes match Python v3 within wire format; legacy v2 bytes match the Phase 5 archive.",
            "In-process and child RSS observations are not a simultaneous tree sum or a worker hard cap.",
        ],
        "modes": modes, "trials_per_mode": len(modes), "cases": cases,
    }
    report["record_sha256"] = sha(canonical(report))
    return report


def main():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", required=True, type=Path)
    parser.add_argument("--worker-sha256", required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--candidate-sha256")
    parser.add_argument("--candidate-source", action="append")
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--memory-mode", choices=PYTHON_MODES + NATIVE + PACKED)
    parser.add_argument("--case-index", type=int)
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("this archived profiling harness measures Linux RSS")
    args.worker = args.worker.resolve(strict=True)
    if args.candidate:
        args.candidate = args.candidate.resolve(strict=True)
    if args.memory_mode:
        if args.case_index not in range(21):
            parser.error("memory mode needs a valid case index")
        print(json.dumps(memory_child(args), sort_keys=True))
        return
    if (not args.output or args.output.exists() or file_sha(args.worker) != args.worker_sha256
            or bool(args.candidate) != bool(args.candidate_sha256)
            or (args.candidate and file_sha(args.candidate) != args.candidate_sha256)):
        parser.error("need new output path and exact worker identity pins")
    payload = canonical(benchmark(args)) + b"\n"
    with args.output.open("xb") as stream:
        stream.write(gzip.compress(payload, compresslevel=9, mtime=0)
                     if args.output.suffix == ".gz" else payload)


if __name__ == "__main__":
    main()
