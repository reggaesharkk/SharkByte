"""Inactive request-bound Clifford witness contract; no elimination in verification."""
import argparse
import hashlib
import hmac
import json
import re
import sys

from tools import clifford_certificate as v1
from tools import clifford_contract_v2 as v2
from tools import clifford_witness_linear as gf

SCHEMA = "sharkbyte-offline-clifford-witness-certificate/v3"
CERTIFICATE_SCHEMA = SCHEMA
MAX_CERTIFICATE_BYTES = v2.MAX_CERTIFICATE_BYTES
canonical = v1.canonical
_FIELDS = ("schema", "request", "state", "amplitudes", "probabilities", "hadamards",
           "amplitude_witnesses", "projections", "probability_witnesses", "record_sha256")


def _array(value, count, label):
    if type(value) is not list or len(value) != count:
        raise ValueError(f"incorrect {label} count")
    return value


def _mask(wires):
    return sum(1 << wire for wire in wires)


def _seal(body):
    return hashlib.sha256(canonical(body)).hexdigest()


def validate_certificate(cert):
    """Bound structural allocation and check the public integrity digest, not the math."""
    v1._keys(cert, _FIELDS, "v3 witness certificate")
    if type(cert["schema"]) is not str or cert["schema"] != SCHEMA:
        raise ValueError("unsupported Clifford witness schema")
    request = v2.validate_request(cert["request"])
    n, num_h = v1._read_circuit(request["circuit"])
    full = (1 << n) - 1
    v1._read_state(cert["state"], n)
    amps, probs = cert["amplitudes"], cert["probabilities"]
    v1._read_claims(amps, probs, n)
    if [a["basis"] for a in amps] != request["amplitude_queries"]:
        raise ValueError("amplitude claims differ from ordered request")
    if [{"wires": p["wires"], "outcome": p["outcome"]} for p in probs
            ] != request["probability_queries"]:
        raise ValueError("marginal claims differ from ordered request")

    for key, count in (("hadamards", num_h), ("amplitude_witnesses", len(amps)),
                       ("probability_witnesses", len(probs))):
        for witness in _array(cert[key], count, key):
            kind, value = _array(witness, 2, "span witness fields")
            v1._integer(kind, 0, 1, "witness kind")
            v1._integer(value, 0, full, "witness mask")

    rank = len(cert["state"]["columns"])
    masks = list(dict.fromkeys(_mask(p["wires"]) for p in probs))
    for mask, proof in zip(masks, _array(cert["projections"], len(masks), "projections")):
        indices, duals, others = _array(proof, 3, "rank proof fields")
        if type(indices) is not list or len(indices) > min(rank, mask.bit_count()):
            raise ValueError("invalid projection rank")
        for idx in indices:
            v1._integer(idx, 0, rank - 1, "basis column index")
        if any(a >= b for a, b in zip(indices, indices[1:])):
            raise ValueError("basis indices must strictly increase")
        for row in _array(duals, len(indices), "dual rows"):
            v1._integer(row, 0, full, "dual row")
            if row & ~mask:
                raise ValueError("projection dual includes an unmeasured wire")
        for coeff in _array(others, rank - len(indices), "nonbasis coordinates"):
            v1._integer(coeff, 0, (1 << len(indices)) - 1, "nonbasis coordinate")

    digest = cert["record_sha256"]
    if type(digest) is not str or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid v3 SHA-256 field")
    if len(canonical(cert)) > MAX_CERTIFICATE_BYTES:
        raise ValueError("Clifford witness certificate byte budget exceeded")
    if not hmac.compare_digest(digest, _seal({k: v for k, v in cert.items()
                                             if k != "record_sha256"})):
        raise ValueError("Clifford witness certificate digest mismatch")
    return request


class _WitnessReplay(v1._State):
    """Reuse the independent v1 bit-level phase primitives, not its factorization."""
    def hadamard(self, target, coeff):
        bias = int(bool(self.offset & target))
        linear = v1._bitlist(self.columns, target)
        clear = ~target
        if coeff is None:
            var = 1 << len(self.columns)
            self.offset &= clear
            self.columns = [column & clear for column in self.columns] + [target]
            self.rows.append(0)
            self.product_phase(bias, linear, 0, var)
            return

        p = (coeff & -coeff).bit_length() - 1
        alpha = self.phase_delta(coeff)
        polar = self.polar(coeff)
        self.offset = (self.offset & clear) | (target if alpha else 0)
        self.columns = [(col & clear) | (target if (polar >> i) & 1 else 0)
                        for i, col in enumerate(self.columns) if i != p]
        self.linear = v1._forget(self.linear, p)
        self.rows = [v1._forget(row, p) for i, row in enumerate(self.rows) if i != p]
        self.product_phase(bias, v1._forget(linear, p), alpha, v1._forget(polar, p))

    def _hadamard(self, target):  # Avoid even accidental fallback through v1.apply.
        raise ValueError("Hadamard requires an independently checked span witness")


def verify(cert, expected_request):
    """Check every transition and query without calling producer or factoring a span."""
    expected = v2.validate_request(expected_request)
    actual = validate_certificate(cert)
    if expected != actual:  # Both have passed recursive exact-type validation.
        raise ValueError("witness certificate differs from the external ordered request")
    circuit = expected["circuit"]
    n = circuit["qubits"]
    budget = v1._Budget()
    state = _WitnessReplay(circuit["initial_basis"], budget)
    witnesses = iter(cert["hadamards"])
    # Independence: basis starts empty; X/Z keep it, CX is invertible,
    # H growth clears an injective projection then appends a new axis, and
    # H contraction clears a basis complementary to the checked kernel vector.
    for op, wires in circuit["gates"]:
        if op != "h":
            state.apply(op, wires)
            continue
        target = 1 << wires[0]
        budget.take(len(state.columns) + 1)
        coords = gf.check_span(state.columns, n, target, next(witnesses), budget)
        state.hadamard(target, coords)
    if state.serializable() != cert["state"]:
        raise ValueError("compact final state or phase differs from witness replay")

    rank = len(state.columns)
    for claim, witness in zip(cert["amplitudes"], cert["amplitude_witnesses"]):
        coord = gf.check_span(state.columns, n, claim["basis"] ^ state.offset, witness, budget)
        want = (0, 0) if coord is None else (
            1 - 2 * (state.constant ^ state.phase_delta(coord)), rank)
        if (claim["sign"], claim["denominator_sqrt2_power"]) != want:
            raise ValueError("signed amplitude disagrees with checked witness")

    projected = {}
    ranks = iter(cert["projections"])
    for claim, witness in zip(cert["probabilities"], cert["probability_witnesses"]):
        wires = claim["wires"]
        budget.take(len(wires) + 1)
        mask = _mask(wires)
        if mask not in projected:
            budget.take(rank)
            columns = [column & mask for column in state.columns]
            projected[mask] = columns, gf.check_projection(columns, n, next(ranks), budget)
        columns, projected_rank = projected[mask]
        target = v1._read_fast(wires, claim["outcome"]) ^ (state.offset & mask)
        coord = gf.check_span(columns, n, target, witness, budget)
        want = (0, 0) if coord is None else (1, projected_rank)
        if (claim["numerator"], claim["denominator_power_of_two"]) != want:
            raise ValueError("marginal probability disagrees with checked witness")
    return {"status": "VERIFIED", "schema": SCHEMA, "policy": expected["policy"],
            "qubits": n, "gates": len(circuit["gates"]), "hadamards": len(cert["hadamards"]),
            "rank": rank, "amplitudes": len(cert["amplitudes"]),
            "probabilities": len(cert["probabilities"]), "verification_work_units": budget.used,
            "request_sha256": _seal(expected), "record_sha256": cert["record_sha256"],
            "authenticated": False}


def build_certificate(request):
    """Generate a certificate with a separately implemented producer; not a verdict."""
    from tools.clifford_witness_producer import produce

    request = json.loads(canonical(v2.validate_request(request)))
    fields = produce(request)
    cert = {"schema": SCHEMA, "request": request, **fields}
    cert["record_sha256"] = _seal(cert)
    validate_certificate(cert)
    return cert


def parse_certificate(raw):
    cert = v2._parse_json(raw, MAX_CERTIFICATE_BYTES)
    validate_certificate(cert)
    return cert


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("produce")
    make.add_argument("request")
    make.add_argument("--output", required=True)
    check = sub.add_parser("verify")
    check.add_argument("request")
    check.add_argument("certificate")
    for child in (make, check):
        child.add_argument("--format", choices=("json", "binary"), default="json")
    args = parser.parse_args(argv)
    try:
        request = v2.load_request(args.request)
        if args.format == "binary":
            from tools.clifford_witness_binary import encode, decode
        if args.command == "produce":
            cert = build_certificate(request)
            payload = encode(cert) if args.format == "binary" else canonical(cert) + b"\n"
            with open(args.output, "xb") as stream:
                stream.write(payload)
        else:
            raw = v2._read_bytes(args.certificate, MAX_CERTIFICATE_BYTES)
            cert = decode(raw) if args.format == "binary" else parse_certificate(raw)
            print(canonical(verify(cert, request)).decode("ascii"))
        return 0
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        print(f"clifford witness v3: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
