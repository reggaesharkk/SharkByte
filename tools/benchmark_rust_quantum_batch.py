"""Benchmark the three installed SharkByte quantum-batch paths on Linux.

Pass only locally built, trusted executables. This benchmark is not a
sandbox. See evidence/rust-quantum-phase2/batch-benchmark.md for method.
"""
import argparse
from datetime import datetime, timezone
import hashlib
from itertools import permutations
import json
import math
import os
from pathlib import Path
import platform
import random
import signal
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter_ns

import sharkbyte_alpha
import sharkbyte_guarded_entry

ROOT = Path(__file__).resolve().parents[1]
BACKENDS = ("python", "python-real", "rust-batch")
DENSE_MAX_GATES = 256
QUBITS = 6
SHOTS = 128
STATE_KEYS = {f"{i:0{QUBITS}b}" for i in range(2**QUBITS)}
PROBABILITY_TOLERANCE = 1e-12
NORMALIZATION_TOLERANCE = 1e-10
REFERENCE_TOLERANCE = 1e-11


def require(test, message):
    if not test:
        raise RuntimeError(message)


def sha256(payload):
    return hashlib.sha256(payload).hexdigest()


def hash_path(path):
    return sha256(path.read_bytes())


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def manifest_sources(seed, maximum, gates):
    """A seed-stable stream; each prefix is identical for all three backends."""
    rng = random.Random(seed)
    corpus = []
    for _ in range(maximum):
        shot_seed = rng.getrandbits(64)
        gate_lines = [f"h {q};" for q in range(min(QUBITS, gates))]
        for _ in range(gates - len(gate_lines)):
            op = rng.choice(("h", "x", "z", "cx"))
            qs = rng.sample(range(QUBITS), 2 if op == "cx" else 1)
            gate_lines.append(f"{op} {' '.join(map(str, qs))};")
        corpus.append(("\n".join([f"qubits {QUBITS};", f"shots {SHOTS};",
                                  f"seed {shot_seed};", *gate_lines, "measure_all;", ""]),
                       shot_seed))
    require(len({source for source, _ in corpus}) == maximum, "Corpus contains duplicates")
    return corpus


def load_json(path):
    return json.loads(path.read_bytes())


def validate_receipt(receipt, backend, corpus, manifest_digest, worker_digest, gates):
    body = {k: v for k, v in receipt.items() if k != "record_sha256"}
    require(receipt.get("schema") == "sharkbyte-quantum-batch/v1",
            "Unexpected batch receipt schema")
    require(receipt.get("backend") == backend and receipt.get("count") == len(corpus),
            "Unexpected backend or batch size")
    require(receipt.get("manifest_sha256") == manifest_digest, "Unexpected manifest hash")
    require(sha256(canonical_json(body)) == receipt.get("record_sha256"),
            "Unexpected self-hash in receipt")
    if backend == "rust-batch":
        require(receipt.get("worker_sha256") == worker_digest, "Worker pin mismatch in receipt")
        require(receipt.get("worker_protocol") == "SBB2", "Unexpected worker protocol")
    else:
        require("worker_sha256" not in receipt, "Non-Rust receipt unexpectedly has a worker identity")
    rows = receipt["results"]
    require(len(rows) == len(corpus), "Receipt omitted or added rows")
    for i, ((source, seed), row) in enumerate(zip(corpus, rows)):
        require(row.get("index") == i and row.get("source_sha256") == sha256(source.encode()),
                f"Receipt row {i} source/index mismatch")
        digest = row.get("request_sha256")
        require(isinstance(digest, str) and len(digest) == 64
                and all(c in "0123456789abcdef" for c in digest), f"Invalid request SHA in row {i}")
        values = row["result"]
        require((values["qubits"], values["gates"], values["shots"], values["seed"])
                == (QUBITS, gates, SHOTS, seed), f"Circuit/shot metadata mismatch at row {i}")
        require(values["real_quantum_hardware_used"] is False, "Unexpected hardware receipt")
        require(abs(values["normalization"] - 1.0) <= NORMALIZATION_TOLERANCE,
                f"Unexpected state normalization at row {i}")
        require(0 <= values["reference_max_amplitude_error"] <= REFERENCE_TOLERANCE,
                f"Unexpected independent reference error at row {i}")
        probabilities, counts = values["probabilities"], values["counts"]
        require(probabilities.keys() == counts.keys() == STATE_KEYS
                and all(math.isfinite(p) and -PROBABILITY_TOLERANCE <= p <= 1 + PROBABILITY_TOLERANCE
                        for p in probabilities.values())
                and all(type(c) is int and 0 <= c <= SHOTS for c in counts.values())
                and sum(counts.values()) == SHOTS, f"Invalid probabilities/counts at row {i}")
    return rows


def compare_results(python_rows, candidate_rows):
    maximum = 0.0
    for i, (left, right) in enumerate(zip(python_rows, candidate_rows)):
        require(left["request_sha256"] == right["request_sha256"],
                f"Compared different canonical requests at row {i}")
        a, b = left["result"], right["result"]
        require(a["counts"] == b["counts"], f"Different seeded counts at row {i}")
        delta = max(abs(a["probabilities"][label] - p)
                    for label, p in b["probabilities"].items())
        require(delta <= PROBABILITY_TOLERANCE, f"Probability mismatch at row {i}")
        maximum = max(maximum, delta)
    return maximum


def wait4_command(command, cwd, timeout=120):
    """Measure monotonic wall time and Linux wait4 ru_maxrss for the CLI."""
    def alarm(*_):
        raise TimeoutError(f"Benchmark invocation exceeded {timeout}s")

    previous = signal.signal(signal.SIGALRM, alarm)
    try:
        with tempfile.TemporaryFile() as err:
            started = perf_counter_ns()
            proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=err)
            try:
                signal.setitimer(signal.ITIMER_REAL, timeout)
                _, status, usage = os.wait4(proc.pid, 0)
                ended = perf_counter_ns()
                proc.returncode = os.waitstatus_to_exitcode(status)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                if proc.returncode is None:
                    proc.kill()
                    proc.wait(timeout=5)
            if proc.returncode:
                err.seek(0)
                diagnostic = err.read(2048).decode("utf-8", "replace")
                raise RuntimeError(f"CLI failed with exit {proc.returncode}: {diagnostic}")
        return ended - started, usage.ru_maxrss
    finally:
        signal.signal(signal.SIGALRM, previous)


def profile_values(profile, backend, count, elapsed):
    """Require direct, attributable phase timings on every sampled invocation."""
    require(isinstance(profile, dict), "CLI did not write a JSON profile object")
    require(profile.get("schema") == "sharkbyte-quantum-batch-profile/v1"
            and profile.get("backend") == backend and profile.get("count") == count,
            "Unexpected CLI profile identity")
    timings = profile["stages_ns"]
    base = {"manifest_read_ns", "parse_prepare_ns", "reference_verification_ns",
            "sampling_result_ns", "receipt_seal_ns", "json_encode_ns", "output_ns"}
    required = base | ({"python_execution_ns"} if backend != "rust-batch" else {
        "pin_stage_ns", "process_launch_ns", "worker_header_wait_ns", "worker_frames_wait_ns",
        "worker_finish_ns", "rust_decode_ns",
    })
    require(isinstance(timings, dict) and required.issubset(timings),
            f"CLI profile omitted direct stage timings for {backend}")
    require(all(type(v) is int and v >= 0 for v in timings.values()) and any(timings.values()),
            "Unexpected profile stage format")
    require(type(profile["command_instrumented_ns"]) is int
            and 0 < profile["command_instrumented_ns"] <= elapsed,
            "In-process command clock exceeds outer CLI wall time")
    return timings

def invoke(args, workdir, backend, manifest_path, candidate_corpus, manifest_digest, worker_digest):
    output = workdir / "receipt.json"
    profile_path = workdir / "profile.json"
    cmd = [str(args.cli), "quantum-batch", str(manifest_path), "--backend", backend,
           "--profile", str(profile_path), "--output", str(output)]
    if backend == "rust-batch":
        cmd += ["--rust-worker", str(args.worker), "--rust-worker-sha256", worker_digest]
    elapsed, rss = wait4_command(cmd, workdir)
    receipt_bytes = output.read_bytes()
    receipt = json.loads(receipt_bytes)
    rows = validate_receipt(receipt, backend, candidate_corpus, manifest_digest,
                            worker_digest, args.gates)
    profile = load_json(profile_path)
    stages = profile_values(profile, backend, len(candidate_corpus), elapsed)
    result = {"wall_ns": elapsed, "wait4_maxrss_kib": rss,
              "profile": profile, "stages_ns": stages,
              "output_file_sha256": sha256(receipt_bytes),
              "output_bytes": len(receipt_bytes), "record_sha256": receipt["record_sha256"],
              "maximum_reference_error": max(row["result"]["reference_max_amplitude_error"]
                                             for row in rows)}
    output.unlink()
    profile_path.unlink()
    return result, rows


def summarize(raw_rows, count):
    walls = [row["wall_ns"] for row in raw_rows]
    rss = [row["wait4_maxrss_kib"] for row in raw_rows]
    stages = sorted(set().union(*(row["stages_ns"].keys() for row in raw_rows)))
    require(all(set(row["stages_ns"]) == set(stages) for row in raw_rows),
            "CLI profile stage names changed between repeated runs")
    median_wall = statistics.median(walls)
    return {
        "median_wall_ns": median_wall, "min_wall_ns": min(walls), "max_wall_ns": max(walls),
        "circuits_per_second_at_median": count * 1e9 / median_wall,
        "median_wait4_maxrss_kib": statistics.median(rss), "max_wait4_maxrss_kib": max(rss),
        "median_stages_ns": {stage: statistics.median(row["stages_ns"][stage]
                                                     for row in raw_rows) for stage in stages},
        "maximum_probability_delta_vs_python": max(row["max_probability_delta_vs_python"]
                                                    for row in raw_rows),
        "maximum_reference_error": max(row["maximum_reference_error"] for row in raw_rows),
    }


def run_group(args, directory, corpus, worker_digest):
    count = len(corpus)
    workdir = directory / str(count)
    workdir.mkdir()
    manifest = workdir / "batch.json"
    manifest_payload = canonical_json([source for source, _ in corpus])
    manifest.write_bytes(manifest_payload)
    digest = sha256(manifest_payload)
    raw = {backend: [] for backend in BACKENDS}
    warmups = {}
    python_rows = None
    for backend in BACKENDS:
        values, rows = invoke(args, workdir, backend, manifest, corpus, digest, worker_digest)
        if backend == "python":
            python_rows = rows
        values["max_probability_delta_vs_python"] = compare_results(python_rows, rows)
        warmups[backend] = values
    orders = list(permutations(BACKENDS))
    order_rng = random.Random(args.seed ^ count)
    order_rng.shuffle(orders)
    for round_no in range(args.trials):
        order = orders[round_no % len(orders)]
        for position, backend in enumerate(order):
            values, rows = invoke(args, workdir, backend, manifest, corpus, digest, worker_digest)
            require(warmups[backend]["record_sha256"] == values["record_sha256"],
                    f"Nondeterministic receipt for {backend} at {count} circuits")
            values.update({"round": round_no, "order_position": position,
                           "max_probability_delta_vs_python": compare_results(python_rows, rows)})
            raw[backend].append(values)
    return {
        "count": count, "manifest_bytes": len(manifest_payload), "manifest_sha256": digest,
        "request_sha256_ordered_digest": sha256(canonical_json(
            [row["request_sha256"] for row in python_rows])),
        "trial_orders": [orders[i % len(orders)] for i in range(args.trials)],
        "warmup_by_backend": warmups, "raw_trials_by_backend": raw,
        "summary_by_backend": {backend: summarize(rows, count) for backend, rows in raw.items()},
    }


def source_hashes():
    # Include the instrumented code, the shared worker kernel, and installed
    # Python runtime instead of relying on a Git SHA of a dirty checkout.
    paths = [ROOT / name for name in ("pyproject.toml", "setup.cfg", "sharkbyte_guarded_entry.py")]
    paths += sorted((ROOT / "sharkbyte_alpha").glob("*.py"))
    native = ROOT / "native" / "sharkbyte-rust"
    paths += [native / "Cargo.toml", native / "Cargo.lock"]
    paths += sorted((native / "src").rglob("*.rs"))
    paths += [Path(__file__).resolve()]
    return {path.relative_to(ROOT).as_posix(): hash_path(path) for path in paths}


def check_installed(args):
    installed = Path(sharkbyte_alpha.__file__).resolve().parent
    require(not installed.is_relative_to(ROOT), "Use a non-editable installation outside the checkout")
    require(args.cli.parent == Path(os.path.abspath(sys.executable)).parent.resolve(),
            "--cli and this Python interpreter must use the same environment")
    for source in (ROOT / "sharkbyte_alpha").glob("*.py"):
        require(hash_path(installed / source.name) == hash_path(source),
                f"Installed Python source differs from checkout: {source.name}")
    require(hash_path(Path(sharkbyte_guarded_entry.__file__))
            == hash_path(ROOT / "sharkbyte_guarded_entry.py"), "Installed entry module differs")


def get_platform():
    cpu_model = platform.processor() or None
    proc_cpu = Path("/proc/cpuinfo")
    if proc_cpu.is_file():
        for line in proc_cpu.read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                cpu_model = line.partition(":")[2].strip()
                break
    return {"system": platform.system(), "architecture": platform.machine(),
            "kernel_release": platform.release(), "cpu_model": cpu_model,
            "visible_logical_cpus": os.cpu_count(), "eligible_cpus": len(os.sched_getaffinity(0)),
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "python_optimization_level": sys.flags.optimize}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--worker", required=True, type=Path)
    parser.add_argument("--worker-sha256", required=True, help="independently obtained trusted pin")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 10, 100, 1000])
    parser.add_argument("--trials", type=int, default=6, help="positive multiple of six")
    parser.add_argument("--gates", type=int, default=DENSE_MAX_GATES)
    parser.add_argument("--seed", type=int, default=7514)
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    if sys.platform != "linux" or not hasattr(os, "wait4"):
        parser.error("this evidence harness requires Linux wait4 for RSS accounting")
    if not (6 <= args.trials <= 60 and args.trials % 6 == 0
            and len(set(args.sizes)) == len(args.sizes) and all(1 <= n <= 1000 for n in args.sizes)
            and 0 <= args.gates <= DENSE_MAX_GATES and 0 <= args.seed < 2**64):
        parser.error("sizes 1–1000, trials 6–60 (multiple of 6), gates 0–256, and uint64 seed required")
    if args.output.exists():
        parser.error("output file already exists")
    args.cli = args.cli.resolve(strict=True)
    args.worker = args.worker.resolve(strict=True)
    check_installed(args)
    hashes = source_hashes()
    binary_digest = hash_path(args.worker)
    require(binary_digest == args.worker_sha256.lower(), "Supplied worker pin does not match")
    corpus = manifest_sources(args.seed, max(args.sizes), args.gates)
    load_before = os.getloadavg()
    with tempfile.TemporaryDirectory(prefix="sharkbyte-quantum-batch-benchmark-") as directory:
        groups = [run_group(args, Path(directory), corpus[:count], binary_digest)
                  for count in args.sizes]
    require(binary_digest == hash_path(args.worker), "Worker changed during benchmark")
    require(hashes == source_hashes(), "Benchmark sources changed during benchmark")
    report = {
        "schema": "sharkbyte.quantum-batch-benchmark/v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {
            "checkout_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                     text=True).strip(),
            "checkout_head_note": "The source hashes identify measured bytes even if checkout HEAD predates them.",
            "source_file_sha256": hashes,
            "worker_sha256": binary_digest, "worker_bytes": args.worker.stat().st_size,
            "installed_cli_entry_sha256": hash_path(args.cli),
        },
        "platform": {**get_platform(), "load_average_before": load_before,
                      "load_average_after": os.getloadavg()},
        "toolchain": {"rustc_verbose_version": subprocess.check_output(
            [args.rustc, "-vV"], cwd=ROOT, text=True).strip(), "cargo_profile": "release"},
        "parameters": {
            "qubits": QUBITS, "gates_per_circuit": args.gates, "shots_per_circuit": SHOTS,
            "seed": args.seed, "sizes": args.sizes, "timed_trials_per_backend_and_size": args.trials,
            "gate_subset": ["h", "x", "z", "cx"],
            "warmup_trials_per_backend_and_size": 1,
            "probability_tolerance": PROBABILITY_TOLERANCE,
            "reference_tolerance": REFERENCE_TOLERANCE,
            "normalization_tolerance": NORMALIZATION_TOLERANCE,
        },
        "measurement_notes": [
            "Sequential installed commands outside the checkout; six launch order permutations per cycle.",
            "Complete wall time includes startup, I/O, independent reference, sampling, and output/profile files; no fsync claim.",
            "Stage values are actual CLI profile timers, not differences of independent medians.",
            "Linux wait4 ru_maxrss is kernel accounting for the waited CLI, not concurrent summed process-tree RSS.",
            "One host, warm filesystem caches and uncontrolled residual load; no platform or workload extrapolation.",
        ],
        "groups": groups,
    }
    report["record_sha256"] = sha256(canonical_json(report))
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(report, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")
    for group in groups:
        for backend, result in group["summary_by_backend"].items():
            print(group["count"], backend, json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
