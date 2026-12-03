"""End-to-end parity suite; pass an absolute installed SharkByte CLI and worker."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import tempfile


def verify(cli, worker):
    rng = random.Random(7514)
    with tempfile.TemporaryDirectory(prefix="sharkbyte-rust-") as root:
        root = Path(root)
        source = root / "circuit.sb"

        def run(*args, success=True):
            result = subprocess.run([str(cli), *map(str, args)], capture_output=True,
                                    text=True, timeout=20)
            if (result.returncode == 0) != success:
                raise AssertionError(f"unexpected status {result.returncode}: {result.stderr}")
            return result

        command = ("run", source, "--mode", "quantum")
        rust = ("--backend", "rust", "--rust-worker", worker)

        def compare():
            baseline = json.loads(run(*command).stdout)
            candidate = json.loads(run(*command, *rust).stdout)
            a, b = baseline["result"], candidate["result"]
            assert baseline["source_sha256"] == candidate["source_sha256"]
            assert a["backend"] == "classical_statevector_simulator"
            assert b["backend"] == "rust_statevector_simulator"
            assert a["counts"] == b["counts"]
            assert a["probabilities"].keys() == b["probabilities"].keys()
            assert max(abs(a["probabilities"][k] - v)
                       for k, v in b["probabilities"].items()) <= 1e-12
            assert b["reference_max_amplitude_error"] <= 1e-11
            return b

        source.write_text("quantum bell {qubits 2; seed 42; h 0; cx 0 1; measure_all;}",
                          encoding="utf-8")
        bell = compare()
        assert bell["probabilities"]["01"] == bell["probabilities"]["10"] == 0
        assert abs(bell["probabilities"]["11"] - 0.5) < 1e-12

        record = root / "rust.json"
        report = run(*command, *rust, "--summary", "--output", record)
        assert "Rust statevector simulator" in report.stdout
        assert json.loads(run("verify-run", record).stdout)["status"] == "INTEGRITY_VERIFIED"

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
                compare()

        source.write_text("qubits 1; rx 0.5 0; measure_all;", encoding="utf-8")
        run(*command)
        assert "does not support rx" in run(*command, *rust, success=False).stderr
        assert "requires --mode quantum and --rust-worker" in run(
            *command, "--backend", "rust", success=False).stderr
        assert "--rust-worker requires --backend rust" in run(
            *command, "--rust-worker", worker, success=False).stderr
        source.write_text("qubits 1; x 0; measure_all;", encoding="utf-8")
        assert "FileNotFoundError" in run(
            *command, "--backend", "rust", "--rust-worker", root / worker.name,
            success=False).stderr
    print("Rust/Python CLI parity: 49 circuits, receipt integrity, and CLI refusals passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--worker", type=Path, required=True)
    args = parser.parse_args()
    verify(args.cli.resolve(strict=True), args.worker.resolve(strict=True))
