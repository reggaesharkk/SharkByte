"""Canonical bounded SCB2 transport. Decode is not numerical verification."""

import struct

_MAGIC = b"SCB2"
_REQUEST = "sharkbyte-offline-clifford-request/v2"
_CERTIFICATE = "sharkbyte-offline-clifford-certificate/v2"
_POLICY = "sharkbyte-clifford-offline-bounded/v1"
_MAX_BYTES = 2 * 1024 * 1024
_MAX_QUBITS = 1000
_MAX_GATES = 4096
_MAX_HADAMARDS = 1024
_MAX_QUERIES = 32
_OPS = ("x", "z", "cx", "h")


def _validate(cert):
    from .clifford_contract_v2 import validate_certificate
    validate_certificate(cert)


def _width(bits):
    return (bits + 7) // 8


def _bits(number, bits):
    if type(number) is not int or not 0 <= number < (1 << bits):
        raise ValueError("SCB2 bit vector out of range")
    return number.to_bytes(_width(bits), "little")


def _check_amplitude(sign, exponent, rank):
    if sign not in (-1, 0, 1) or exponent != (rank if sign else 0):
        raise ValueError("noncanonical SCB2 signed amplitude")


def _check_probability(num, exp, rank, size):
    if num not in (0, 1) or (num == 0 and exp != 0) or exp > min(rank, size):
        raise ValueError("noncanonical SCB2 marginal probability")


def encode(cert):
    """Serialize one structurally valid v2 certificate; replay is separate."""
    _validate(cert)
    req, state = cert["request"], cert["state"]
    circuit = req["circuit"]
    n, rank = circuit["qubits"], len(state["columns"])
    result = bytearray(_MAGIC)
    result.extend(struct.pack("<HHHBB", n, rank, len(circuit["gates"]),
                              len(req["amplitude_queries"]), len(req["probability_queries"])))
    result.extend(_bits(circuit["initial_basis"], n))
    for op, wires in circuit["gates"]:
        result.append(_OPS.index(op))
        for wire in wires:
            result.extend(struct.pack("<H", wire))
    result.extend(_bits(state["offset"], n))
    result.append(state["global_phase"])
    result.extend(_bits(state["linear"], rank))
    for col in state["columns"]:
        result.extend(_bits(col, n))
    for i, row in enumerate(state["rows"]):
        result.extend(_bits(row >> (i + 1), rank - i - 1))
    for claim in cert["amplitudes"]:
        _check_amplitude(claim["sign"], claim["denominator_sqrt2_power"], rank)
        result.extend(_bits(claim["basis"], n))
        result.extend(struct.pack("<bH", claim["sign"], claim["denominator_sqrt2_power"]))
    for claim in cert["probabilities"]:
        wires = claim["wires"]
        _check_probability(claim["numerator"], claim["denominator_power_of_two"], rank, len(wires))
        result.extend(struct.pack("<H", len(wires)))
        for wire in wires:
            result.extend(struct.pack("<H", wire))
        result.extend(_bits(claim["outcome"], len(wires)))
        result.extend(struct.pack("<BH", claim["numerator"], claim["denominator_power_of_two"]))
    result.extend(bytes.fromhex(cert["record_sha256"]))
    if len(result) > _MAX_BYTES:
        raise ValueError("SCB2 byte limit exceeded")
    return bytes(result)


class _Reader:
    def __init__(self, blob):
        if type(blob) is not bytes:
            raise ValueError("SCB2 input must be immutable bytes")
        if len(blob) > _MAX_BYTES:
            raise ValueError("SCB2 byte limit exceeded")
        self.blob = memoryview(blob)
        self.pos = 0

    def read(self, size):
        end = self.pos + size
        if end > len(self.blob):
            raise ValueError("truncated SCB2 certificate")
        value = self.blob[self.pos:end]
        self.pos = end
        return value

    def u8(self):
        return self.read(1)[0]

    def u16(self):
        return int.from_bytes(self.read(2), "little")

    def bits(self, bits):
        number = int.from_bytes(self.read(_width(bits)), "little")
        if number >= (1 << bits):
            raise ValueError("nonzero SCB2 padding bits")
        return number


def decode(blob):
    """Return the canonical v2 certificate, not a verified computation."""
    reader = _Reader(blob)
    if reader.read(len(_MAGIC)) != _MAGIC:
        raise ValueError("wrong SCB2 magic")
    n, rank, gate_count = reader.u16(), reader.u16(), reader.u16()
    amp_count, prob_count = reader.u8(), reader.u8()
    if not 1 <= n <= _MAX_QUBITS or rank > n:
        raise ValueError("SCB2 dimension limit exceeded")
    if gate_count > _MAX_GATES or max(amp_count, prob_count) > _MAX_QUERIES:
        raise ValueError("SCB2 item limit exceeded")
    basis = reader.bits(n)
    gates = []
    hadamards = 0
    for _ in range(gate_count):
        tag = reader.u8()
        if tag >= len(_OPS):
            raise ValueError("unknown SCB2 opcode")
        op = _OPS[tag]
        wires = [reader.u16() for _ in range(2 if op == "cx" else 1)]
        if any(wire >= n for wire in wires) or (op == "cx" and wires[0] == wires[1]):
            raise ValueError("invalid SCB2 gate operand")
        hadamards += op == "h"
        if hadamards > _MAX_HADAMARDS:
            raise ValueError("SCB2 Hadamard limit exceeded")
        gates.append([op, wires])
    offset, global_phase = reader.bits(n), reader.u8()
    if global_phase > 1:
        raise ValueError("noncanonical SCB2 global phase")
    linear = reader.bits(rank)
    columns = [reader.bits(n) for _ in range(rank)]
    rows = [reader.bits(rank - i - 1) << (i + 1) for i in range(rank)]
    amplitudes = []
    for _ in range(amp_count):
        query_basis = reader.bits(n)
        sign, exponent = struct.unpack("<bH", reader.read(3))
        _check_amplitude(sign, exponent, rank)
        amplitudes.append({"basis": query_basis, "sign": sign,
                           "denominator_sqrt2_power": exponent})
    probabilities = []
    for _ in range(prob_count):
        size = reader.u16()
        if size > n:
            raise ValueError("SCB2 marginal width exceeds register")
        wires = [reader.u16() for _ in range(size)]
        if any(wire >= n for wire in wires) or len(set(wires)) != size:
            raise ValueError("invalid SCB2 marginal wires")
        outcome = reader.bits(size)
        num, exp = reader.u8(), reader.u16()
        _check_probability(num, exp, rank, size)
        probabilities.append({"wires": wires, "outcome": outcome, "numerator": num,
                              "denominator_power_of_two": exp})
    checksum = reader.read(32).hex()
    if reader.pos != len(blob):
        raise ValueError("trailing SCB2 bytes")
    cert = {
        "schema": _CERTIFICATE,
        "request": {
            "schema": _REQUEST,
            "policy": _POLICY,
            "circuit": {"qubits": n, "initial_basis": basis, "gates": gates},
            "amplitude_queries": [item["basis"] for item in amplitudes],
            "probability_queries": [{"wires": list(item["wires"]), "outcome": item["outcome"]}
                                    for item in probabilities],
        },
        "state": {"offset": offset, "columns": columns, "linear": linear, "rows": rows,
                  "global_phase": global_phase},
        "amplitudes": amplitudes,
        "probabilities": probabilities,
        "record_sha256": checksum,
    }
    _validate(cert)
    return cert
