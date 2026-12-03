#!/usr/bin/env python3
"""Replay the opt-in SBC1 complex research probe with public H4 rational replay.

Only run trusted build products. This tool is not an installed backend, sandbox,
or certificate translator. The archived JSON records observations, not attestation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import random
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.high_support.h4_ledger import generate, verify

BASELINE = "02d2cab55eb7022455811c3924233ce7102e33d3"
OPCODES = {"x": b"x", "z": b"z", "cx": b"c", "h": b"h"}
POS_ZERO, NEG_ZERO = 0, 1 << 63
ONE = 0x3FF0000000000000
SOURCES = (
    "native/sharkbyte-rust/examples/complex_prefix.rs",
    "native/sharkbyte-rust/Cargo.toml",
    "native/sharkbyte-rust/Cargo.lock",
    "tools/verify_rust_complex_prefix.py",
    "tools/high_support/h4_ledger.py",
    "tools/high_support/h4_replay.py",
    "tools/high_support/h4_bits.py",
    "tools/high_support/h4_run.py",
    "tools/high_support/h3_format.py",
    "tools/high_support/h3_generate.py",
    "tools/high_support/h3_verify.py",
)


def require(condition, explanation):
    if not condition:
        raise RuntimeError(explanation)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hash_file(path):
    with path.open("rb") as stream:
        return digest(stream.read())


def encode(n, initial, gates):
    dense = [(0, 0)] * (1 << n)
    for index, real, imag in initial:
        dense[index] = real, imag
    payload = bytearray(b"SBC1" + bytes((n, len(gates))))
    for pair in dense:
        payload.extend(struct.pack("<QQ", *pair))
    for op, wires in gates:
        payload.extend(OPCODES[op])
        payload.extend(bytes((wires[0], wires[1] if op == "cx" else 0)))
    return bytes(payload), dense


def fixtures():
    yield "zero_gates_signed_zero", 1, [(1, NEG_ZERO, NEG_ZERO)], []
    yield "imaginary_negative_zero_after_z", 1, [(0, ONE, POS_ZERO)], [("z", [0])]
    yield "complex_bell_phase", 2, [(0, 0x3FE0000000000000, 0xBFE0000000000000)], [
        ("h", [0]), ("cx", [0, 1]), ("z", [1]), ("h", [0]), ("x", [1]),
    ]
    yield "subnormal_and_cancellation", 2, [
        (0, 1, NEG_ZERO | 1), (1, 1, 1), (2, NEG_ZERO | 1, NEG_ZERO), (3, 0, NEG_ZERO),
    ], [("h", [0]), ("z", [1]), ("h", [1]), ("cx", [0, 1]), ("h", [0])]
    yield "large_finite", 1, [
        (0, 0x7FD0000000000000, 0xFFD0000000000000),
        (1, 0x7FD0000000000000, 0x7FD0000000000000),
    ], [("h", [0]), ("z", [0])]
    yield "six_qubits_sixty_four_gates", 6, [(0, ONE, 0)], [
        ("h", [0]), ("cx", [0, 5]),
    ] + [("x", [1]), ("z", [5])] * 30 + [("h", [0]), ("cx", [0, 5])]

    rng = random.Random(8021)
    values = [POS_ZERO, NEG_ZERO, 1, NEG_ZERO | 1, 0x3FE0000000000000, 0xBFD0000000000000]
    for sample in range(12):
        n = 1 + sample % 4
        nodes = sorted(rng.sample(range(1 << n), rng.randrange(1, (1 << n) + 1)))
        initial = [(i, rng.choice(values), rng.choice(values)) for i in nodes]
        gates = []
        for _ in range(2 + sample):
            op = rng.choice(tuple(OPCODES) if n > 1 else ("x", "z", "h"))
            gates.append((op, rng.sample(range(n), 2 if op == "cx" else 1)))
        yield f"seeded_{sample:02}", n, initial, gates


def invoke(worker, payload):
    return subprocess.run([str(worker)], input=payload, capture_output=True,
                          timeout=10, check=False)


def check_fixture(worker, fixture):
    name, n, initial, gates = fixture
    request, dense = encode(n, initial, gates)
    source = json.dumps({
        "qubits": n, "initial": [[i, f"{r:016x}", f"{j:016x}"] for i, r, j in initial],
        "gates": [[op, wires, []] for op, wires in gates],
        "budget": str(10**308),
    }, sort_keys=True, separators=(",", ":"))
    ledger = generate(source)
    require(verify(source, ledger) == "PASS", f"{name}: H4 rational replay did not pass")
    expected_frames = [dense] + [
        [(int(r, 16), int(i, 16)) for r, i in event["post_bits"]] for event in ledger["steps"]
    ]
    expected = b"SBT1" + bytes((n, len(gates))) + b"".join(
        struct.pack("<QQ", *pair) for frame in expected_frames for pair in frame)
    actual = invoke(worker, request)
    require(actual.returncode == 0 and not actual.stderr,
            f"{name}: Rust worker failed: {actual.stderr!r}")
    require(len(actual.stdout) == len(expected), f"{name}: unexpected trace size")
    if actual.stdout != expected:
        first = next(i for i, (a, b) in enumerate(zip(actual.stdout, expected)) if a != b)
        raise RuntimeError(f"{name}: byte mismatch with independent H4 replay at offset {first}")
    observation = {
        "fixture": name, "qubits": n, "gates": len(gates),
        "coordinate_words_compared": 2 * (1 << n) * (1 + len(gates)),
        "request_sha256": digest(request), "h4_source_sha256": digest(source.encode()),
        "expected_trace_sha256": digest(expected), "observed_trace_sha256": digest(actual.stdout),
        "h4_independent_replay": "PASS",
    }
    if name == "imaginary_negative_zero_after_z":
        actual_word = struct.unpack_from("<Q", actual.stdout, 6 + 3 * 16 + 8)[0]
        require(actual_word == NEG_ZERO, "Rust did not preserve imaginary negative zero")
        observation["imaginary_at_basis_1_after_z"] = f"{actual_word:016x}"
    return observation


def negative_checks(worker):
    clean, _ = encode(1, [(0, ONE, 0)], [("x", [0])])
    nan_request, _ = encode(1, [(0, 0x7FF8000000000000, 0)], [])
    inf_request, _ = encode(1, [(1, 0, 0xFFF0000000000000)], [])
    max_finite = 0x7FEFFFFFFFFFFFFF
    overflow, _ = encode(1, [(0, max_finite, 0), (1, max_finite, 0)], [
        ("x", [0]), ("h", [0]),
    ])
    cases = {
        "empty": (b"", b"invalid SBC1 header"),
        "wrong_magic": (b"SBQ1" + clean[4:], b"invalid SBC1 header"),
        "zero_qubits": (b"SBC1\0" + clean[5:], b"SBC1 limit exceeded"),
        "too_many_qubits": (b"SBC1\x07" + clean[5:], b"SBC1 limit exceeded"),
        "too_many_gates": (clean[:5] + bytes((65,)) + clean[6:], b"SBC1 limit exceeded"),
        "truncated": (clean[:-1], b"noncanonical SBC1 length"),
        "trailing": (clean + b"\0", b"noncanonical SBC1 length"),
        "oversized": (clean + b"\0" * 1300, b"noncanonical SBC1 length"),
        "unsupported_gate": (clean[:-3] + b"r\0\0", b"unsupported SBC1 operation"),
        "noncanonical_padding": (clean[:-3] + b"x\0\x01", b"invalid SBC1 gate operands"),
        "invalid_target": (clean[:-3] + b"x\x01\0", b"invalid SBC1 gate operands"),
        "cx_same_wire": (clean[:-3] + b"c\0\0", b"invalid SBC1 gate operands"),
        "initial_real_nan": (nan_request, b"nonfinite SBC1 initial word"),
        "initial_imag_infinity": (inf_request, b"nonfinite SBC1 initial word"),
        "late_h_overflow": (overflow, b"nonfinite H intermediate"),
    }
    rows = []
    for name, (payload, diagnostic) in cases.items():
        result = invoke(worker, payload)
        require(result.returncode != 0 and not result.stdout and diagnostic in result.stderr,
                f"{name}: canonical refusal failed: {result.returncode}, {result.stderr!r}")
        rows.append({"fixture": name, "request_sha256": digest(payload), "refused": True})
    return rows


def compare_legacy(worker):
    if worker is None:
        return {"status": "NOT_RUN", "reason": "no --legacy-worker supplied"}
    request = b"SBQ1\x01z\0\0"
    result = invoke(worker, request)
    require(result.returncode == 0 and len(result.stdout) == 16, "legacy Z control failed")
    word = struct.unpack("<2d", result.stdout)[1]
    converted_imag = struct.unpack("<Q", struct.pack("<d", complex(word).imag))[0]
    require(converted_imag == POS_ZERO, "legacy bridge no longer restores imaginary +0")
    return {
        "status": "PASS",
        "executable_sha256": hash_file(worker), "request_sha256": digest(request),
        "trace_sha256": digest(result.stdout), "legacy_trace_bytes": len(result.stdout),
        "legacy_bridge_imaginary_word": f"{converted_imag:016x}",
        "complex_probe_and_h4_imaginary_word": f"{NEG_ZERO:016x}",
    }


def toolchain_metadata(command):
    exe = shutil.which(command)
    require(exe is not None, f"rustc unavailable: {command}")
    version = subprocess.check_output([exe, "-vV"], text=True, timeout=10)
    root = subprocess.check_output([exe, "--print", "sysroot"], text=True, timeout=10).strip()
    real = Path(root) / "bin" / ("rustc.exe" if sys.platform == "win32" else "rustc")
    return {"rustc_verbose_version": version.strip(), "rustc_sha256": hash_file(real)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--legacy-worker", type=Path)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--output", type=Path, help="write observed JSON to a new file")
    args = parser.parse_args()
    worker = args.worker.resolve(strict=True)
    before = hash_file(worker)
    positives = [check_fixture(worker, fixture) for fixture in fixtures()]
    negatives = negative_checks(worker)
    legacy = compare_legacy(args.legacy_worker.resolve(strict=True) if args.legacy_worker else None)
    require(hash_file(worker) == before, "probe bytes changed during this run")
    record = {
        "schema": "sharkbyte-rust-complex-prefix-observation-v1",
        "public_comparison_baseline": BASELINE,
        "status": "PASS", "host": {"os": platform.system(), "machine": platform.machine(),
                                    "python": platform.python_version(), "optimization": sys.flags.optimize},
        "toolchain": toolchain_metadata(args.rustc),
        "probe_executable_sha256": before,
        "source_sha256": {name: hash_file(ROOT / name) for name in SOURCES},
        "positive_fixtures": positives, "negative_fixtures": negatives,
        "legacy_signed_zero_control": legacy,
        "scope": "Observed exact prefix word agreement only on these fixtures; not certificate compatibility, formal equivalence, universal floating environment attestation, or sandboxing.",
        "decision": {
            "PASS": "all selected prefix words and malformed-refusal checks on this execution",
            "FAIL": "legacy SBQ1/complex(value) cannot carry the counterexample imaginary word",
            "OPEN": "universal native/software correspondence, other compiler and hardware configurations, receipt/certificate compatibility",
            "UNSUPPORTED": "other gates, deletion, normalization, arbitrary request services and installed CLI activation",
        },
    }
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(record, sort_keys=True, indent=2) + "\n")
    print(f"SBC1 complex/H4 replay PASS: {len(positives)} positive, {len(negatives)} refusal fixtures, "
          f"{sum(row['coordinate_words_compared'] for row in positives)} binary64 words; "
          f"legacy control {legacy['status']}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"SBC1 complex/H4 replay FAIL: {error}", file=sys.stderr)
        raise SystemExit(1) from error
