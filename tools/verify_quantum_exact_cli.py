"""Exercise the installed phase-3 CLI with real Python and pinned SBB2 workers."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


VERIFY = "exact-integer-experimental/v1"
EXACT = "--experimental-exact-reference"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(record):
    return json.dumps(record, sort_keys=True, ensure_ascii=True,
                      allow_nan=False, separators=(",", ":")).encode("ascii")


def dyadic(field):
    num, exponent = field["numerator"], field["denominator_power_of_two"]
    require(type(num) is int and num >= 0, f"invalid dyadic numerator: {num!r}")
    require(type(exponent) is int and 0 <= exponent <= 4096,
            f"invalid dyadic exponent: {exponent!r}")
    return Fraction(num, 1 << exponent)


def verify(cli, worker):
    pin = digest(worker.read_bytes())
    environment = dict(os.environ, PYTHONOPTIMIZE=str(sys.flags.optimize))
    truth = (
        ("qubits 1; shots 32; seed 1; x 0; measure_all;", 0, {"0": 0.0, "1": 1.0}),
        ("qubits 1; shots 64; seed 19; h 0; measure_all;", 1, {"0": 0.5, "1": 0.5}),
        ("qubits 1; shots 32; seed 1; h 0; h 0; measure_all;", 2, {"0": 1.0, "1": 0.0}),
        ("qubits 1; shots 32; seed 1; h 0; z 0; h 0; measure_all;", 2, {"0": 0.0, "1": 1.0}),
        ("qubits 2; shots 64; seed 19; h 0; cx 0 1; z 1; measure_all;", 1,
         {"00": 0.5, "01": 0.0, "10": 0.0, "11": 0.5}),
        ("qubits 1; shots 64; seed 19; " + "h 0; " * 255 + "measure_all;", 255,
         {"0": 0.5, "1": 0.5}),
        ("qubits 1; shots 64; seed 19; " + "h 0; " * 256 + "measure_all;", 256,
         {"0": 1.0, "1": 0.0}),
    )
    source_bytes = canonical([entry[0] for entry in truth])
    with tempfile.TemporaryDirectory(prefix="sharkbyte-exact-cli-") as directory:
        manifest = Path(directory) / "sources.json"
        manifest.write_bytes(source_bytes)

        def run(*args, allowed=True):
            proc = subprocess.run([str(cli), *map(str, args)], timeout=30, env=environment,
                                  capture_output=True, text=True)
            require((proc.returncode == 0) == allowed,
                    f"unexpected CLI status {proc.returncode}: {proc.stderr}")
            if not allowed:
                require(not proc.stdout.strip(), "refused command emitted a partial result")
                return None
            return json.loads(proc.stdout)

        command = ("quantum-batch", manifest)
        backends = {
            "python": (),
            "python-real": ("--backend", "python-real"),
            "rust-batch": ("--backend", "rust-batch", "--rust-worker", worker,
                           "--rust-worker-sha256", pin),
        }
        receipts = {}
        for backend, options in backends.items():
            old = run(*command, *options)
            exact = run(*command, *options, EXACT)
            repeated = run(*command, *options, EXACT)
            require(exact == repeated, f"{backend}: noncanonical exact evidence")
            require("verification" not in old and exact["verification"] == VERIFY,
                    f"{backend}: exact verifier was not opt-in")
            require(old["count"] == exact["count"] == len(truth) and exact["backend"] == backend,
                    f"{backend}: wrong batch header")
            require(exact["manifest_sha256"] == digest(source_bytes),
                    f"{backend}: wrong manifest digest")
            require(exact["record_sha256"] == digest(canonical(
                {k: v for k, v in exact.items() if k != "record_sha256"})),
                f"{backend}: exact evidence is not sealed into the receipt")
            if backend == "rust-batch":
                require(exact["worker_sha256"] == pin and exact["worker_protocol"] == "SBB2",
                        f"{backend}: binary pin or protocol mismatch")
            for index, ((source, hadamards, expected), previous, current) in enumerate(
                    zip(truth, old["results"], exact["results"])):
                label = f"{backend} case {index}"
                require(current["index"] == previous["index"] == index,
                        f"{label}: result order mismatch")
                require(current["source_sha256"] == previous["source_sha256"] ==
                        digest(source.encode("utf-8")), f"{label}: source binding mismatch")
                require(current["request_sha256"] == previous["request_sha256"],
                        f"{label}: request binding mismatch")
                a, b = previous["result"], current["result"]
                require("exact_verification" not in a, f"{label}: default receipt changed")
                proof = b["exact_verification"]
                require(proof["schema"] == VERIFY and proof["hadamard_count"] == hadamards,
                        f"{label}: proof schema or Hadamard count mismatch")
                maximum = dyadic(proof["max_component_error_upper"])
                norm_error = dyadic(proof["candidate_norm_squared_error"])
                require(proof["component_abs_tolerance_denominator"] == 10**11
                        and proof["norm_squared_abs_tolerance_denominator"] == 10**10,
                        f"{label}: incorrect announced tolerances")
                require(maximum <= Fraction(1, 10**11) and norm_error <= Fraction(1, 10**10),
                        f"{label}: exact bound exceeds its acceptance threshold")
                display = b["reference_max_amplitude_error"]
                require(math.isfinite(display) and display >= 0
                        and Fraction(display) >= maximum,
                        f"{label}: legacy display rounded below the rigorous bound")
                if hadamards == 0:
                    require(maximum == norm_error == 0, f"{label}: exact basis state drifted")
                require(a["counts"] == b["counts"], f"{label}: seeded sampling changed")
                require(b["probabilities"].keys() == expected.keys(), f"{label}: basis labels")
                require(all(math.isfinite(v) and abs(v - expected[k]) <= 1e-12
                            and abs(a["probabilities"][k] - v) <= 1e-12
                            for k, v in b["probabilities"].items()), f"{label}: wrong probability")
            receipts[backend] = {"matrix_sha256": old["record_sha256"], "exact": exact}

        for backend, options in backends.items():
            manifest.write_bytes(canonical(["qubits 1; rx 0.5 0; measure_all;"]))
            run(*command, *options, EXACT, allowed=False)
        manifest.write_bytes(canonical([truth[0][0]]))
        run("run", manifest, EXACT, allowed=False)
    return {
        "schema": "sharkbyte-exact-reference-hosted-test/v1",
        "git_commit": os.environ.get("GITHUB_SHA"),
        "python": platform.python_version(),
        "platform": {"system": platform.system(), "machine": platform.machine()},
        "optimization": sys.flags.optimize,
        "worker_sha256": pin,
        "manifest_utf8": source_bytes.decode("ascii"),
        "receipts": receipts,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--worker", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    record = verify(args.cli.resolve(strict=True), args.worker.resolve(strict=True))
    if args.report:
        with args.report.open("x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(record, sort_keys=True, allow_nan=False, indent=2) + "\n")
    print(f"Exact reference opt-in parity and receipts: 7 known circuits × 3 backends"
          f" passed (optimization {sys.flags.optimize})")
