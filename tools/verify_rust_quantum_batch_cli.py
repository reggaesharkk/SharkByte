"""Verify the installed batch CLI and the SBB2 wire format, even under -OO."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sbb2(frames):
    return (b"SBB2" + struct.pack("<H", len(frames))
            + b"".join(struct.pack("<HH", index, len(payload)) + payload
                       for index, payload in enumerate(frames)))


def verify_wire(worker):
    one = b"SBQ1\x01x\x00\x00"
    empty = b"SBQ1\x01"
    good = sbb2([one, empty])

    def run(bytes_in):
        return subprocess.run([str(worker)], input=bytes_in, timeout=30, capture_output=True)

    response = run(good)
    expected = (b"SBB2\x02\x00" + struct.pack("<HH", 0, len(one)) + one
                + struct.pack("<H2d", 16, 0, 1)
                + struct.pack("<HH", 1, len(empty)) + empty + struct.pack("<H2d", 16, 1, 0))
    require(response.returncode == 0 and response.stdout == expected,
            "SBB2 worker did not echo exact framed requests and amplitudes")

    cases = {
        "empty": b"",
        "legacy protocol on batch worker": one,
        "wrong batch version": b"SBB0" + good[4:],
        "zero records": b"SBB2" + struct.pack("<H", 0),
        "1001 records": b"SBB2" + struct.pack("<H", 1001),
        "truncated count": good[:5],
        "truncated second item": good[:-1],
        "trailing bytes": good + b"x",
        "first frame misordered": good[:6] + b"\x01\x00" + good[8:],
        "second frame duplicated": good[:18] + b"\x00\x00" + good[20:],
        "frame length overflowing": good[:8] + b"\xff\xff" + good[10:],
        "later item invalid qubits": sbb2([one, b"SBQ1\x07"]),
        "later item invalid gate": sbb2([one, b"SBQ1\x01r\x00\x00"]),
        "later item invalid operand": sbb2([one, b"SBQ1\x01x\x01\x00"]),
        "later item nonzero reserved argument": sbb2([one, b"SBQ1\x01x\x00\x01"]),
        "later item CX alias": sbb2([one, b"SBQ1\x02c\x00\x00"]),
        "later item partial operation": sbb2([one, b"SBQ1\x01x\x00"]),
        "input larger than batch cap": b"SBB2" + bytes(6 + 1000 * (4 + 773)),
    }
    for name, payload in cases.items():
        rejected = run(payload)
        require(rejected.returncode != 0 and not rejected.stdout,
                f"SBB2 worker accepted or streamed a partial result for {name}")
    return len(cases)


def verify_receipt(value, manifest, backend, sources, requests, pin=None):
    require(value["schema"] == "sharkbyte-quantum-batch/v1", "wrong batch schema")
    require(value["backend"] == backend, "unexpected batch backend")
    require(value["manifest_sha256"] == sha(manifest), "manifest digest drifted")
    require(value["count"] == len(sources) == len(value["results"]), "wrong result count")
    if pin is None:
        require("worker_sha256" not in value and "worker_protocol" not in value,
                "non-Rust batch carries Rust identity")
    else:
        require(value["worker_sha256"] == pin and value["worker_protocol"] == "SBB2",
                "Rust batch worker identity or protocol drifted")
    unsigned = {k: v for k, v in value.items() if k != "record_sha256"}
    encoded = json.dumps(unsigned, ensure_ascii=True, allow_nan=False, sort_keys=True,
                         separators=(",", ":")).encode("ascii")
    require(value["record_sha256"] == sha(encoded), "batch record digest mismatch")
    for i, (row, source, request) in enumerate(zip(value["results"], sources, requests)):
        require(row["index"] == i, f"result {i}: order drifted")
        require(row["source_sha256"] == sha(source.encode("utf-8")),
                f"result {i}: source binding drifted")
        require(row["request_sha256"] == sha(request), f"result {i}: request binding drifted")
    return value["results"]


def compare(baseline, other):
    for i, (left, right) in enumerate(zip(baseline, other)):
        a, b = left["result"], right["result"]
        require(a["counts"] == b["counts"], f"result {i}: seeded counts mismatch")
        require(a["probabilities"].keys() == b["probabilities"].keys(),
                f"result {i}: basis labels mismatch")
        require(all(math.isfinite(v) and abs(a["probabilities"][k] - v) <= 1e-12
                    for k, v in b["probabilities"].items()),
                f"result {i}: probabilities mismatch")
        require(0 <= b["reference_max_amplitude_error"] <= 1e-11,
                f"result {i}: reference error too large")


def verify(cli, worker):
    malformed = verify_wire(worker)
    pin = sha(worker.read_bytes())
    wrong_pin = ("0" if pin[0] != "0" else "1") + pin[1:]
    environment = dict(os.environ, PYTHONOPTIMIZE=str(sys.flags.optimize))
    with tempfile.TemporaryDirectory(prefix="sharkbyte-batch-cli-") as tmp:
        root = Path(tmp)
        source_path = root / "sources.json"
        output_path = root / "batch.json"
        profile_path = root / "profile.json"
        command = ["quantum-batch", str(source_path)]
        rust = ["--backend", "rust-batch", "--rust-worker", str(worker),
                "--rust-worker-sha256", pin]

        def invocation(*options, success=True, diagnostic=None):
            result = subprocess.run([str(cli), *command, *map(str, options)], timeout=45,
                                    env=environment, capture_output=True, text=True)
            require((result.returncode == 0) == success,
                    f"unexpected exit {result.returncode}: {result.stderr}")
            if not success:
                require(not result.stdout, "refusal emitted partial receipt")
            if diagnostic is not None:
                require(diagnostic.casefold() in result.stderr.casefold(),
                        f"want {diagnostic!r}, received {result.stderr!r}")
            return json.loads(result.stdout) if result.stdout.strip() else None

        sources = (
            "qubits 1; shots 23; seed 0; x 0; measure_all;",
            "quantum bell { qubits 2; shots 40; seed 17; h 0; cx 0 1; measure_all; }",
            "qubits 1; shots 23; seed 0; x 0; measure_all; // same request, different source Δ",
            "qubits 1; shots 23; seed 42; z 0; measure_all;",
            "qubits 6; shots 1; h 5; measure_all;",
        )
        requests = (
            b"SBQ1\x01x\x00\x00", b"SBQ1\x02h\x00\x00c\x00\x01",
            b"SBQ1\x01x\x00\x00", b"SBQ1\x01z\x00\x00", b"SBQ1\x06h\x05\x00",
        )
        raw = json.dumps(sources, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        source_path.write_bytes(raw)
        baseline = verify_receipt(invocation(), raw, "python", sources, requests)
        real = verify_receipt(invocation("--backend", "python-real"), raw,
                              "python-real", sources, requests)
        actual_value = invocation(*rust)
        actual = verify_receipt(actual_value, raw, "rust-batch", sources, requests, pin)
        compare(baseline, real)
        compare(baseline, actual)
        invocation(*rust, "--output", output_path, "--profile", profile_path)
        output = json.loads(output_path.read_text(encoding="utf-8"))
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        require(output == actual_value, "profiling changed canonical execution evidence")
        compare(baseline, verify_receipt(output, raw, "rust-batch", sources, requests, pin))
        require(isinstance(profile, dict) and profile, "missing separate batch profiler")
        output_saved = output_path.read_bytes()
        invocation(*rust, "--output", output_path, success=False)
        require(output_path.read_bytes() == output_saved, "existing receipt was overwritten")

        # Every supported boundary size, keeping circuits cheap enough for all hosts.
        cheap = "qubits 1; shots 1; x 0; measure_all;"
        for amount in (1, 100, 1000):
            cases = [cheap] * amount
            expected = [requests[0]] * amount
            raw = json.dumps(cases).encode("utf-8")
            source_path.write_bytes(raw)
            rows = verify_receipt(invocation(*rust), raw, "rust-batch", cases, expected, pin)
            require(all(row["result"]["counts"]["1"] == 1 for row in rows),
                    f"batch of {amount}: output mismatch")

        refused = root / "must-not-exist.json"
        source_path.write_bytes(json.dumps([cheap, "qubits 1; shots 4097; measure_all;"]).encode())
        invocation(*rust, "--output", refused, success=False)
        require(not refused.exists(), "invalid later item created a partial receipt")
        source_path.write_bytes(json.dumps([cheap, "qubits 1; rx 0.5 0; measure_all;"]).encode())
        invocation(*rust, success=False)
        source_path.write_bytes(json.dumps([cheap]).encode())
        invocation(*rust[:-2], success=False)
        invocation(*rust[:-1], wrong_pin, success=False, diagnostic="sha-256")
        invocation(*rust[:-1], "g" * 64, success=False, diagnostic="sha-256")
        invocation("--rust-worker", worker, success=False)

        original_manifest = source_path.read_bytes()
        invocation(*rust, "--output", source_path, success=False)
        require(source_path.read_bytes() == original_manifest, "manifest was overwritten")

    print(f"SBB2 parity, 1/100/1000 batch counts, {malformed} wire refusals,"
          f" pinned receipts and refusal controls passed (optimization {sys.flags.optimize})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--worker", type=Path, required=True)
    args = parser.parse_args()
    verify(args.cli.resolve(strict=True), args.worker.resolve(strict=True))
