"""Independent checker for offline affine-quadratic Clifford certificates.

This validates bounded replay against a separately supplied circuit. A digest
is only a canonical integrity check, not a signature or worker attestation.
No producer or production backend is imported.
"""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import sys

SCHEMA = "sharkbyte-offline-clifford-certificate/v1"
MAX_BYTES = 2 * 1024 * 1024
MAX_QUBITS = 1000
MAX_GATES = 4096
MAX_HADAMARDS = 1024
MAX_CLAIMS = 32
# This budget covers pivot work and representation scans independently of the
# producer. An otherwise valid certificate can receive a resource refusal.
MAX_WORK = 24_000_000
_OPERANDS = {"x": 1, "z": 1, "cx": 2, "h": 1}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def _keys(value, fields, label):
    if type(value) is not dict or value.keys() != set(fields):
        raise ValueError(f"invalid {label} fields")


def _integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be a plain integer in the allowed range")
    return value


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON member")
        result[key] = value
    return result


def _small_decimal(text):
    # 2**1000 requires 302 digits. Fail before constructing oversized ints.
    if len(text.lstrip("-")) > 310:
        raise ValueError("oversized JSON integer")
    return int(text)


def _no_other_numbers(_):
    raise ValueError("only integer JSON numbers are allowed")


def _parse(path, canonical_only):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("certificate input must be a regular file")
        raw = source.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("JSON file exceeds the 2 MiB limit or is empty")
    try:
        value = json.loads(raw.decode("ascii"), object_pairs_hook=_unique_object,
                           parse_int=_small_decimal, parse_float=_no_other_numbers,
                           parse_constant=_no_other_numbers)
        if canonical_only:
            representation = canonical(value)
            if raw != representation and raw != representation + b"\n":
                raise ValueError("noncanonical certificate JSON")
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("invalid bounded ASCII JSON") from exc
    return value


def load_certificate(path):
    """Read bounded canonical ASCII JSON, allowing one terminal LF."""
    value = _parse(path, canonical_only=True)
    if type(value) is not dict:
        raise ValueError("certificate must be a JSON object")
    return value


def _read_circuit(value):
    _keys(value, ("qubits", "initial_basis", "gates"), "circuit")
    n = _integer(value["qubits"], 1, MAX_QUBITS, "qubits")
    _integer(value["initial_basis"], 0, (1 << n) - 1, "initial basis")
    gates = value["gates"]
    if type(gates) is not list or len(gates) > MAX_GATES:
        raise ValueError("gates must be a bounded array")
    count_h = 0
    for gate in gates:
        if type(gate) is not list or len(gate) != 2 or type(gate[0]) is not str:
            raise ValueError("malformed gate")
        name, operands = gate
        arity = _OPERANDS.get(name)
        if arity is None or type(operands) is not list or len(operands) != arity:
            raise ValueError("unsupported operation or gate arity")
        for wire in operands:
            _integer(wire, 0, n - 1, "wire")
        if len(set(operands)) != arity:
            raise ValueError("aliased controlled gate operands")
        count_h += name == "h"
        if count_h > MAX_HADAMARDS:
            raise ValueError("Hadamard replay limit exceeded")
    return n, count_h


def _read_state(state, n):
    _keys(state, ("offset", "columns", "linear", "rows", "global_phase"), "state")
    physical_max = (1 << n) - 1
    _integer(state["offset"], 0, physical_max, "offset")
    if type(state["columns"]) is not list or len(state["columns"]) > n:
        raise ValueError("invalid compact support columns")
    for column in state["columns"]:
        _integer(column, 1, physical_max, "column")
    rank = len(state["columns"])
    parameter_max = (1 << rank) - 1
    _integer(state["linear"], 0, parameter_max, "linear phase")
    _integer(state["global_phase"], 0, 1, "global phase")
    if type(state["rows"]) is not list or len(state["rows"]) != rank:
        raise ValueError("invalid compact phase rows")
    for i, row in enumerate(state["rows"]):
        _integer(row, 0, parameter_max, "quadratic phase row")
        if row & ((2 << i) - 1):
            raise ValueError("phase rows must be strictly upper triangular")


def _read_claims(amplitudes, probabilities, n):
    if type(amplitudes) is not list or len(amplitudes) > MAX_CLAIMS:
        raise ValueError("invalid amplitude claim count")
    if type(probabilities) is not list or len(probabilities) > MAX_CLAIMS:
        raise ValueError("invalid probability claim count")
    for claim in amplitudes:
        _keys(claim, ("basis", "sign", "denominator_sqrt2_power"), "amplitude")
        _integer(claim["basis"], 0, (1 << n) - 1, "amplitude basis")
        _integer(claim["sign"], -1, 1, "amplitude sign")
        _integer(claim["denominator_sqrt2_power"], 0, n, "amplitude exponent")
        if claim["sign"] == 0 and claim["denominator_sqrt2_power"] != 0:
            raise ValueError("zero amplitude must use exponent zero")
    for claim in probabilities:
        _keys(claim, ("wires", "outcome", "numerator", "denominator_power_of_two"),
              "probability")
        wires = claim["wires"]
        if type(wires) is not list or len(wires) > n:
            raise ValueError("invalid measured wire array")
        for wire in wires:
            _integer(wire, 0, n - 1, "measured wire")
        if len(set(wires)) != len(wires):
            raise ValueError("duplicate measured wire")
        _integer(claim["outcome"], 0, (1 << len(wires)) - 1, "marginal outcome")
        _integer(claim["numerator"], 0, 1, "probability numerator")
        _integer(claim["denominator_power_of_two"], 0, len(wires), "marginal exponent")
        if claim["numerator"] == 0 and claim["denominator_power_of_two"] != 0:
            raise ValueError("zero probability must use exponent zero")


class _Budget:
    def __init__(self):
        self.used = 0

    def take(self, amount=1):
        self.used += amount
        if self.used > MAX_WORK:
            raise ValueError("independent compact replay work limit exceeded")


class _Span:
    """Highest-physical-bit elimination retaining witnesses in input order."""

    def __init__(self, columns, budget, mask=None):
        self.pivots = {}
        self.budget = budget
        for i, entry in enumerate(columns):
            vector = entry if mask is None else entry & mask
            coeff = 1 << i
            while vector:
                budget.take()
                pivot = vector.bit_length() - 1
                known = self.pivots.get(pivot)
                if known is None:
                    self.pivots[pivot] = vector, coeff
                    break
                vector ^= known[0]
                coeff ^= known[1]

    def solve(self, vector):
        coeff = 0
        while vector:
            self.budget.take()
            known = self.pivots.get(vector.bit_length() - 1)
            if known is None:
                return None
            vector ^= known[0]
            coeff ^= known[1]
        return coeff


def _read_fast(wires, value):
    """Little-endian projection: output bit i selects input wire wires[i]."""
    return sum(((value >> i) & 1) << wire for i, wire in enumerate(wires))


def _bitlist(columns, bit):
    result = 0
    for i, column in enumerate(columns):
        if column & bit:
            result |= 1 << i
    return result


def _forget(mask, pivot):
    low_mask = (1 << pivot) - 1
    return (mask & low_mask) | ((mask >> (pivot + 1)) << pivot)


def _flip_if_target(vector, source_wire, target_wire):
    return vector ^ target_wire if vector & source_wire else vector


class _State:
    def __init__(self, offset, budget):
        self.offset = offset
        self.columns = []
        self.linear = 0
        self.rows = []
        self.constant = 0
        self.budget = budget

    def serializable(self):
        return {"offset": self.offset, "columns": self.columns, "linear": self.linear,
                "rows": self.rows, "global_phase": self.constant}

    def phase_delta(self, point):
        """Return q(point) xor q(0) using upper triangular row masks."""
        self.budget.take(len(self.rows) + 1)
        parity = (point & self.linear).bit_count() & 1
        active = point
        while active:
            bit = active & -active
            row = self.rows[bit.bit_length() - 1]
            parity ^= (row & point).bit_count() & 1
            active ^= bit
        return parity

    def polar(self, point):
        """Return the coefficient mask of the linear form q(point+u)+q(point)+q(u)+q(0)."""
        self.budget.take(len(self.rows))
        result = 0
        for i, row in enumerate(self.rows):
            if (point & row).bit_count() & 1:
                result ^= 1 << i
            if point & (1 << i):
                result ^= row
        return result

    def product_phase(self, a0, a, b0, b):
        """XOR the product of two affine GF(2) forms into q."""
        self.budget.take(len(self.rows) + 1)
        self.constant ^= a0 & b0
        self.linear ^= (a if b0 else 0) ^ (b if a0 else 0) ^ (a & b)
        for i in range(len(self.rows)):
            flag = 1 << i
            high = -2 * flag
            if a & flag:
                self.rows[i] ^= b & high
            if b & flag:
                self.rows[i] ^= a & high

    def apply(self, op, wires):
        target = 1 << wires[0]
        rank = len(self.columns)
        self.budget.take(rank + 1)
        if op == "x":
            self.offset ^= target
        elif op == "z":
            self.constant ^= int(bool(self.offset & target))
            self.linear ^= _bitlist(self.columns, target)
        elif op == "cx":
            other = 1 << wires[1]
            self.offset = _flip_if_target(self.offset, target, other)
            self.columns = [_flip_if_target(col, target, other) for col in self.columns]
        else:
            self._hadamard(target)

    def _hadamard(self, target):
        target_bias = int(bool(self.offset & target))
        target_linear = _bitlist(self.columns, target)
        coeff = _Span(self.columns, self.budget).solve(target)
        clear = ~target
        if coeff is None:
            new_var = 1 << len(self.columns)
            self.offset &= clear
            self.columns = [column & clear for column in self.columns] + [target]
            self.rows.append(0)
            self.product_phase(target_bias, target_linear, 0, new_var)
            return

        # Parametrize x = u + z*coeff with u[pivot]=0. The two terms
        # indexed by z cancel except at output bit alpha xor polar(coeff,u).
        pivot = (coeff & -coeff).bit_length() - 1
        alpha = self.phase_delta(coeff)
        polar = self.polar(coeff)
        self.offset = (self.offset & clear) | (target if alpha else 0)
        self.columns = [
            (col & clear) | (target if (polar >> i) & 1 else 0)
            for i, col in enumerate(self.columns) if i != pivot
        ]
        self.linear = _forget(self.linear, pivot)
        self.rows = [_forget(row, pivot) for i, row in enumerate(self.rows) if i != pivot]
        self.product_phase(target_bias, _forget(target_linear, pivot), alpha,
                           _forget(polar, pivot))


def _replay(circuit, budget):
    state = _State(circuit["initial_basis"], budget)
    for operation, wires in circuit["gates"]:
        state.apply(operation, wires)
    return state


def _verify_claims(cert, replay, budget):
    rank = len(replay.columns)
    if cert["amplitudes"]:
        full = _Span(replay.columns, budget)
        for claim in cert["amplitudes"]:
            witness = full.solve(claim["basis"] ^ replay.offset)
            if witness is None:
                expected = 0, 0
            else:
                expected = (1 - 2 * (replay.constant ^ replay.phase_delta(witness)), rank)
            if (claim["sign"], claim["denominator_sqrt2_power"]) != expected:
                raise ValueError("amplitude claim does not follow from replay")
    projections = {}
    for claim in cert["probabilities"]:
        wires = claim["wires"]
        budget.take(len(wires) + rank)
        mask = sum(1 << wire for wire in wires)
        span = projections.get(mask)
        if span is None:
            span = projections[mask] = _Span(replay.columns, budget, mask=mask)
        requested = _read_fast(wires, claim["outcome"])
        witness = span.solve(requested ^ (replay.offset & mask))
        expected = (0, 0) if witness is None else (1, len(span.pivots))
        if (claim["numerator"], claim["denominator_power_of_two"]) != expected:
            raise ValueError("probability claim does not follow from replay")


def verify(cert, expected_circuit):
    """Replay and check all advertised claims against an external circuit.

    Query correctness is replayed, but the caller must inspect the claim list
    if it also cares which queries are present. No query set is authenticated.
    """
    _keys(cert, ("schema", "circuit", "state", "amplitudes", "probabilities", "record_sha256"),
          "certificate")
    if type(cert["schema"]) is not str or cert["schema"] != SCHEMA:
        raise ValueError("unsupported certificate schema")
    n, hadamards = _read_circuit(cert["circuit"])
    _read_circuit(expected_circuit)
    if cert["circuit"] != expected_circuit:
        raise ValueError("certificate circuit differs from expected request")
    _read_state(cert["state"], n)
    _read_claims(cert["amplitudes"], cert["probabilities"], n)
    digest = cert["record_sha256"]
    if type(digest) is not str or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid certificate record digest")
    encoded = canonical({key: value for key, value in cert.items() if key != "record_sha256"})
    if len(encoded) + len(digest) + len(',"record_sha256":""') > MAX_BYTES:
        raise ValueError("certificate exceeds 2 MiB")
    if not hmac.compare_digest(hashlib.sha256(encoded).hexdigest(), digest):
        raise ValueError("certificate digest mismatch")

    budget = _Budget()
    replay = _replay(expected_circuit, budget)
    if replay.serializable() != cert["state"]:
        raise ValueError("compact final state differs from independent replay")
    _verify_claims(cert, replay, budget)
    return {
        "status": "VERIFIED",
        "schema": SCHEMA,
        "qubits": n,
        "gates": len(expected_circuit["gates"]),
        "hadamards": hadamards,
        "rank": len(replay.columns),
        "amplitudes": len(cert["amplitudes"]),
        "probabilities": len(cert["probabilities"]),
        "verification_work_units": budget.used,
        "record_sha256": digest,
        "authenticated": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("certificate", type=Path)
    parser.add_argument("--expected-circuit", required=True, type=Path)
    args = parser.parse_args()
    try:
        verdict = verify(load_certificate(args.certificate),
                         _parse(args.expected_circuit, canonical_only=False))
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"certificate refused: {exc}", file=sys.stderr)
        return 1
    print(canonical(verdict).decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
