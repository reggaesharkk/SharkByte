import copy
from hashlib import sha256
import json
import struct
import unittest

from tools.clifford_binary_v2 import decode, encode
from tools.clifford_contract_v2 import verify


def seal(cert):
    body = {key: value for key, value in cert.items() if key != "record_sha256"}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                     allow_nan=False).encode("ascii")
    cert["record_sha256"] = sha256(raw).hexdigest()
    return cert


def fixture():
    return seal({
        "schema": "sharkbyte-offline-clifford-certificate/v2",
        "request": {
            "schema": "sharkbyte-offline-clifford-request/v2",
            "policy": "sharkbyte-clifford-offline-bounded/v1",
            "circuit": {"qubits": 3, "initial_basis": 0,
                        "gates": [["h", [0]], ["z", [0]], ["x", [1]]]},
            "amplitude_queries": [0, 2, 3],
            "probability_queries": [{"wires": [1, 0], "outcome": 3},
                                    {"wires": [1, 0], "outcome": 0},
                                    {"wires": [], "outcome": 0}],
        },
        "state": {"offset": 2, "columns": [1], "linear": 1, "rows": [0], "global_phase": 0},
        "amplitudes": [{"basis": basis, "sign": sign, "denominator_sqrt2_power": exponent}
                       for basis, sign, exponent in [(0, 0, 0), (2, 1, 1), (3, -1, 1)]],
        "probabilities": [{"wires": wires, "outcome": outcome, "numerator": num,
                           "denominator_power_of_two": exponent}
                          for wires, outcome, num, exponent in [
                              ([1, 0], 3, 1, 1), ([1, 0], 0, 0, 0), ([], 0, 1, 0)]],
    })


def replace(blob, offset, payload):
    return blob[:offset] + payload + blob[offset + len(payload):]


class BinaryV2Tests(unittest.TestCase):
    def test_semantic_round_trip_and_wire_layout(self):
        cert = fixture()
        blob = encode(cert)
        self.assertEqual(blob[:12], bytes.fromhex("534342320300010003000303"))
        self.assertEqual(blob[12:25], bytes.fromhex("00030000010000000100020001"))
        self.assertEqual(blob[-32:], bytes.fromhex(cert["record_sha256"]))
        self.assertEqual(decode(blob), cert)
        self.assertEqual(encode(decode(blob)), blob)
        self.assertEqual(verify(decode(blob), cert["request"])["status"], "VERIFIED")

    def test_reject_every_proper_prefix_trailing_and_wrong_magic(self):
        blob = encode(fixture())
        for offset in range(len(blob)):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                decode(blob[:offset])
        for malformed in (blob + b"\x00", b"SCB1" + blob[4:], b"A" * (2**21 + 1),
                          bytearray(blob)):
            with self.subTest(size=len(malformed)), self.assertRaises(ValueError):
                decode(malformed)

    def test_reject_counts_before_allocating_and_zero_padding(self):
        blob = encode(fixture())
        malformed = [
            replace(blob, 4, struct.pack("<H", 1001)),  # qubits
            replace(blob, 6, struct.pack("<H", 4)),  # rank > qubits
            replace(blob, 8, struct.pack("<H", 4097)),  # gate count
            replace(blob, 10, b"\x21"),  # amplitude claim count
            replace(blob, 11, b"\x21"),  # probability claim count
            replace(blob, 12, b"\x80"),  # basis top padding
            replace(blob, 13, b"\x04"),  # unknown opcode
            replace(blob, 14, struct.pack("<H", 3)),  # gate wire
            replace(blob, 22, b"\x80"),  # offset top padding
            replace(blob, 23, b"\x02"),  # noncanonical global phase
            replace(blob, 24, b"\x80"),  # linear top padding
            replace(blob, 25, b"\x80"),  # column top padding
            replace(blob, 26, b"\x80"),  # query basis top padding
            replace(blob, 27, b"\x02"),  # noncanonical sign
            replace(blob, 28, b"\x01"),  # zero amplitude with nonzero exponent
            replace(blob, 38, struct.pack("<H", 4)),  # marginal width
            replace(blob, 42, struct.pack("<H", 1)),  # duplicate marginal wire
            replace(blob, 44, b"\x80"),  # outcome top padding
            replace(blob, 56, b"\x01"),  # zero probability with nonzero exponent
            replace(blob, len(blob) - 1, bytes([blob[-1] ^ 1])),  # checksum
        ]
        for i, item in enumerate(malformed):
            with self.subTest(i=i), self.assertRaises(ValueError):
                decode(item)

    def test_rehashed_forgery_is_not_numerical_verification(self):
        cert = fixture()
        forged = copy.deepcopy(cert)
        forged["state"]["global_phase"] ^= 1
        for claim in forged["amplitudes"]:
            claim["sign"] *= -1
        forged = decode(encode(seal(forged)))
        with self.assertRaises((ValueError, RuntimeError)):
            verify(forged, cert["request"])

    def test_rank_zero_and_rank_1000_with_all_wires_and_max_query_counts(self):
        cert = fixture()
        rank_zero = copy.deepcopy(cert)
        rank_zero["request"]["circuit"]["gates"] = []
        rank_zero["request"]["amplitude_queries"] = [0]
        rank_zero["request"]["probability_queries"] = [{"wires": [], "outcome": 0}]
        rank_zero["state"] = {"offset": 0, "columns": [], "linear": 0,
                              "rows": [], "global_phase": 0}
        rank_zero["amplitudes"] = [{"basis": 0, "sign": 1, "denominator_sqrt2_power": 0}]
        rank_zero["probabilities"] = [{"wires": [], "outcome": 0, "numerator": 1,
                                       "denominator_power_of_two": 0}]
        rank_zero = seal(rank_zero)
        self.assertEqual(decode(encode(rank_zero)), rank_zero)
        self.assertEqual(verify(rank_zero, rank_zero["request"])["status"], "VERIFIED")

        n = 1000
        wires = list(reversed(range(n)))
        outcomes = [(1 << 999) + i for i in range(32)]
        big = copy.deepcopy(cert)
        big["request"]["circuit"] = {"qubits": n, "initial_basis": 0,
                                    "gates": [["h", [i]] for i in range(n)]}
        big["request"]["amplitude_queries"] = outcomes
        big["request"]["probability_queries"] = [{"wires": wires, "outcome": x} for x in outcomes]
        big["state"] = {"offset": 0, "columns": [1 << i for i in range(n)],
                        "linear": 0, "rows": [0] * n, "global_phase": 0}
        big["amplitudes"] = [{"basis": x, "sign": 1, "denominator_sqrt2_power": n}
                             for x in outcomes]
        big["probabilities"] = [{"wires": wires, "outcome": x, "numerator": 1,
                                 "denominator_power_of_two": n} for x in outcomes]
        big = seal(big)
        binary = encode(big)
        self.assertLess(len(binary), 2**21)
        self.assertEqual(decode(binary), big)
        self.assertEqual(verify(big, big["request"])["status"], "VERIFIED")

    def test_quadratic_triangle_nonzero_and_padding(self):
        # |++> then CZ=H(second) CX(first,second) H(second).
        # The Phase 4 producer's affine coordinates are selected from the independent reference.
        from tools.clifford_affine import run
        from tools.clifford_research import make_certificate
        cert = fixture()
        gates = [["h", [0]], ["h", [1]], ["h", [1]], ["cx", [0, 1]], ["h", [1]]]
        circuit = {"qubits": 2, "initial_basis": 0, "gates": gates}
        state = run(2, gates)
        v1 = make_certificate(circuit, state, [0, 1, 2, 3], [])
        cert["request"].update(circuit=circuit, amplitude_queries=[0, 1, 2, 3],
                               probability_queries=[])
        cert.update(state=v1["state"], amplitudes=v1["amplitudes"], probabilities=[])
        cert = seal(cert)
        self.assertNotEqual(cert["state"]["rows"], [0, 0])
        blob = encode(cert)
        self.assertEqual(decode(blob), cert)
        triangle_position = 12 + 1 + 17 + 3 + 2
        self.assertEqual(blob[triangle_position], 1)
        with self.assertRaises(ValueError):
            decode(replace(blob, triangle_position, b"\x81"))


if __name__ == "__main__":
    unittest.main()
