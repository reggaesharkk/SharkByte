"""Offline-only producer and commands for the signed compact Clifford experiment."""
import argparse
import hashlib
from itertools import islice
import json
import os
from pathlib import Path
import stat
import sys

from tools.clifford_affine import run
from tools.clifford_certificate import canonical, load_certificate, verify

SCHEMA = "sharkbyte-offline-clifford-certificate/v1"
_MAX_REQUEST_BYTES = 256 * 1024
_MAX_CERTIFICATE_BYTES = 2 * 1024 * 1024


def _strict_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate JSON field")
        data[key] = value
    return data


def _refuse_constant(value):
    raise ValueError(f"unsupported JSON constant {value}")


def load_request(path):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("Clifford request must be a regular file")
        raw = f.read(_MAX_REQUEST_BYTES + 1)
    if not 1 <= len(raw) <= _MAX_REQUEST_BYTES:
        raise ValueError("Clifford request byte budget exceeded")
    return _circuit(json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object,
                               parse_constant=_refuse_constant))


def _circuit(data):
    if not isinstance(data, dict) or set(data) != {"qubits", "initial_basis", "gates"}:
        raise ValueError("expected exactly qubits, initial_basis and gates")
    gates = data["gates"]
    if not isinstance(gates, (list, tuple)) or len(gates) > 4096:
        raise ValueError("expected a bounded gate list")
    normalized = []
    for gate in gates:
        if (not isinstance(gate, (list, tuple)) or len(gate) != 2
                or not isinstance(gate[1], (list, tuple)) or len(gate[1]) > 2):
            raise ValueError("invalid Clifford gate shape")
        normalized.append([gate[0], list(gate[1])])
    return {"qubits": data["qubits"], "initial_basis": data["initial_basis"], "gates": normalized}


def make_certificate(circuit, state, amplitude_queries=(), probability_queries=()):
    """Serialize a producer's claims. Use independent verify() on the result."""
    circuit = _circuit(circuit)
    if state.n != circuit["qubits"]:
        raise ValueError("state qubit count differs from circuit")
    amplitude_queries = list(islice(amplitude_queries, 33))
    probability_queries = list(islice(probability_queries, 33))
    if max(len(amplitude_queries), len(probability_queries)) > 32:
        raise ValueError("Clifford query budget exceeded")
    amplitudes = []
    probabilities = []
    for basis in amplitude_queries:
        sign, exponent = state.amplitude(basis)
        amplitudes.append({"basis": basis, "sign": sign, "denominator_sqrt2_power": exponent})
    for wires, outcome in probability_queries:
        wires = list(islice(wires, state.n + 1))
        numerator, exponent = state.probability(wires, outcome)
        probabilities.append({"wires": wires, "outcome": outcome, "numerator": numerator,
                              "denominator_power_of_two": exponent})
    report = {
        "schema": SCHEMA, "circuit": circuit,
        "state": {"offset": state.offset, "columns": list(state.columns),
                  "linear": state.linear, "rows": list(state.rows),
                  "global_phase": state.global_phase},
        "amplitudes": amplitudes, "probabilities": probabilities,
    }
    encoded = canonical(report)
    if len(encoded) + 90 > _MAX_CERTIFICATE_BYTES:
        raise ValueError("Clifford certificate byte budget exceeded")
    report["record_sha256"] = hashlib.sha256(encoded).hexdigest()
    return report


def _wires(value):
    try:
        return [int(item) for item in value.split(",")] if value else []
    except ValueError as exc:
        raise argparse.ArgumentTypeError("wires must be comma-separated indices") from exc


def _probability(value):
    try:
        wires, outcome = value.split(":", maxsplit=1)
        return _wires(wires), int(outcome)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("probability query must be WIRES:OUTCOME") from exc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    actions = p.add_subparsers(dest="command", required=True)
    producer = actions.add_parser("produce")
    producer.add_argument("request", type=Path)
    producer.add_argument("--output", type=Path, required=True)
    producer.add_argument("--amplitude", action="append", type=int, default=[])
    producer.add_argument("--probability", action="append", type=_probability, default=[])
    checker = actions.add_parser("verify")
    checker.add_argument("request", type=Path)
    checker.add_argument("certificate", type=Path)
    sample = actions.add_parser("sample")
    sample.add_argument("request", type=Path)
    sample.add_argument("--wires", type=_wires, required=True)
    sample.add_argument("--shots", type=int, required=True)
    sample.add_argument("--seed", type=int, required=True)
    args = p.parse_args(argv)
    try:
        circuit = load_request(args.request)
        if args.command == "verify":
            receipt = load_certificate(args.certificate)
            print(canonical(verify(receipt, circuit)).decode("ascii"))
            return 0
        state = run(circuit["qubits"], circuit["gates"], circuit["initial_basis"])
        if args.command == "sample":
            outcome = state.sample(args.wires, args.shots, args.seed)
            print(canonical({"schema": "sharkbyte-offline-clifford-samples/v1",
                             "verified_certificate": False, "wires": args.wires,
                             "outcomes": outcome}).decode("ascii"))
        else:
            report = make_certificate(circuit, state, args.amplitude, args.probability)
            with args.output.open("xb") as f:
                f.write(canonical(report) + b"\n")
        return 0
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        print(f"clifford research: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
