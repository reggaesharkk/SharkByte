"""Witness replay, request binding, and preserved v2 archive controls."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import clifford_binary_v2 as binary_v2
from tools import clifford_certificate as certificate_v1
from tools import clifford_contract_v2 as contract_v2
from tools import clifford_witness_binary as binary
from tools import clifford_witness_linear as linear
from tools import clifford_witness_producer as producer
from tools import clifford_witness_v3 as witness


ROOT = Path(__file__).resolve().parents[1]


def request():
    # The H(1) pair first expands the Bell support, then contracts it.
    # H(2) makes physical column 2 independent, but it projects to zero
    # on either ordering of [0, 1].
    return {
        "schema": contract_v2.REQUEST_SCHEMA,
        "policy": contract_v2.POLICY,
        "circuit": {
            "qubits": 3,
            "initial_basis": 0,
            "gates": [["h", [0]], ["cx", [0, 1]], ["z", [1]],
                      ["h", [1]], ["h", [1]], ["h", [2]]],
        },
        "amplitude_queries": [0, 3, 1, 4],
        "probability_queries": [
            {"wires": [0, 1], "outcome": 0},
            {"wires": [0, 1], "outcome": 1},
            {"wires": [1, 0], "outcome": 3},
            {"wires": [], "outcome": 0},
        ],
    }


def reseal(cert):
    cert.pop("record_sha256", None)
    cert["record_sha256"] = hashlib.sha256(witness.canonical(cert)).hexdigest()
    return cert


class WitnessVerification(unittest.TestCase):
    def setUp(self):
        self.expected = request()
        self.cert = witness.build_certificate(deepcopy(self.expected))

    def check(self, cert=None, expected=None):
        return witness.verify(self.cert if cert is None else cert,
                              self.expected if expected is None else expected)

    def refuse(self, edit):
        changed = deepcopy(self.cert)
        edit(changed)
        with self.assertRaises((ValueError, RuntimeError)):
            self.check(reseal(changed))

    def test_hand_derived_bell_phase_and_ordered_marginals(self):
        verdict = self.check()
        self.assertEqual(verdict["status"], "VERIFIED")
        self.assertEqual(verdict["request_sha256"],
                         hashlib.sha256(witness.canonical(self.expected)).hexdigest())
        self.assertEqual(verdict["record_sha256"], self.cert["record_sha256"])
        self.assertFalse(verdict["authenticated"])
        self.assertEqual(self.cert["request"], self.expected)
        self.assertEqual([entry[0] for entry in self.cert["hadamards"]], [0, 0, 1, 0])
        self.assertEqual([entry[0] for entry in self.cert["amplitude_witnesses"]],
                         [1, 1, 0, 1])
        self.assertEqual([entry[0] for entry in self.cert["probability_witnesses"]],
                         [1, 0, 1, 1])
        self.assertEqual(len(self.cert["projections"]), 2)
        self.assertEqual(
            [(item["sign"], item["denominator_sqrt2_power"]) for item in self.cert["amplitudes"]],
            [(1, 2), (-1, 2), (0, 0), (1, 2)],
        )
        self.assertEqual(
            [(item["numerator"], item["denominator_power_of_two"])
             for item in self.cert["probabilities"]],
            [(1, 1), (0, 0), (1, 1), (1, 0)],
        )
        old = contract_v2.build_certificate(self.expected)
        for key in ("state", "amplitudes", "probabilities"):
            self.assertEqual(old[key], self.cert[key], key)

    def test_fresh_seal_does_not_authorize_false_transitions(self):
        controls = {
            "missing Hadamard": lambda c: c["hadamards"].pop(),
            "additional Hadamard": lambda c: c["hadamards"].append([1, 0]),
            "reordered contraction": lambda c: c["hadamards"].__setitem__(
                slice(1, 3), list(reversed(c["hadamards"][1:3]))),
            "forged zero-vector contraction": lambda c: c["hadamards"].__setitem__(2, [1, 0]),
            "forged expansion separator": lambda c: c["hadamards"].__setitem__(1, [0, 4]),
            "zero separator": lambda c: c["hadamards"].__setitem__(0, [0, 0]),
            "boolean kind": lambda c: c["hadamards"][0].__setitem__(0, False),
            "unknown kind": lambda c: c["hadamards"][0].__setitem__(0, 2),
            "extra witness member": lambda c: c["hadamards"][0].append(0),
            "global phase": lambda c: c["state"].update(global_phase=1),
            "wrong support column": lambda c: c["state"]["columns"].__setitem__(0, 1),
        }
        for name, edit in controls.items():
            with self.subTest(fault=name):
                self.refuse(edit)

    def test_projection_rank_proofs_cannot_be_forged_or_omitted(self):
        basis, dual, rest = self.cert["projections"][0]
        self.assertEqual(len(basis), 1)
        self.assertEqual(len(dual), 1)
        self.assertEqual(len(rest), 1)
        controls = {
            "missing proof": lambda c: c["projections"].pop(),
            "additional proof": lambda c: c["projections"].append(
                deepcopy(c["projections"][0])),
            "reordered proof groups": lambda c: c["projections"].reverse(),
            "wrong basis index": lambda c: c["projections"][0][0].__setitem__(0, 1),
            "wrong dual pairing": lambda c: c["projections"][0][1].__setitem__(0, 3),
            "wrong dependent column": lambda c: c["projections"][0][2].__setitem__(0, 1),
            "empty dual proof": lambda c: c["projections"][0][1].clear(),
            "wrong probability rank": lambda c: c["probabilities"][0].update(
                denominator_power_of_two=2),
        }
        for name, edit in controls.items():
            with self.subTest(fault=name):
                self.refuse(edit)

    def test_signed_and_absent_claims_require_valid_coordinates_or_separators(self):
        controls = {
            "incorrect phase sign": lambda c: c["amplitudes"][1].update(sign=1),
            "incorrect denominator": lambda c: c["amplitudes"][1].update(
                denominator_sqrt2_power=1),
            "missing amplitude proof": lambda c: c["amplitude_witnesses"].pop(),
            "coordinate reaches other basis": lambda c: c["amplitude_witnesses"].__setitem__(1, [1, 0]),
            "false support membership": lambda c: c["amplitude_witnesses"].__setitem__(2, [1, 0]),
            "invalid support separator": lambda c: c["amplitude_witnesses"].__setitem__(2, [0, 4]),
            "wrong projected coordinate": lambda c: c["probability_witnesses"].__setitem__(0, [1, 1]),
            "invalid projected separator": lambda c: c["probability_witnesses"].__setitem__(1, [0, 0]),
            "missing probability proof": lambda c: c["probability_witnesses"].pop(),
            "unrequested but true amplitude": lambda c: c["amplitudes"].append(
                {"basis": 7, "sign": -1, "denominator_sqrt2_power": 2}),
        }
        for name, edit in controls.items():
            with self.subTest(fault=name):
                self.refuse(edit)

    def test_external_contract_order_and_valid_alternative_witness(self):
        # At the first H the support rank is zero and these two different
        # physical linear forms both separate the old support from e_0.
        alternate = deepcopy(self.cert)
        initial = alternate["hadamards"][0][1]
        alternate["hadamards"][0] = [0, initial ^ 4]
        self.assertNotEqual(alternate["hadamards"][0], self.cert["hadamards"][0])
        self.assertIsInstance(self.check(reseal(alternate)), dict)
        reordered = deepcopy(self.expected)
        reordered["probability_queries"].reverse()
        with self.assertRaises((ValueError, RuntimeError)):
            self.check(expected=reordered)
        valid_for_other = witness.build_certificate(reordered)
        self.assertIsInstance(self.check(valid_for_other, reordered), dict)
        with self.assertRaises((ValueError, RuntimeError)):
            self.check(valid_for_other)
        with self.assertRaises((ValueError, RuntimeError)):
            witness.verify(self.cert, None)

    def test_binary_and_json_framing_preserve_the_witness_and_seal(self):
        payload = binary.encode(self.cert)
        self.assertEqual(binary.decode(payload), self.cert)
        self.assertEqual(binary.encode(binary.decode(payload)), payload)
        self.assertIsInstance(self.check(binary.decode(payload)), dict)
        compact = witness.canonical(self.cert)
        self.assertEqual(witness.parse_certificate(compact), self.cert)
        self.assertEqual(witness.parse_certificate(compact + b"\n"), self.cert)
        for broken in (b" " + compact, compact + b"\n\n", compact[:-1],
                       b'{"request":0,"request":1}', compact + b"{}"):
            with self.assertRaises((ValueError, RuntimeError)):
                witness.parse_certificate(broken)
        for broken in (b"BAD!" + payload[4:], payload + b"x", payload[:-1], payload[:8], b""):
            with self.assertRaises((ValueError, RuntimeError)):
                binary.decode(broken)

    def test_witness_checker_cannot_call_generation_or_factorization(self):
        sentinel = AssertionError("a verification path tried to factor instead of check")
        with patch.object(certificate_v1, "_Span", side_effect=sentinel), \
             patch.object(linear, "make_span", side_effect=sentinel), \
             patch.object(linear, "make_projection", side_effect=sentinel), \
             patch.object(producer, "produce", side_effect=sentinel):
            self.assertEqual(self.check()["status"], "VERIFIED")
        with patch.object(certificate_v1, "MAX_WORK", 1):
            with self.assertRaisesRegex(ValueError, "work limit"):
                self.check()

    def test_binary_integrity_is_not_mathematical_acceptance(self):
        forged = deepcopy(self.cert)
        forged["amplitudes"][1]["sign"] = 1
        framed = binary.encode(reseal(forged))
        self.assertEqual(binary.decode(framed), forged)
        with self.assertRaises((ValueError, RuntimeError)):
            self.check(binary.decode(framed))

    def test_offline_cli_requires_an_external_request_in_both_formats(self):
        def call(*args):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                status = witness.main([str(value) for value in args])
            return status, out.getvalue(), err.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.json"
            external = root / "mismatched.json"
            source.write_bytes(witness.canonical(self.expected) + b"\n")
            other = deepcopy(self.expected)
            other["amplitude_queries"].reverse()
            external.write_bytes(witness.canonical(other) + b"\n")
            for mode in ("json", "binary"):
                cert = root / ("record." + mode)
                status, text, error = call("produce", source, "--format", mode, "--output", cert)
                self.assertEqual(status, 0, error)
                self.assertEqual(text, "")
                status, text, error = call("verify", source, cert, "--format", mode)
                self.assertEqual(status, 0, error)
                self.assertEqual(json.loads(text)["status"], "VERIFIED")
                status, text, error = call("verify", external, cert, "--format", mode)
                self.assertNotEqual(status, 0)
                self.assertEqual(text, "")
                self.assertIn("external ordered request", error)

    def test_archived_v2_scb2_remains_independent(self):
        archived = ROOT / "evidence" / "rust-quantum-phase5"
        payload = (archived / "example-certificate.scb2").read_bytes()
        expected = json.loads((archived / "example-request.json").read_bytes())
        old = binary_v2.decode(payload)
        self.assertEqual(binary_v2.encode(old), payload)
        self.assertEqual(contract_v2.verify(old, expected)["status"], "VERIFIED")
        with self.assertRaises((ValueError, RuntimeError)):
            witness.verify(old, expected)
        with self.assertRaises((ValueError, RuntimeError)):
            binary.decode(payload)
        with self.assertRaises((ValueError, RuntimeError)):
            binary_v2.decode(binary.encode(self.cert))
