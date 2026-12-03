"""Measure bounded SharkByte Rust/Python phases with raw nanosecond samples.

Invoke with the Python interpreter from the same installation as --cli;
see evidence/rust-quantum/README.md for reproduction steps. Only pass trusted
locally built worker and timer executables; this tool is not a launcher for
untrusted executables.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import statistics
import struct
import subprocess
import sys
import tempfile
from time import get_clock_info, perf_counter_ns

import sharkbyte_alpha
import sharkbyte_guarded_entry
from sharkbyte_alpha import cli, quantum, rust_quantum, vm


SOURCE = Path(__file__).resolve().parents[1]
SOURCE_FILES = (
    "pyproject.toml",
    "setup.cfg",
    "sharkbyte_guarded_entry.py",
    "sharkbyte_alpha/__init__.py",
    "sharkbyte_alpha/cli.py",
    "sharkbyte_alpha/quantum.py",
    "sharkbyte_alpha/rust_quantum.py",
    "sharkbyte_alpha/vm.py",
    "native/sharkbyte-rust/Cargo.toml",
    "native/sharkbyte-rust/Cargo.lock",
    "native/sharkbyte-rust/src/lib.rs",
    "native/sharkbyte-rust/src/main.rs",
    "native/sharkbyte-rust/examples/benchmark.rs",
    "tools/benchmark_rust_quantum.py",
)
PHASES = {
    "python_execution": "In-process quantum.simulate on a parsed circuit; allocate state and apply gates.",
    "rust_execution": "In-process release crate simulate on pre-encoded SBQ1 bytes; includes bounded binary decoding, allocation and gates; no process or I/O.",
    "python_noop_startup": "Spawn the installed CLI interpreter with -S -c pass; wait and capture; cold process, warm cache.",
    "rust_noop_startup": "Spawn the release Rust timer example with --noop; wait and capture; a startup proxy, not the worker.",
    "rust_worker_roundtrip": "Spawn the release worker directly with pre-encoded bytes, wait and capture; includes startup, execution and IPC but not pinning.",
    "python_reference_verification": "In-process independent matrix reference, amplitude comparison, and normalization for a precomputed Python state.",
    "rust_reference_verification": "Same Python reference/checks as the Python path, against a precomputed Rust state.",
    "python_complete_cli": "Spawn installed SharkByte exactly once; default Python path from source through receipt to captured stdout.",
    "rust_complete_cli": "Spawn installed SharkByte exactly once; Rust path with file pinning, staging, worker IPC, reference, shots, and receipt.",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def hash_path(path):
    return sha(path.read_bytes())


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def checked_process(command, *, cwd, data=None, timeout=30):
    result = subprocess.run(command, cwd=cwd, input=data, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(
            f"{Path(command[0]).name} exit {result.returncode}: "
            f"{result.stderr[:512].decode('utf-8', 'replace')}"
        )
    return result.stdout


def measure(operation, repetitions=1):
    started = perf_counter_ns()
    result = None
    for _ in range(repetitions):
        result = operation()
    return perf_counter_ns() - started, result


def series(raw, repetitions=1):
    require(raw and all(type(value) is int and value > 0 for value in raw),
            "Timer returned an invalid or empty sample series")
    return {
        "repetitions_per_sample": repetitions,
        "raw_batch_elapsed_ns": raw,
        "median_ns_per_operation": round(statistics.median(raw) / repetitions, 1),
        "min_ns_per_operation": round(min(raw) / repetitions, 1),
        "max_ns_per_operation": round(max(raw) / repetitions, 1),
    }


def corpus(seed):
    yield "bell-2q-2g", 2, [("h", (0,)), ("cx", (0, 1))]
    rng = random.Random(seed)
    for n, count in ((4, 64), (6, 256)):
        gates = []
        for _ in range(count):
            name = rng.choice(("h", "x", "z", "cx"))
            gates.append((name, tuple(rng.sample(range(n), 2 if name == "cx" else 1))))
        yield f"mixed-{n}q-{count}g", n, gates


def request_bytes(n, gates):
    codes = {"h": b"h", "x": b"x", "z": b"z", "cx": b"c"}
    return b"SBQ1" + bytes((n,)) + b"".join(
        codes[name] + bytes((args[0], args[1] if len(args) == 2 else 0))
        for name, args in gates
    )


def reference_verify(circuit, candidate):
    # Use the production independent reference and mirror its default comparison
    # and norm thresholds. This phase deliberately excludes shot sampling.
    reference = quantum.independent_matrix_reference(circuit)
    require(len(candidate) == len(reference), "Unexpected state size")
    error = max(abs(a - b) for a, b in zip(candidate, reference))
    norm = sum(abs(z) ** 2 for z in candidate)
    require(error <= 1e-11 and abs(norm - 1.0) <= 1e-10, "Reference verification failed")
    return error


def validate_receipts(python_receipt, rust_receipt, source_hash, worker_hash):
    for receipt in (python_receipt, rust_receipt):
        require(cli.verify(receipt)["status"] == "INTEGRITY_VERIFIED", "CLI record hash mismatch")
        require(receipt["source_sha256"] == source_hash, "CLI used unexpected source")
    p = python_receipt["result"]
    r = rust_receipt["result"]
    require(p["backend"] == "classical_statevector_simulator", "Python default switched")
    require(r["backend"] == "rust_statevector_simulator", "Rust backend not used")
    pin_verdict = cli.verify(rust_receipt, expected_rust_worker_sha256=worker_hash)
    require(pin_verdict["recorded_rust_worker_sha256_matches_expected"],
            "CLI did not record the worker pin")
    require(p["counts"] == r["counts"], "Seeded CLI counts differ")
    require(p["probabilities"].keys() == r["probabilities"].keys()
            and max(abs(p["probabilities"][k] - v) for k, v in r["probabilities"].items()) <= 1e-12,
            "CLI probabilities differ")
    return {"python_record_sha256": python_receipt["record_sha256"],
            "rust_record_sha256": rust_receipt["record_sha256"]}


def benchmark_case(args, workspace, name, n, gates, worker_hash):
    shots = 256
    source = "\n".join([f"qubits {n};", f"shots {shots};", f"seed {args.seed};",
                       *(" ".join((gate, *map(str, operands))) + ";" for gate, operands in gates),
                       "measure_all;", ""])
    target = workspace / f"{name}.sb"
    target.write_bytes(source.encode())
    source_hash = hash_path(target)
    circuit = cli.parse_quantum(source)
    request = request_bytes(n, gates)
    worker = str(args.worker)
    timer = str(args.rust_timer)
    cli_start = [str(args.cli), "run", str(target), "--mode", "quantum"]
    cli_rust = [*cli_start, "--backend", "rust", "--rust-worker", worker,
                "--rust-worker-sha256", worker_hash]

    python_state = quantum.simulate(circuit)
    raw_state = checked_process([worker], cwd=workspace, data=request)
    require(len(raw_state) == 8 * 2**n, "Rust state response size mismatch")
    rust_state = [complex(v) for v in struct.unpack(f"<{2**n}d", raw_state)]
    require(max(abs(a - b) for a, b in zip(python_state, rust_state)) <= 1e-11,
            "Execution kernels disagree")

    # Use many quick iterations for tiny kernels; external process phases
    # always run once per sample and are interleaved, not subtracted.
    python_reps = 300 if n == 2 else 20 if n == 4 else 5
    rust_reps = 4000 if n == 2 else 1000 if n == 4 else 200
    raw = {phase: [] for phase in PHASES}
    reference_ops = {
        "python_execution": lambda: quantum.simulate(circuit),
        "python_reference_verification": lambda: reference_verify(circuit, python_state),
        "rust_reference_verification": lambda: reference_verify(circuit, rust_state),
    }
    external_ops = {
        "python_noop_startup": lambda: checked_process([sys.executable, "-S", "-c", "pass"], cwd=workspace),
        "rust_noop_startup": lambda: checked_process([timer, "--noop"], cwd=workspace),
        "rust_worker_roundtrip": lambda: checked_process([worker], cwd=workspace, data=request),
        "python_complete_cli": lambda: checked_process(cli_start, cwd=workspace),
        "rust_complete_cli": lambda: checked_process(cli_rust, cwd=workspace),
    }
    rust_timings = checked_process([timer, str(args.samples), str(rust_reps)],
                                   cwd=workspace, data=request, timeout=120)
    raw["rust_execution"] = [int(line) for line in rust_timings.splitlines()]
    require(len(raw["rust_execution"]) == args.samples, "Wrong Rust timing sample count")

    for operation in (*reference_ops.values(), *external_ops.values()):
        operation()
    receipts = None
    for idx in range(args.samples):
        ordered = [*reference_ops, *external_ops]
        if idx % 2:
            ordered.reverse()
        round_cli = {}
        for phase in ordered:
            if phase in reference_ops:
                elapsed, _ = measure(reference_ops[phase], python_reps)
            else:
                elapsed, output = measure(external_ops[phase])
                if phase.endswith("_complete_cli"):
                    round_cli[phase] = json.loads(output)
                elif phase == "rust_worker_roundtrip":
                    require(output == raw_state, "Rust worker output changed between samples")
            raw[phase].append(elapsed)
        this_pair = validate_receipts(round_cli["python_complete_cli"], round_cli["rust_complete_cli"],
                                     source_hash, worker_hash)
        require(receipts is None or receipts == this_pair, "CLI records changed between samples")
        receipts = this_pair

    return {
        "case_id": name, "qubits": n, "gate_count": len(gates), "shots": shots, "shot_seed": args.seed,
        "source": source, "source_sha256": source_hash, "sbq1_sha256": sha(request),
        "direct_worker_response_sha256": sha(raw_state),
        "max_python_rust_amplitude_delta": max(abs(a - b) for a, b in zip(python_state, rust_state)),
        "python_state_reference_error": reference_verify(circuit, python_state),
        "rust_state_reference_error": reference_verify(circuit, rust_state),
        "cli_receipt_hashes": receipts,
        "timings": {
            phase: series(values, rust_reps if phase == "rust_execution"
                          else python_reps if phase in reference_ops else 1)
            for phase, values in raw.items()
        },
    }


def cpu_model():
    path = Path("/proc/cpuinfo")
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    return platform.processor() or None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--rust-timer", type=Path, required=True)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--seed", type=int, default=7514)
    parser.add_argument("--samples", type=int, default=21)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not (1 <= args.samples <= 100 and 0 <= args.seed < 2**64):
        parser.error("samples must be 1–100 and seed an unsigned 64-bit integer")
    args.cli = args.cli.resolve(strict=True)
    args.worker = args.worker.resolve(strict=True)
    args.rust_timer = args.rust_timer.resolve(strict=True)

    source_hashes = {name: hash_path(SOURCE / name) for name in SOURCE_FILES}
    for name, module in {
        "sharkbyte_guarded_entry.py": sharkbyte_guarded_entry,
        "sharkbyte_alpha/__init__.py": sharkbyte_alpha,
        "sharkbyte_alpha/cli.py": cli,
        "sharkbyte_alpha/quantum.py": quantum,
        "sharkbyte_alpha/rust_quantum.py": rust_quantum,
        "sharkbyte_alpha/vm.py": vm,
    }.items():
        require(hash_path(Path(module.__file__)) == source_hashes[name],
                f"Benchmark module and checkout differ: {name}")

    expected_cli_dir = Path(os.path.abspath(sys.executable)).parent.resolve()
    require(args.cli.parent == expected_cli_dir, "--cli must use the benchmark Python environment")
    worker_hash = hash_path(args.worker)
    timer_hash = hash_path(args.rust_timer)
    load_before = os.getloadavg() if hasattr(os, "getloadavg") else None
    with tempfile.TemporaryDirectory(prefix="sharkbyte-rust-benchmark-") as path:
        workspace = Path(path)
        require(not Path(cli.__file__).resolve().is_relative_to(SOURCE),
                "Use an installed SharkByte wheel, not checkout or editable imports")
        cases = [benchmark_case(args, workspace, *case, worker_hash) for case in corpus(args.seed)]
        require(hash_path(args.worker) == worker_hash and hash_path(args.rust_timer) == timer_hash,
                "Benchmark executable changed during measurement")
        require(all(hash_path(SOURCE / name) == hexdigest for name, hexdigest in source_hashes.items()),
                "Benchmark sources changed during measurement")

    clock = get_clock_info("perf_counter")
    report = {
        "schema": "sharkbyte.rust-quantum-benchmark/v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "platform": {
            "system": platform.system(), "kernel_release": platform.release(),
            "architecture": platform.machine(), "cpu_model": cpu_model(),
            "reported_logical_cpus": os.cpu_count(),
            "eligible_cpus": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
            "reported_load_average_before": load_before,
            "reported_load_average_after": os.getloadavg() if hasattr(os, "getloadavg") else None,
            "python": platform.python_version(), "python_implementation": platform.python_implementation(),
            "python_optimization_level": sys.flags.optimize,
            "python_platform": sys.platform,
        },
        "toolchain": {
            "rustc_verbose_version": checked_process([args.rustc, "-vV"], cwd=SOURCE).decode().strip(),
            "cargo_profile": "release",
        },
        "source": {
            "checkout_head": checked_process(["git", "rev-parse", "HEAD"], cwd=SOURCE).decode().strip(),
            "checkout_head_note": "HEAD may precede these measured bytes; compare source_file_sha256 to the benchmark commit.",
            "source_file_sha256": source_hashes,
            "worker_sha256": worker_hash,
            "worker_bytes": args.worker.stat().st_size,
            "rust_timer_sha256": timer_hash,
            "installed_cli_entry_file_sha256": hash_path(args.cli),
        },
        "parameters": {
            "seed": args.seed, "samples_per_case_per_phase": args.samples,
            "gate_subset": ["x", "z", "cx", "h"], "max_qubits": 6, "max_gates": 256,
            "timer": clock.implementation, "python_clock_resolution_seconds": clock.resolution,
            "phase_definitions": PHASES,
        },
        "limitations": [
            "This is one hosted machine, with uncontrolled load and warm filesystem caches.",
            "Timed phase medians are not an additive decomposition; startup, IPC, verification and total are separate experiments.",
            "The Rust timer is an example binary, not an extra worker mode; its no-op is only a process-startup proxy.",
            "Raw Rust worker roundtrip deliberately omits admission pinning; complete CLI timings include it.",
            "Python uses complex amplitudes while this bounded Rust path stores real amplitudes only.",
            "No extrapolation to larger/sparser statevectors, unsupported gates, other platforms, or certification is supported.",
        ],
        "cases": cases,
    }
    report["record_sha256"] = sha(json.dumps(report, sort_keys=True, separators=(",", ":"),
                                            ensure_ascii=True, allow_nan=False).encode())
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(report, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")
    for case in cases:
        medians = {k: v["median_ns_per_operation"] for k, v in case["timings"].items()}
        print(case["case_id"], json.dumps(medians, sort_keys=True))


if __name__ == "__main__":
    main()
