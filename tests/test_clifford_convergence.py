"""Offline pinned-native proof generation checked independently as v3."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import unittest

from sharkbyte_alpha.quantum_exact import exact_state
from tools import benchmark_clifford_witness as archive
from tools import clifford_contract_v2 as contract
from tools import clifford_native as native
from tools import clifford_witness_binary as wire_v3
from tools import clifford_witness_v3 as witness
from tools.replay_clifford_witness_exact import circuits


# With the harness configured, every test uses the real Rust example. Ordinary
# offline project tests do not need a downloaded compiler or native executable.
KERNEL_ENV = "SHARKBYTE_PHASE7_NATIVE_KERNEL"
CORPUS_ENV = "SHARKBYTE_PHASE7_NATIVE_CORPUS"
REPORT_ENV = "SHARKBYTE_PHASE7_NATIVE_REPORT"
NATIVE_ERRORS = (ValueError, RuntimeError, OSError)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_request(n, gates, basis, amplitudes, marginals):
    return {"schema": contract.REQUEST_SCHEMA, "policy": contract.POLICY,
            "circuit": {"qubits": n, "initial_basis": basis, "gates": gates},
            "amplitude_queries": amplitudes, "probability_queries": marginals}


def mixed_request():
    return make_request(
        3, [["h", [0]], ["cx", [0, 1]], ["z", [1]],
            ["h", [1]], ["h", [1]], ["h", [2]]], 4,
        [7, 3, 4, 1, 0],
        [{"wires": [1, 0], "outcome": 1}, {"wires": [0, 1], "outcome": 0},
         {"wires": [1, 0], "outcome": 3}, {"wires": [], "outcome": 0}],
    )


def reseal(cert):
    unsigned = {key: value for key, value in cert.items() if key != "record_sha256"}
    cert["record_sha256"] = sha(witness.canonical(unsigned))
    return cert


def evenly(start, size, count):
    if not 1 <= count <= size:
        raise ValueError("invalid stratified test scope")
    return {start + (i * size) // count for i in range(count)}


def sample_indices():
    # All 2q empty and one-gate inputs, then independent regular strata for
    # two-gate 2q, three-gate 2q, and seeded mixed 3q controls.
    return (set(range(36)) | evenly(36, 256, 16) |
            evenly(292, 2048, 24) | evenly(2340, 64, 24))


@unittest.skipUnless(os.environ.get(KERNEL_ENV), "optional offline Rust example not provided")
class NativeWitnessConvergence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kernel = Path(os.environ[KERNEL_ENV]).resolve(strict=True)
        cls.pin = sha(cls.kernel.read_bytes())
        cls.archived_replay = None

    def build(self, request):
        return native.make_certificate(request, self.kernel, self.pin)

    def frames(self, payload):
        return subprocess.run([str(self.kernel)], input=payload, capture_output=True, timeout=25)

    def check(self, cert, request):
        verdict = witness.verify(cert, request)
        self.assertEqual(verdict["status"], "VERIFIED")
        self.assertEqual(verdict["request_sha256"], sha(witness.canonical(request)))
        self.assertEqual(verdict["record_sha256"], cert["record_sha256"])
        self.assertFalse(verdict["authenticated"])
        self.assertEqual([a["basis"] for a in cert["amplitudes"]], request["amplitude_queries"])
        self.assertEqual([{"wires": p["wires"], "outcome": p["outcome"]}
                          for p in cert["probabilities"]], request["probability_queries"])
        return verdict

    def cross_check_dense(self, cert, request):
        circuit = request["circuit"]
        nn, count_h = exact_state({"n": circuit["qubits"], "gates": circuit["gates"],
                                   "initial_basis": circuit["initial_basis"]})
        for item in cert["amplitudes"]:
            numerator = nn[item["basis"]]
            expected = (numerator > 0) - (numerator < 0)
            self.assertEqual(item["sign"], expected)
            if expected:
                self.assertEqual(numerator ** 2 << item["denominator_sqrt2_power"], 1 << count_h)
            else:
                self.assertEqual(item["denominator_sqrt2_power"], 0)
        for item in cert["probabilities"]:
            energy = sum(x ** 2 for basis, x in enumerate(nn)
                         if sum(((basis >> w) & 1) << j
                                for j, w in enumerate(item["wires"])) == item["outcome"])
            self.assertEqual(energy << item["denominator_power_of_two"],
                             item["numerator"] << count_h)

    def test_native_certificate_scw3_roundtrip_and_reordered_queries(self):
        request = mixed_request()
        profile = {}
        cert = native.make_certificate(request, self.kernel, self.pin, profile=profile)
        self.check(cert, request)
        self.assertEqual(profile["worker_sha256"], self.pin)
        self.assertEqual(profile["request_sha256"], sha(witness.canonical(request)))
        for metric in ("encode_ns", "pin_stage_ns", "worker_process_ns", "decode_seal_ns"):
            self.assertIs(type(profile[metric]), int)
            self.assertGreaterEqual(profile[metric], 0)
        self.assertEqual([a["sign"] for a in cert["amplitudes"]], [1, -1, -1, 0, 1])
        self.cross_check_dense(cert, request)
        self.check(wire_v3.decode(wire_v3.encode(cert)), request)
        reordered = deepcopy(request)
        reordered["amplitude_queries"].reverse()
        reordered["probability_queries"].reverse()
        new_cert = self.build(reordered)
        self.check(new_cert, reordered)
        self.cross_check_dense(new_cert, reordered)
        self.assertEqual(new_cert["amplitudes"], list(reversed(cert["amplitudes"])))
        self.assertEqual(new_cert["probabilities"], list(reversed(cert["probabilities"])))
        with self.assertRaises(NATIVE_ERRORS):
            witness.verify(new_cert, request)

    def test_real_process_and_host_refuse_bad_frames_or_wrong_pin(self):
        request = mixed_request()
        wrong_pin = ("0" if self.pin[0] != "0" else "1") + self.pin[1:]
        with self.assertRaises(NATIVE_ERRORS):
            native.make_certificate(request, self.kernel, wrong_pin)
        valid = native.encode_request(request)
        response = self.frames(valid)
        self.assertEqual(response.returncode, 0, response.stderr)
        self.check(native.decode_response(response.stdout, request), request)
        reordered = deepcopy(request)
        reordered["amplitude_queries"].reverse()
        with self.assertRaises(NATIVE_ERRORS):
            native.decode_response(response.stdout, reordered)
        for label, raw in {
            "empty": b"",
            "wrong magic": b"SCB2" + valid[4:],
            "wrong version": b"SCW3" + valid[4:],
            "truncated header": valid[:7],
            "truncated body": valid[:-1],
            "zero qubits": valid[:36] + b"\x00\x00" + valid[38:],
            "invalid gate count": valid[:38] + struct.pack("<H", 65535) + valid[40:],
            "nonzero input padding": valid[:44] + b"\x80" + valid[45:],
            "trailing input": valid + b"x",
        }.items():
            with self.subTest(bad_native_request=label):
                result = self.frames(raw)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")
        flipped_digest = response.stdout[:4] + bytes([response.stdout[4] ^ 1]) + response.stdout[5:]
        for label, raw in {
            "empty": b"",
            "wrong magic": b"SCW3" + response.stdout[4:],
            "forged request binding": flipped_digest,
            "truncated byte count": response.stdout[:18],
            "invalid response rank": response.stdout[:36] + b"\xff\xff" + response.stdout[38:],
            "invalid response phase": response.stdout[:38] + b"\x02" + response.stdout[39:],
            "nonzero response padding": response.stdout[:39] + b"\x80" + response.stdout[40:],
            "truncated frame": response.stdout[:-1],
            "trailing frame byte": response.stdout + b"x",
            "overlarge": b"\x00" * (2 * 1024 * 1024 + 1),
        }.items():
            with self.subTest(bad_response=label):
                with self.assertRaises(NATIVE_ERRORS):
                    native.decode_response(raw, request)

    def test_resealed_native_certificate_is_not_a_proof_or_attestation(self):
        request = mixed_request()
        good = self.build(request)
        self.check(good, request)
        for label, mutate in {
            "incorrect physical phase": lambda c: c["state"].update(global_phase=1 ^ c["state"]["global_phase"]),
            "incorrect signed amplitude": lambda c: c["amplitudes"][1].update(sign=1),
            "incorrect null separator": lambda c: c["amplitude_witnesses"].__setitem__(3, [0, 0]),
            "incorrect growth witness": lambda c: c["hadamards"].__setitem__(0, [0, 0]),
            "false projected basis dual": lambda c: c["projections"][0][1].__setitem__(0, 0),
        }.items():
            with self.subTest(forgery=label):
                forged = deepcopy(good)
                mutate(forged)
                reseal(forged)
                # Some bad equations are well-formed wire payloads. Checking
                # serialization integrity does not suffice for acceptance.
                self.assertEqual(wire_v3.decode(wire_v3.encode(forged)), forged)
                with self.assertRaises(NATIVE_ERRORS):
                    witness.verify(forged, request)

    @unittest.skipUnless(os.environ.get(CORPUS_ENV), "optional native corpus replay")
    def test_pinned_public_19_pass_and_2_refusal_archive(self):
        cases, archive_sha = archive.read_archive(archive.helpers())
        statuses = {"PASS": 0, "EXPECTED_RESOURCE_REFUSAL": 0}
        for (name, n, size), request, expected in cases:
            with self.subTest(family=name, qubits=n, length=size):
                status = expected["status"]
                if status == "EXPECTED_RESOURCE_REFUSAL":
                    with self.assertRaises(NATIVE_ERRORS) as caught:
                        self.check(self.build(request), request)
                    diagnostic = str(caught.exception)
                    if "exited with status" in diagnostic:
                        # The pinned producer adapter deliberately discards
                        # worker stderr. Inspect this trusted test binary in
                        # a separate process only to classify the refusal.
                        raw = self.frames(native.encode_request(request))
                        self.assertNotEqual(raw.returncode, 0)
                        self.assertEqual(raw.stdout, b"")
                        diagnostic = raw.stderr.decode("utf-8", errors="replace")
                    self.assertRegex(diagnostic, "(?i)work|budget|limit|width|qubits|resource")
                else:
                    cert = self.build(request)
                    verdict = self.check(cert, request)
                    archive.assert_claim_values(cert, verdict, request, expected)
                statuses[status] += 1
        self.assertEqual(statuses, {"PASS": 19, "EXPECTED_RESOURCE_REFUSAL": 2})
        type(self).archived_replay = {"archive_sha256": archive_sha, "statuses": statuses}
        print("native pinned archive:", statuses)

    @unittest.skipUnless(os.environ.get(CORPUS_ENV), "optional native corpus replay")
    def test_seed_pinned_stratified_exact_corpus_or_full_opt_in(self):
        selected = sample_indices()
        full = os.environ[CORPUS_ENV] == "full"
        observed = signed_amplitudes = marginal_probabilities = 0
        fingerprint = hashlib.sha256()
        for index, (n, circuit, basis) in enumerate(circuits()):
            if not full and index not in selected:
                continue
            marginals = [{"wires": wires, "outcome": outcome}
                         for wires in ([], [0], [n - 1], [0, n - 1], [n - 1, 0])
                         for outcome in range(1 << len(wires))]
            request = make_request(n, circuit, basis, list(range(1 << n)), marginals)
            fingerprint.update(witness.canonical(request) + b"\n")
            with self.subTest(corpus_case=index):
                cert = self.build(request)
                self.check(cert, request)
                self.cross_check_dense(cert, request)
                observed += 1
                signed_amplitudes += len(cert["amplitudes"])
                marginal_probabilities += len(cert["probabilities"])
        self.assertEqual(observed, 2404 if full else 100)
        pinned = ("7334e31e62eda111a1fbb64d59e49d2237ee2a1d1680edf3df102462311b2838"
                  if full else "ea8bf7f3bdffdde3e18c869fd45bed18d220a3d1d09d851fcd8a5a59857db45e")
        self.assertEqual(fingerprint.hexdigest(), pinned)
        output = os.environ.get(REPORT_ENV)
        if output:
            report = {
                "schema": "sharkbyte-offline-native-convergence-test/v1",
                "scope": "full-exact" if full else "stratified-exact",
                "platform": {"system": platform.system(), "machine": platform.machine()},
                "python_version": platform.python_version(),
                "python_optimization": sys.flags.optimize,
                "worker_sha256": self.pin,
                "request_stream_sha256": pinned,
                "circuits": observed,
                "signed_amplitudes": signed_amplitudes,
                "marginal_probabilities": marginal_probabilities,
                "archive": self.archived_replay,
                "authenticated": False,
            }
            with Path(output).open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(report, sort_keys=True, indent=2) + "\n")
        print(f"native exact convergence: {observed} circuits; request stream {pinned}")
