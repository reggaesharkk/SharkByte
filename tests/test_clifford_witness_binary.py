"""Layer-local framing tests. Other tests drive the real v3 validator/replay."""

import unittest
from unittest.mock import patch

from tools import clifford_witness_binary as codec


def fixture():
    # The structural validator is patched only by these framing-layer tests.
    return {
        "schema": codec.SCHEMA,
        "request": {"circuit": {"gates": [["x", [0]]], "qubits": 1}},
        "state": {"rows": [1 << 999], "columns": [128], "offset": 0},
        "amplitudes": [[0, -1], [127, 1]],
        "probabilities": [],
        "hadamards": [],
        "amplitude_witnesses": [[1, 256]],
        "projections": [],
        "probability_witnesses": [],
        "record_sha256": "0" * 64,
    }


class WitnessBinaryFramingTests(unittest.TestCase):
    def setUp(self):
        self.framing = patch.object(codec, "_validate")
        self.validator = self.framing.start()
        self.addCleanup(self.framing.stop)

    def test_roundtrip_insertion_order_independence_and_validator(self):
        certificate = fixture()
        expected = codec.encode(certificate)
        self.assertTrue(expected.startswith(b"SCW3\x84\x0a"))
        self.assertEqual(codec.encode(dict(reversed(list(certificate.items())))), expected)
        self.assertEqual(codec.decode(expected), certificate)
        self.assertEqual(codec.encode(codec.decode(expected)), expected)
        self.assertEqual(self.validator.call_count, 5)

    def test_truncation_at_every_boundary_and_bad_envelope(self):
        blob = codec.encode(fixture())
        self.validator.reset_mock()
        for i in range(len(blob)):
            with self.subTest(offset=i), self.assertRaises(ValueError):
                codec.decode(blob[:i])
        for malformed in (b"SCW2" + blob[4:], blob + b"\x00", bytearray(blob),
                          b"\x00" * (codec.MAX_CERTIFICATE_BYTES + 1)):
            with self.assertRaises(ValueError):
                codec.decode(malformed)
        self.validator.assert_not_called()

    def test_bad_tags_lengths_integers_ascii_and_map_keys(self):
        magic = codec.MAGIC
        payloads = (
            b"\xff",                       # reserved tag
            b"\x84\x8a\x00",             # overlong count 10
            b"\x83\x80\x80\x01",         # third byte never valid
            b"\x83\x81\x20",             # declared 4097
            b"\x84\x41",                 # map count >64
            b"\x80\x00",                 # empty integer
            b"\x80\x01\x7f",             # uint literal instead of inline
            b"\x80\x02\x80\x00",         # padded little-endian uint
            b"\x80\x7e" + b"\xff" * 126,  # >1000 bits
            b"\x82\x01\xff",             # non-ASCII text
            b"\x84\x02\x01b\x00\x01a\x00",  # descending keys
            b"\x84\x02\x01a\x00\x01a\x00",  # repeated keys
        )
        self.validator.reset_mock()
        for payload in payloads:
            with self.subTest(payload=payload[:8]), self.assertRaises(ValueError):
                codec.decode(magic + payload)
        self.validator.assert_not_called()

    def test_reject_python_type_cycle_and_nesting(self):
        invalid_values = [True, None, -2, 1 << 1000, "é", "a" * 257,
                          [0] * 4097, {f"key{i}": 0 for i in range(65)}]
        cyclic = []
        cyclic.append(cyclic)
        invalid_values.append(cyclic)
        for value in invalid_values:
            certificate = fixture()
            certificate["hadamards"] = value
            with self.assertRaises(ValueError):
                codec.encode(certificate)
        self.validator.assert_not_called()
        with self.assertRaises(ValueError):
            codec.decode(codec.MAGIC + b"\x83\x01" * (codec.MAX_DEPTH + 2) + b"\x00")

    def test_node_and_output_budgets_during_traversal(self):
        original = fixture()
        wire = codec.encode(original)
        with patch.object(codec, "MAX_NODES", 15):
            with self.assertRaises(ValueError):
                codec.encode(original)
            with self.assertRaises(ValueError):
                codec.decode(wire)
        with patch.object(codec, "MAX_CERTIFICATE_BYTES", len(wire) - 1):
            with self.assertRaises(ValueError):
                codec.encode(original)
            with self.assertRaises(ValueError):
                codec.decode(wire)

    def test_real_validator_failure_is_not_swallowed(self):
        certificate = fixture()
        wire = codec.encode(certificate)
        self.validator.side_effect = ValueError("digest mismatch")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            codec.encode(certificate)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            codec.decode(wire)


if __name__ == "__main__":
    unittest.main()
