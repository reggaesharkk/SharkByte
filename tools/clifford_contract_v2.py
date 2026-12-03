"""Inactive, offline Clifford contract with exact request and ordered claim binding.

The existing v1 compact checker supplies independent numerical replay. This
version adds fail-closed request binding without registering a public backend.
"""
import argparse
import hashlib
import hmac
import json
import os
import re
import stat
import sys

from tools import clifford_certificate as v1

REQUEST_SCHEMA = "sharkbyte-offline-clifford-request/v2"
CERTIFICATE_SCHEMA = "sharkbyte-offline-clifford-certificate/v2"
POLICY = "sharkbyte-clifford-offline-bounded/v1"
MAX_REQUEST_BYTES = 256 * 1024
MAX_CERTIFICATE_BYTES = v1.MAX_BYTES
canonical = v1.canonical


def _sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _unique_specs(sequence, label):
    if len(set(sequence)) != len(sequence):
        raise ValueError(f"duplicate {label} query")


def validate_request(request):
    """Validate the independently supplied version, policy, circuit and query lists."""
    v1._keys(request, ("schema", "policy", "circuit", "amplitude_queries",
                      "probability_queries"), "v2 request")
    if request["schema"] != REQUEST_SCHEMA:
        raise ValueError("unsupported Clifford request schema")
    if request["policy"] != POLICY:
        raise ValueError("unsupported Clifford resource policy")
    n, _ = v1._read_circuit(request["circuit"])
    amps, probs = request["amplitude_queries"], request["probability_queries"]
    if type(amps) is not list or len(amps) > v1.MAX_CLAIMS:
        raise ValueError("amplitude queries must be an ordered bounded array")
    if type(probs) is not list or len(probs) > v1.MAX_CLAIMS:
        raise ValueError("probability queries must be an ordered bounded array")
    for basis in amps:
        v1._integer(basis, 0, (1 << n) - 1, "amplitude query basis")
    _unique_specs(amps, "amplitude")
    keys = []
    for query in probs:
        v1._keys(query, ("wires", "outcome"), "probability query")
        wires = query["wires"]
        if type(wires) is not list or len(wires) > n:
            raise ValueError("invalid probability query wire array")
        for wire in wires:
            v1._integer(wire, 0, n - 1, "probability query wire")
        if len(set(wires)) != len(wires):
            raise ValueError("duplicate probability query wire")
        outcome = v1._integer(query["outcome"], 0, (1 << len(wires)) - 1,
                              "probability query outcome")
        keys.append((tuple(wires), outcome))
    _unique_specs(keys, "probability")
    if len(canonical(request)) > MAX_REQUEST_BYTES:
        raise ValueError("Clifford request byte budget exceeded")
    return request


def validate_certificate(cert):
    """Validate schema, digest and internal claim binding. Does not replay the circuit."""
    v1._keys(cert, ("schema", "request", "state", "amplitudes", "probabilities",
                   "record_sha256"), "v2 certificate")
    if cert["schema"] != CERTIFICATE_SCHEMA:
        raise ValueError("unsupported Clifford certificate schema")
    request = validate_request(cert["request"])
    n = request["circuit"]["qubits"]
    v1._read_state(cert["state"], n)
    amps, probs = cert["amplitudes"], cert["probabilities"]
    v1._read_claims(amps, probs, n)
    if [claim["basis"] for claim in amps] != request["amplitude_queries"]:
        raise ValueError("amplitude claims do not match the exact ordered requests")
    advertised = [{"wires": claim["wires"], "outcome": claim["outcome"]} for claim in probs]
    if advertised != request["probability_queries"]:
        raise ValueError("probability claims do not match the exact ordered requests")
    seal = cert["record_sha256"]
    if type(seal) is not str or not re.fullmatch(r"[0-9a-f]{64}", seal):
        raise ValueError("invalid v2 SHA-256 field")
    if len(canonical(cert)) > MAX_CERTIFICATE_BYTES:
        raise ValueError("Clifford certificate byte budget exceeded")
    body = {k: v for k, v in cert.items() if k != "record_sha256"}
    if not hmac.compare_digest(seal, _sha(body)):
        raise ValueError("Clifford v2 certificate digest mismatch")
    return request


def verify(cert, expected_request):
    """Bind the external request, then independently replay through the unchanged checker."""
    expected = validate_request(expected_request)
    actual = validate_certificate(cert)
    if canonical(expected) != canonical(actual):
        raise ValueError("Clifford certificate does not match the external v2 request")
    # The v1 projection is used solely as a checked arithmetic/replay adapter.
    # Its recomputed integrity field cannot satisfy v2 request binding.
    projection = {"schema": v1.SCHEMA, "circuit": expected["circuit"],
                  "state": cert["state"], "amplitudes": cert["amplitudes"],
                  "probabilities": cert["probabilities"]}
    projection["record_sha256"] = _sha(projection)
    checked = v1.verify(projection, expected["circuit"])
    if checked.get("status") != "VERIFIED":
        raise ValueError("independent Clifford replay did not verify")
    return {**checked, "schema": CERTIFICATE_SCHEMA, "policy": expected["policy"],
            "request_sha256": _sha(expected), "record_sha256": cert["record_sha256"]}


def build_certificate(request, state=None):
    """Producer convenience. A produced record is not a verification verdict."""
    from tools.clifford_affine import run
    from tools.clifford_research import make_certificate

    validate_request(request)
    # Own the ordered request data rather than retaining caller lists.
    request = json.loads(canonical(request))
    circuit = request["circuit"]
    if state is None:
        state = run(circuit["qubits"], circuit["gates"], circuit["initial_basis"])
    produced = make_certificate(
        circuit, state, request["amplitude_queries"],
        [(q["wires"], q["outcome"]) for q in request["probability_queries"]],
    )
    cert = {"schema": CERTIFICATE_SCHEMA, "request": request, "state": produced["state"],
            "amplitudes": produced["amplitudes"], "probabilities": produced["probabilities"]}
    cert["record_sha256"] = _sha(cert)
    validate_certificate(cert)
    return cert


def _read_bytes(path, limit):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("Clifford contract input must be a regular file")
        data = source.read(limit + 1)
    if not 1 <= len(data) <= limit:
        raise ValueError("Clifford contract input exceeds the byte budget or is empty")
    return data


def _parse_json(data, limit):
    if type(data) is not bytes or not 1 <= len(data) <= limit:
        raise ValueError("Clifford contract JSON bytes exceed the limit or are empty")
    try:
        value = json.loads(data.decode("ascii"), object_pairs_hook=v1._unique_object,
                           parse_int=v1._small_decimal, parse_float=v1._no_other_numbers,
                           parse_constant=v1._no_other_numbers)
        encoded = canonical(value)
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("invalid bounded ASCII JSON") from exc
    if data != encoded and data != encoded + b"\n":
        raise ValueError("noncanonical Clifford contract JSON")
    return value


def load_request(path):
    raw = _read_bytes(path, MAX_REQUEST_BYTES)
    return validate_request(_parse_json(raw, MAX_REQUEST_BYTES))


def parse_certificate(raw):
    """Parse canonical raw JSON and verify framing, not numerical claims."""
    cert = _parse_json(raw, MAX_CERTIFICATE_BYTES)
    validate_certificate(cert)
    return cert


def load_certificate(path):
    return parse_certificate(_read_bytes(path, MAX_CERTIFICATE_BYTES))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    produce = sub.add_parser("produce", help="produce but do not verify a certificate")
    produce.add_argument("request")
    produce.add_argument("--output", required=True)
    check = sub.add_parser("verify", help="require an independent expected request and replay")
    check.add_argument("request")
    check.add_argument("certificate")
    for child in (produce, check):
        child.add_argument("--format", choices=("json", "binary"), default="json")
    args = parser.parse_args(argv)
    try:
        request = load_request(args.request)
        if args.command == "produce":
            cert = build_certificate(request)
            if args.format == "binary":
                from tools.clifford_binary_v2 import encode
                payload = encode(cert)
            else:
                payload = canonical(cert) + b"\n"
            with open(args.output, "xb") as f:
                f.write(payload)
        else:
            if args.format == "binary":
                from tools.clifford_binary_v2 import decode
                cert = decode(_read_bytes(args.certificate, MAX_CERTIFICATE_BYTES))
            else:
                cert = load_certificate(args.certificate)
            print(canonical(verify(cert, request)).decode("ascii"))
        return 0
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        print(f"clifford contract v2: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
