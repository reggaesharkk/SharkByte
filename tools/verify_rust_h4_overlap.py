"""Compare sampled SBQ1 real-word prefixes to independently replayed H4 ledgers."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import struct
import sys

from sharkbyte_alpha.rust_quantum import _encode_request, _pinned_worker, _run_worker
from tools.high_support import h4_ledger

_CASES = {
    "z_signed_zero": (1, [("z", [0])]),
    "bell_phase_uncompute": (2, [("h", [0]), ("cx", [0, 1]), ("z", [1]),
                                 ("cx", [0, 1]), ("h", [0])]),
    "hadamard_cancellation": (1, [("h", [0]), ("h", [0]), ("z", [0]), ("h", [0])]),
    "six_qubit_mixed": (6, [("x", [5]), ("h", [0]), ("cx", [0, 4]), ("z", [4]),
                           ("h", [4]), ("cx", [5, 2]), ("h", [2]), ("z", [5])]),
}


def compare(worker, expected_sha256):
    cases = {}
    with _pinned_worker(worker, expected_sha256) as (staged, actual):
        for name, (qubits, gates) in _CASES.items():
            source = json.dumps({
                "qubits": qubits, "initial": [[0, "3ff0000000000000", "0000000000000000"]],
                "budget": "1", "gates": [[op, wires, []] for op, wires in gates],
            }, sort_keys=True, separators=(",", ":"))
            ledger = h4_ledger.generate(source)
            if h4_ledger.verify(source, ledger) != "PASS":
                raise RuntimeError(f"H4 self-verification did not pass for {name}")
            prefixes = []
            size = 1 << qubits
            for n, event in enumerate(ledger["steps"], 1):
                request = _encode_request({"n": qubits, "gates": gates[:n]})
                raw = _run_worker(staged, request, size * 8)
                actual_real = [f"{word:016x}" for word in struct.unpack(f"<{size}Q", raw)]
                expected_real = [pair[0] for pair in event["post_bits"]]
                imaginary_sign_differences = [i for i, pair in enumerate(event["post_bits"])
                                              if pair[1] == "8000000000000000"]
                if any(pair[1] not in ("0000000000000000", "8000000000000000")
                       for pair in event["post_bits"]):
                    raise RuntimeError(f"unexpected nonzero H4 imaginary word in {name}")
                matches = actual_real == expected_real
                if not matches:
                    raise RuntimeError(f"Rust/H4 real words differ in {name} prefix {n}")
                prefixes.append({
                    "prefix": n, "real_words_match": matches,
                    "rust_response_sha256": hashlib.sha256(raw).hexdigest(),
                    "imaginary_negative_zero_indices_absent_from_sbq1": imaginary_sign_differences,
                })
            cases[name] = {"h4_source": json.loads(source), "prefixes": prefixes}
    if cases["z_signed_zero"]["prefixes"][0]["imaginary_negative_zero_indices_absent_from_sbq1"] != [1]:
        raise RuntimeError("expected one-Z imaginary negative-zero control did not reproduce")
    return {
        "schema": "sharkbyte-rust-h4-real-prefix-overlap-v1",
        "worker_sha256": actual,
        "worker_protocol": "SBQ1",
        "host": {"system": platform.system(), "machine": platform.machine(),
                 "python": platform.python_version()},
        "source_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in
                          (Path("sharkbyte_alpha/rust_quantum.py"),
                           Path("native/sharkbyte-rust/src/lib.rs"), Path(__file__).relative_to(Path.cwd()))},
        "h4_reference_modules": ledger["modules"],
        "real_word_prefixes_compared": sum(len(case["prefixes"]) for case in cases.values()),
        "unsigned_imaginary_zero_is_not_h4_word_equivalence": True,
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", required=True, type=Path)
    parser.add_argument("--worker-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = compare(args.worker, args.worker_sha256)
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(report, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")
    print(f"PASS: {report['real_word_prefixes_compared']} sampled real prefixes, negative-zero counterexample reproduced")
    return 0


if __name__ == "__main__":
    sys.exit(main())
