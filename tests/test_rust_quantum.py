"""Bridge failure handling; these checks do not require a Rust toolchain."""
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sharkbyte_alpha import quantum, rust_quantum


class RustBridge(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.worker = Path(directory.name) / "sharkbyte-quantum-worker"
        self.worker.touch()
        self.circuit = quantum.parse("qubits 1; x 0; shots 5; measure_all;")

    def test_valid_worker_response(self):
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 0, struct.pack("<2d", 0, 1), b"")) as runner:
            result = rust_quantum.evaluate(self.circuit, self.worker)
        self.assertEqual(result["counts"], {"0": 0, "1": 5})
        self.assertEqual(runner.call_args.kwargs["input"], b"SBQ1\x01x\x00\x00")
        self.assertEqual(runner.call_args.kwargs["timeout"], 5)

    def test_invalid_worker_responses_are_refused(self):
        cases = (
            (1, b"", "exited with status"),
            (0, b"too short", "invalid response length"),
            (0, struct.pack("<2d", 0, float("nan")), "nonfinite amplitude"),
            (0, struct.pack("<2d", 1, 0), "Quantum reference mismatch"),
        )
        for status, response, message in cases:
            with self.subTest(message=message), patch.object(
                    subprocess, "run", return_value=subprocess.CompletedProcess(
                        [], status, response, b"")):
                with self.assertRaisesRegex(RuntimeError, message):
                    rust_quantum.evaluate(self.circuit, self.worker)

    def test_timeout_does_not_fall_back(self):
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired([], 5)):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                rust_quantum.evaluate(self.circuit, self.worker)
