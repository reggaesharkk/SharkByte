"""Run installed-CLI parity and worker refusals, including under -O/-OO."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify_worker_protocol(worker):
    cases = {
        "empty request": b"",
        "wrong version": b"SBQ0\x02",
        "too few qubits": b"SBQ1\x00",
        "too many qubits": b"SBQ1\x07",
        "trailing partial gate": b"SBQ1\x02h\x00",
        "unknown opcode": b"SBQ1\x02r\x00\x00",
        "out-of-range qubit": b"SBQ1\x02x\x02\x00",
        "nonzero reserved operand": b"SBQ1\x02x\x00\x01",
        "CX aliases control": b"SBQ1\x02c\x00\x00",
        "CX target out of range": b"SBQ1\x02c\x00\x02",
        "257 gates": b"SBQ1\x06" + b"x\x05\x00" * 257,
        "excess request bytes": b"SBQ1\x06" + b"a" * 4096,
    }
    for name, payload in cases.items():
        tested = subprocess.run([str(worker)], input=payload, capture_output=True, timeout=10)
        require(tested.returncode != 0 and not tested.stdout, f"worker accepted {name}")
    valid = subprocess.run([str(worker)], input=b"SBQ1\x06" + b"x\x05\x00" * 256,
                           capture_output=True, timeout=10)
    require(valid.returncode == 0 and len(valid.stdout) == 64 * 8,
            "worker refused valid 256-gate request")
    require(struct.unpack("<64d", valid.stdout) == (1.0,) + (0.0,) * 63,
            "256-gate identity replay returned incorrect amplitudes")
    return len(cases)


def verify(cli, worker):
    rng = random.Random(7514)
    pin = hashlib.sha256(worker.read_bytes()).hexdigest()
    other_pin = ("0" if pin[0] != "0" else "1") + pin[1:]
    malformed_count = verify_worker_protocol(worker)
    # The installed console script is another interpreter. Give it the same
    # optimization setting as this verification process, including level 0.
    environment = dict(os.environ)
    environment["PYTHONOPTIMIZE"] = str(sys.flags.optimize)
    with tempfile.TemporaryDirectory(prefix="sharkbyte-rust-") as root:
        root = Path(root)
        source = root / "circuit.sb"

        def run(*args, success=True, diagnostic=None):
            result = subprocess.run([str(cli), *map(str, args)], capture_output=True,
                                    text=True, timeout=20, env=environment)
            require((result.returncode == 0) == success,
                    f"unexpected status {result.returncode}: {result.stderr}")
            if not success:
                require(not result.stdout, f"refusal leaked a result: {result.stdout!r}")
            if diagnostic is not None:
                require(diagnostic.casefold() in result.stderr.casefold(),
                        f"expected diagnostic {diagnostic!r}; got {result.stderr!r}")
            return result

        command = ("run", source, "--mode", "quantum")
        rust = ("--backend", "rust", "--rust-worker", worker,
                "--rust-worker-sha256", pin)

        def compare(label):
            baseline = json.loads(run(*command).stdout)
            candidate = json.loads(run(*command, *rust).stdout)
            a, b = baseline["result"], candidate["result"]
            require(baseline["source_sha256"] == candidate["source_sha256"],
                    f"{label}: source digest drifted")
            require(a["backend"] == "classical_statevector_simulator",
                    f"{label}: default is not Python")
            require("worker_sha256" not in a and "worker_protocol" not in a,
                    f"{label}: default evidence changed")
            require(b["backend"] == "rust_statevector_simulator", f"{label}: no Rust result")
            require(b["worker_sha256"] == pin and b["worker_protocol"] == "SBQ1",
                    f"{label}: missing or wrong worker identity evidence")
            require(a["counts"] == b["counts"], f"{label}: seeded counts disagree")
            require(a["probabilities"].keys() == b["probabilities"].keys(),
                    f"{label}: basis labels disagree")
            require(all(math.isfinite(v) and abs(a["probabilities"][k] - v) <= 1e-12
                        for k, v in b["probabilities"].items()),
                    f"{label}: probabilities disagree")
            require(0 <= b["reference_max_amplitude_error"] <= 1e-11,
                    f"{label}: amplitude reference check failed")
            return b

        source.write_text("quantum bell {qubits 2; seed 42; h 0; cx 0 1; measure_all;}",
                          encoding="utf-8")
        bell = compare("Bell")
        require(bell["probabilities"]["01"] == bell["probabilities"]["10"] == 0,
                "Bell support is incorrect")
        require(abs(bell["probabilities"]["11"] - 0.5) < 1e-12,
                "Bell probability is incorrect")

        record = root / "rust.json"
        report = run(*command, *rust, "--summary", "--output", record)
        require("Rust statevector simulator" in report.stdout, "summary omitted Rust")
        require(json.loads(run("verify-run", record).stdout)["status"] == "INTEGRITY_VERIFIED",
                "receipt integrity check failed")
        check_pin = "--expected-rust-worker-sha256"
        pinned = json.loads(run("verify-run", record, check_pin, pin).stdout)
        require(pinned.get("recorded_rust_worker_sha256_matches_expected") is True,
                "verify-run did not acknowledge the external digest match")
        run("verify-run", record, check_pin, other_pin, success=False, diagnostic="pin")

        modified = json.loads(record.read_text(encoding="utf-8"))
        modified["result"]["worker_sha256"] = other_pin
        record.write_text(json.dumps(modified), encoding="utf-8")
        run("verify-run", record, success=False, diagnostic="hash")
        modified["result"]["worker_sha256"] = pin
        modified["result"]["worker_protocol"] = "SBQ0"
        del modified["record_sha256"]
        canonical = json.dumps(modified, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=True, allow_nan=False).encode("utf-8")
        modified["record_sha256"] = hashlib.sha256(canonical).hexdigest()
        record.write_text(json.dumps(modified), encoding="utf-8")
        run("verify-run", record, check_pin, pin, success=False, diagnostic="pin")
        # Compatibility: integrity-only mode still checks digests, not claims.
        run("verify-run", record)
        python_record = root / "python.json"
        run(*command, "--output", python_record)
        run("verify-run", python_record)
        run("verify-run", python_record, check_pin, pin, success=False, diagnostic="pin")

        for n in range(1, 7):
            ops = ("h", "x", "z", "cx") if n > 1 else ("h", "x", "z")
            for count in (0, 1, 7, 15, 32, 64, 100, 256):
                lines = [f"qubits {n}", "shots 128", f"seed {rng.randrange(2**64)}"]
                for _ in range(count):
                    op = rng.choice(ops)
                    operands = rng.sample(range(n), 2 if op == "cx" else 1)
                    lines.append(" ".join([op, *map(str, operands)]))
                lines.append("measure_all")
                source.write_text("; ".join(lines), encoding="utf-8")
                compare(f"{n} qubits/{count} gates")

        for op, operands in (("rx", "0.5 0"), ("ry", "0.5 0"),
                             ("rz", "0.5 0"), ("cp", "0.5 0 1")):
            source.write_text(f"qubits 2; {op} {operands}; measure_all;", encoding="utf-8")
            run(*command)
            run(*command, *rust, success=False, diagnostic=f"does not support {op}")
        source.write_text("qubits 1; x 0; measure_all;", encoding="utf-8")
        run(*command, *rust[:-2], success=False, diagnostic="--rust-worker-sha256")
        run(*command, "--rust-worker", worker, success=False, diagnostic="--backend rust")
        run(*command, "--rust-worker-sha256", pin, success=False, diagnostic="--backend rust")
        run(*command, *rust[:-1], "g" * 64, success=False, diagnostic="SHA-256")
        run(*command, *rust[:-1], other_pin, success=False, diagnostic="mismatch")
        run(*command, "--backend", "rust", "--rust-worker", root / worker.name,
            "--rust-worker-sha256", pin, success=False)
        changed_worker = root / worker.name
        changed_worker.write_bytes(worker.read_bytes() + b"modified")
        run(*command, "--backend", "rust", "--rust-worker", changed_worker,
            "--rust-worker-sha256", pin, success=False, diagnostic="mismatch")
    print(f"Rust/Python CLI parity: 49 circuits, {malformed_count} malformed protocol requests,"
          f" receipt integrity and CLI refusals passed (optimization {sys.flags.optimize})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--worker", type=Path, required=True)
    args = parser.parse_args()
    verify(args.cli.resolve(strict=True), args.worker.resolve(strict=True))
