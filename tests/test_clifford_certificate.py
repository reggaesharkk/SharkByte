"""Independent hand-derived and rehashed-forgery checker controls."""
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import clifford_certificate as checker


def seal(cert):
    cert.pop("record_sha256", None)
    cert["record_sha256"] = hashlib.sha256(checker.canonical(cert)).hexdigest()
    return cert


def bell():
    return seal({
        "schema": checker.SCHEMA,
        "circuit": {"qubits": 2, "initial_basis": 0,
                    "gates": [["h", [0]], ["cx", [0, 1]], ["z", [1]]]},
        "state": {"offset": 0, "columns": [3], "linear": 1, "rows": [0], "global_phase": 0},
        "amplitudes": [{"basis": 0, "sign": 1, "denominator_sqrt2_power": 1},
                       {"basis": 3, "sign": -1, "denominator_sqrt2_power": 1},
                       {"basis": 1, "sign": 0, "denominator_sqrt2_power": 0}],
        "probabilities": [{"wires": [1, 0], "outcome": 0,
                           "numerator": 1, "denominator_power_of_two": 1},
                          {"wires": [1, 0], "outcome": 2,
                           "numerator": 0, "denominator_power_of_two": 0}],
    })


class CompactChecker(unittest.TestCase):
    def test_known_signed_bell_and_external_request(self):
        cert = bell()
        expected = deepcopy(cert["circuit"])
        verdict = checker.verify(cert, expected)
        self.assertEqual(verdict["status"], "VERIFIED")
        self.assertEqual(verdict["rank"], 1)
        self.assertEqual(verdict["amplitudes"], 3)
        self.assertEqual(verdict["probabilities"], 2)
        self.assertFalse(verdict["authenticated"])
        expected["gates"].pop()
        with self.assertRaisesRegex(ValueError, "expected request"):
            checker.verify(cert, expected)

    def test_independent_hadamard_projection_witness_and_cross_term(self):
        cert = bell()
        cert["circuit"]["gates"] = [["h", [0]], ["h", [1]], ["cx", [0, 1]],
                                     ["z", [1]], ["h", [0]]]
        cert["state"] = {"offset": 0, "columns": [2], "linear": 1,
                         "rows": [0], "global_phase": 0}
        # The projected outcome of physical basis 2 is 1 when querying [1, 0].
        cert["amplitudes"][1]["basis"] = 2
        cert["probabilities"][1].update(outcome=1, numerator=1, denominator_power_of_two=1)
        seal(cert)
        checker.verify(cert, deepcopy(cert["circuit"]))
        cert["probabilities"][1]["wires"] = [0, 1]
        seal(cert)
        with self.assertRaisesRegex(ValueError, "probability claim"):
            checker.verify(cert, deepcopy(cert["circuit"]))

        graph = bell()
        graph["circuit"]["gates"] = [["h", [0]], ["cx", [0, 1]], ["h", [1]]]
        graph["state"] = {"offset": 0, "columns": [1, 2], "linear": 0,
                          "rows": [2, 0], "global_phase": 0}
        graph["amplitudes"] = [{"basis": i, "sign": -1 if i == 3 else 1,
                                "denominator_sqrt2_power": 2} for i in range(4)]
        graph["probabilities"] = [{"wires": [], "outcome": 0,
                                   "numerator": 1, "denominator_power_of_two": 0}]
        checker.verify(seal(graph), deepcopy(graph["circuit"]))

    def test_rehashed_changes_do_not_reproduce_the_claims(self):
        expected = bell()["circuit"]
        mutations = {
            "phase": lambda cert: cert["state"].update(global_phase=1),
            "column": lambda cert: cert["state"].update(columns=[1]),
            "amplitude sign": lambda cert: cert["amplitudes"][1].update(sign=1),
            "zero amplitude": lambda cert: cert["amplitudes"][2].update(sign=1),
            "wrong marginal": lambda cert: cert["probabilities"][0].update(denominator_power_of_two=2),
            "impossible marginal": lambda cert: cert["probabilities"][1].update(
                numerator=1, denominator_power_of_two=1),
        }
        for label, mutate in mutations.items():
            with self.subTest(forgery=label):
                cert = bell()
                mutate(cert)
                with self.assertRaises(ValueError):
                    checker.verify(seal(cert), expected)
        changed = bell()
        changed["amplitudes"][1]["sign"] = 1
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            checker.verify(changed, expected)

    def test_strict_bounds_and_types(self):
        expected = bell()["circuit"]
        mutations = {
            "extra key": lambda cert: cert.update(unknown=0),
            "n type": lambda cert: cert["circuit"].update(qubits=True),
            "basis type": lambda cert: cert["circuit"].update(initial_basis=0.0),
            "rank": lambda cert: cert["state"].update(columns=[1] * 3),
            "phase shape": lambda cert: cert["state"].update(rows=[1]),
            "phase type": lambda cert: cert["state"].update(global_phase=False),
            "amplitude count": lambda cert: cert.update(amplitudes=cert["amplitudes"] * 11),
            "probability count": lambda cert: cert.update(probabilities=cert["probabilities"] * 17),
            "zero canonical": lambda cert: cert["amplitudes"][2].update(denominator_sqrt2_power=2),
            "duplicate wires": lambda cert: cert["probabilities"][0].update(wires=[0, 0]),
            "wide outcome": lambda cert: cert["probabilities"][0].update(outcome=4),
            "unsupported gate": lambda cert: cert["circuit"]["gates"].append(["y", [0]]),
            "aliased CX": lambda cert: cert["circuit"]["gates"].append(["cx", [0, 0]]),
            "too many gates": lambda cert: cert["circuit"].update(gates=[["x", [0]]] * 4097),
            "too many H": lambda cert: cert["circuit"].update(gates=[["h", [0]]] * 1025),
        }
        for label, mutate in mutations.items():
            with self.subTest(malformed=label):
                cert = bell()
                mutate(cert)
                with self.assertRaises(ValueError):
                    checker.verify(seal(cert), expected)
        with patch.object(checker, "MAX_WORK", 1):
            with self.assertRaisesRegex(ValueError, "work limit"):
                checker.verify(bell(), expected)

    def test_canonical_file_refusals(self):
        cert = bell()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "certificate.json"
            encoded = checker.canonical(cert)
            path.write_bytes(encoded + b"\n")
            self.assertEqual(checker.load_certificate(path), cert)
            for label, raw in {
                "noncanonical": b" " + encoded,
                "duplicate": b'{"schema":0,"schema":1}',
                "float": b'{"f":1.0}',
                "exponent": b'{"f":1e4}',
                "JSON constant": b'{"f":NaN}',
                "truncated": encoded[:-1],
                "trailing JSON": encoded + b"{}",
                "integer too large": b'{"f":' + b"9" * 311 + b"}",
                "oversized input": b" " * (checker.MAX_BYTES + 1),
            }.items():
                with self.subTest(file=label):
                    path.write_bytes(raw)
                    with self.assertRaises(ValueError):
                        checker.load_certificate(path)
            if hasattr(os, "mkfifo"):
                nonfile = Path(directory) / "not-a-regular-file"
                os.mkfifo(nonfile)
                with self.assertRaisesRegex(ValueError, "regular file"):
                    checker.load_certificate(nonfile)
