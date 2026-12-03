"""Adversarial request/claim binding and a preserved v1 replay control."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from tools import clifford_certificate as v1
from tools import clifford_contract_v2 as v2


REQUEST_SCHEMA = "sharkbyte-offline-clifford-request/v2"
CERTIFICATE_SCHEMA = "sharkbyte-offline-clifford-certificate/v2"
POLICY = "sharkbyte-clifford-offline-bounded/v1"


def bell_request():
    return {
        "schema": REQUEST_SCHEMA,
        "policy": POLICY,
        "circuit": {"qubits": 2, "initial_basis": 0,
                    "gates": [["h", [0]], ["cx", [0, 1]], ["z", [1]]]},
        "amplitude_queries": [0, 3],
        # Distinct order of physical wires is a distinct query, even for
        # these two marginals with equal numerical values.
        "probability_queries": [{"wires": [1, 0], "outcome": 0},
                                {"wires": [0, 1], "outcome": 0}],
    }


def reseal(cert):
    cert.pop("record_sha256", None)
    cert["record_sha256"] = hashlib.sha256(v2.canonical(cert)).hexdigest()
    return cert


class QueryBoundClifford(unittest.TestCase):
    def setUp(self):
        self.expected = bell_request()
        self.certificate = v2.build_certificate(deepcopy(self.expected))

    def check(self, cert=None, request=None):
        return v2.verify(self.certificate if cert is None else cert,
                         self.expected if request is None else request)

    def test_ordered_contract_and_equal_values_with_distinct_identities(self):
        self.assertEqual(self.certificate["schema"], CERTIFICATE_SCHEMA)
        self.assertEqual(self.certificate["request"], self.expected)
        self.assertEqual([x["basis"] for x in self.certificate["amplitudes"]], [0, 3])
        self.assertEqual([x["sign"] for x in self.certificate["amplitudes"]], [1, -1])
        probabilities = self.certificate["probabilities"]
        self.assertEqual([x["wires"] for x in probabilities], [[1, 0], [0, 1]])
        self.assertEqual([x["outcome"] for x in probabilities], [0, 0])
        self.assertTrue(all(x["numerator"] == x["denominator_power_of_two"] == 1
                            for x in probabilities))
        result = self.check()
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["request_sha256"],
                         hashlib.sha256(v2.canonical(self.expected)).hexdigest())
        self.assertEqual(result["record_sha256"], self.certificate["record_sha256"])
        with self.assertRaises((ValueError, RuntimeError)):
            v2.verify(self.certificate, None)
        v2.validate_request(self.expected)
        v2.validate_certificate(self.certificate)

    def test_rehashed_claim_omission_addition_reordering_and_aliasing(self):
        def substitute_amplitude(cert):
            cert["amplitudes"][0] = {"basis": 1, "sign": 0, "denominator_sqrt2_power": 0}

        def substitute_marginal(cert):
            cert["probabilities"][0] = {"wires": [1, 0], "outcome": 2,
                                         "numerator": 0, "denominator_power_of_two": 0}

        controls = {
            "missing amplitude list": lambda c: c.pop("amplitudes"),
            "omitted amplitude": lambda c: c["amplitudes"].pop(),
            "additional true amplitude": lambda c: c["amplitudes"].append(
                {"basis": 1, "sign": 0, "denominator_sqrt2_power": 0}),
            "substituted true amplitude": substitute_amplitude,
            "reordered amplitudes": lambda c: c["amplitudes"].reverse(),
            "repeated amplitude": lambda c: c["amplitudes"].__setitem__(
                1, deepcopy(c["amplitudes"][0])),
            "omitted probability": lambda c: c["probabilities"].pop(),
            "additional true probability": lambda c: c["probabilities"].append(
                {"wires": [], "outcome": 0, "numerator": 1, "denominator_power_of_two": 0}),
            "substituted true probability": substitute_marginal,
            "reordered equal probabilities": lambda c: c["probabilities"].reverse(),
            "repeated probability": lambda c: c["probabilities"].__setitem__(
                1, deepcopy(c["probabilities"][0])),
            "changed wire ordering": lambda c: c["probabilities"][0]["wires"].reverse(),
        }
        for name, mutate in controls.items():
            with self.subTest(forgery=name):
                modified = deepcopy(self.certificate)
                mutate(modified)
                reseal(modified)
                with self.assertRaises((ValueError, RuntimeError)):
                    v2.validate_certificate(modified)
                with self.assertRaises((ValueError, RuntimeError)):
                    self.check(modified)

    def test_self_consistent_rebuilt_certificates_do_not_change_external_request(self):
        mutations = {
            "amplitude omission": lambda r: r["amplitude_queries"].pop(),
            "amplitude addition": lambda r: r["amplitude_queries"].append(1),
            "amplitude substitution": lambda r: r["amplitude_queries"].__setitem__(0, 1),
            "amplitude reordering": lambda r: r["amplitude_queries"].reverse(),
            "probability omission": lambda r: r["probability_queries"].pop(),
            "probability addition": lambda r: r["probability_queries"].append(
                {"wires": [], "outcome": 0}),
            "probability substitution": lambda r: r["probability_queries"][0].update(outcome=2),
            "probability reordering": lambda r: r["probability_queries"].reverse(),
            "changed signed circuit": lambda r: r["circuit"]["gates"].pop(),
        }
        for name, mutate in mutations.items():
            with self.subTest(forgery=name):
                request = deepcopy(self.expected)
                mutate(request)
                other = v2.build_certificate(request)
                self.assertIsInstance(self.check(other, request), dict)
                with self.assertRaises((ValueError, RuntimeError)):
                    self.check(other)

    def test_rehashed_wrong_values_are_not_rescued_by_correct_identities(self):
        edits = (
            lambda c: c["amplitudes"][1].update(sign=1),
            lambda c: c["probabilities"][0].update(denominator_power_of_two=2),
            lambda c: c["state"].update(global_phase=1),
        )
        for i, edit in enumerate(edits):
            with self.subTest(forgery=i):
                cert = deepcopy(self.certificate)
                edit(cert)
                reseal(cert)
                self.assertEqual(v2.validate_certificate(cert), self.expected)
                with self.assertRaises((ValueError, RuntimeError)):
                    self.check(cert)

    def test_duplicate_request_queries_and_unknown_versions_or_policy(self):
        edits = {
            "duplicate amplitude": lambda r: r["amplitude_queries"].append(0),
            "duplicate probability": lambda r: r["probability_queries"].append(
                deepcopy(r["probability_queries"][0])),
            "duplicate wire": lambda r: r["probability_queries"][0].update(wires=[0, 0]),
            "unknown policy": lambda r: r.update(policy="sharkbyte-clifford-offline-bounded/v2"),
            "wrong request version": lambda r: r.update(
                schema="sharkbyte-offline-clifford-request/v1"),
            "extra request key": lambda r: r.update(ignored=True),
            "native mutation": lambda r: r["circuit"]["gates"].append(["t", [0]]),
        }
        for name, edit in edits.items():
            with self.subTest(request=name):
                bad = deepcopy(self.expected)
                edit(bad)
                with self.assertRaises((ValueError, RuntimeError)):
                    v2.validate_request(bad)
                with self.assertRaises((ValueError, RuntimeError)):
                    v2.build_certificate(bad)
                with self.assertRaises((ValueError, RuntimeError)):
                    self.check(request=bad)
        altered_version = deepcopy(self.certificate)
        altered_version["schema"] = v1.SCHEMA
        with self.assertRaises((ValueError, RuntimeError)):
            self.check(reseal(altered_version))

    def test_no_integer_bool_alias_in_request_claims_or_state(self):
        request_edits = (
            lambda r: r["circuit"].update(initial_basis=False),
            lambda r: r["circuit"]["gates"][0][1].__setitem__(0, False),
            lambda r: r["amplitude_queries"].__setitem__(0, False),
            lambda r: r["probability_queries"][0].update(wires=[True, False]),
            lambda r: r["probability_queries"][0].update(outcome=False),
        )
        for i, edit in enumerate(request_edits):
            with self.subTest(request_alias=i):
                bad = deepcopy(self.expected)
                edit(bad)
                self.assertEqual(bad, self.expected, "control is not a Python equality alias")
                with self.assertRaises((ValueError, RuntimeError)):
                    self.check(request=bad)
                altered = deepcopy(self.certificate)
                altered["request"] = bad
                with self.assertRaises((ValueError, RuntimeError)):
                    self.check(reseal(altered))
        cert_edits = (
            lambda c: c["amplitudes"][0].update(basis=False),
            lambda c: c["amplitudes"][0].update(sign=True),
            lambda c: c["amplitudes"][0].update(denominator_sqrt2_power=True),
            lambda c: c["probabilities"][0].update(outcome=False),
            lambda c: c["probabilities"][0].update(numerator=True),
            lambda c: c["probabilities"][0].update(denominator_power_of_two=True),
            lambda c: c["state"].update(offset=False),
            lambda c: c["state"].update(global_phase=False),
        )
        for i, edit in enumerate(cert_edits):
            with self.subTest(certificate_alias=i):
                cert = deepcopy(self.certificate)
                edit(cert)
                with self.assertRaises((ValueError, RuntimeError)):
                    self.check(reseal(cert))

    def test_empty_and_inclusive_query_caps(self):
        empty = deepcopy(self.expected)
        empty.update(amplitude_queries=[], probability_queries=[])
        self.assertIsInstance(self.check(v2.build_certificate(empty), empty), dict)
        good = deepcopy(self.expected)
        good["circuit"] = {"qubits": 6, "initial_basis": 0, "gates": []}
        good["amplitude_queries"] = list(range(32))
        good["probability_queries"] = [{"wires": list(range(6)), "outcome": i}
                                       for i in range(32)]
        self.assertIsInstance(self.check(v2.build_certificate(good), good), dict)
        for key, value in (
            ("amplitude_queries", 32),
            ("probability_queries", {"wires": list(range(6)), "outcome": 32}),
        ):
            with self.subTest(limit=key):
                bad = deepcopy(good)
                bad[key].append(value)
                with self.assertRaises((ValueError, RuntimeError)):
                    v2.build_certificate(bad)

    def test_canonical_io_and_no_v1_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_bytes(v2.canonical(self.expected) + b"\n")
            self.assertEqual(self.expected, v2.load_request(path))
            path.write_bytes(v2.canonical(self.certificate) + b"\n")
            self.assertEqual(self.certificate, v2.load_certificate(path))
            for loader in (v2.load_request, v2.load_certificate):
                with self.subTest(loader=loader.__name__):
                    path.write_bytes(b'{"schema":0,"schema":1}')
                    with self.assertRaises((ValueError, RuntimeError)):
                        loader(path)
            for raw in (b" " + v2.canonical(self.certificate),
                        v2.canonical(self.certificate) + b"{}",
                        b" " * (2 * 1024 * 1024 + 1)):
                path.write_bytes(raw)
                with self.assertRaises((ValueError, RuntimeError)):
                    v2.load_certificate(path)

        old_root = (Path(__file__).resolve().parents[1] / "evidence" / "rust-quantum-phase4")
        old_cert = old_root / "example-1000q-ghz-certificate.json"
        old_request = old_root / "example-1000q-ghz-request.json"
        historical = v1.load_certificate(old_cert)
        expected_v1 = json.loads(old_request.read_text(encoding="ascii"))
        self.assertEqual(v1.verify(historical, expected_v1)["status"], "VERIFIED")
        with self.assertRaises((ValueError, RuntimeError)):
            self.check(historical)
        with self.assertRaises((ValueError, RuntimeError)):
            v1.verify(self.certificate, self.expected["circuit"])


    def test_cli_requires_external_requested_order(self):
        def call(*args):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                status = v2.main([str(item) for item in args])
            return status, out.getvalue(), err.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            request = root / "request.json"
            output = root / "cert.json"
            request.write_bytes(v2.canonical(self.expected) + b"\n")
            status, stdout, stderr = call("produce", request, "--output", output)
            self.assertEqual(status, 0, stderr)
            self.assertEqual(stdout, "")
            status, stdout, stderr = call("verify", request, output)
            self.assertEqual(status, 0, stderr)
            self.assertEqual(json.loads(stdout)["status"], "VERIFIED")
            edited = deepcopy(self.expected)
            edited["probability_queries"].reverse()
            request.write_bytes(v2.canonical(edited) + b"\n")
            status, stdout, stderr = call("verify", request, output)
            self.assertNotEqual(status, 0)
            self.assertEqual(stdout, "")
            self.assertIn("external v2 request", stderr)
