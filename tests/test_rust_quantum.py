"""Identity, verification, and bounded pipe checks requiring no Rust toolchain."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from sharkbyte_alpha import quantum, rust_quantum


class RustBridge(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.worker = Path(directory.name) / (
            "sharkbyte-quantum-worker.exe" if os.name == "nt" else "sharkbyte-quantum-worker")
        self.original = b"worker fixture bytes"
        self.worker.write_bytes(self.original)
        self.pin = hashlib.sha256(self.original).hexdigest()
        self.circuit = quantum.parse("qubits 1; x 0; shots 5; measure_all;")

    def test_verified_snapshot_and_evidence(self):
        def simulate(staged, request, size, *args, **kwargs):
            self.assertNotEqual(staged, self.worker)
            self.assertEqual(staged.read_bytes(), self.original)
            self.worker.write_bytes(b"original pathname replaced")
            self.assertEqual(staged.read_bytes(), self.original)
            self.assertEqual(request, b"SBQ1\x01x\x00\x00")
            self.assertEqual(size, 16)
            return struct.pack("<2d", 0, 1)

        with patch.object(rust_quantum, "_run_worker", side_effect=simulate) as runner:
            result = rust_quantum.evaluate(self.circuit, self.worker, self.pin)
        runner.assert_called_once()
        self.assertFalse(runner.call_args.args[0].exists())
        self.assertEqual(result["counts"], {"0": 0, "1": 5})
        self.assertEqual(result["worker_sha256"], self.pin)
        self.assertEqual(result["worker_protocol"], "SBQ1")

    def test_invalid_pin_blocks_launch(self):
        for invalid in ("", "a" * 63, "g" * 64, None):
            with self.subTest(pin=invalid), patch.object(rust_quantum, "_run_worker") as runner:
                with self.assertRaises((ValueError, RuntimeError)):
                    rust_quantum.evaluate(self.circuit, self.worker, invalid)
                runner.assert_not_called()
        self.worker.write_bytes(self.original + b"changed")
        with patch.object(rust_quantum, "_run_worker") as runner:
            with self.assertRaisesRegex((ValueError, RuntimeError), "(?i)sha-?256|digest"):
                rust_quantum.evaluate(self.circuit, self.worker, self.pin)
            runner.assert_not_called()

    def test_invalid_path_blocks_launch(self):
        wrong_name = self.worker.with_name("other-" + self.worker.name)
        wrong_name.write_bytes(self.original)
        directory = self.worker.parent / "dir" / self.worker.name
        directory.mkdir(parents=True)
        for path in (wrong_name, directory, self.worker.parent / "missing" / self.worker.name):
            with self.subTest(path=path), patch.object(rust_quantum, "_run_worker") as runner:
                with self.assertRaises((OSError, ValueError, RuntimeError)):
                    rust_quantum.evaluate(self.circuit, path, self.pin)
                runner.assert_not_called()

    def test_invalid_worker_responses_are_refused(self):
        cases = (
            (struct.pack("<2d", 0, float("nan")), "nonfinite amplitude"),
            (struct.pack("<2d", float("inf"), 1), "nonfinite amplitude"),
            (struct.pack("<2d", 1, 0), "reference mismatch"),
            (struct.pack("<2d", 0, 1e308), "reference mismatch"),
            # Identical probabilities and normalization are not sufficient.
            (struct.pack("<2d", 0, -1), "reference mismatch"),
        )
        for response, diagnostic in cases:
            with self.subTest(response=response), patch.object(
                    rust_quantum, "_run_worker", return_value=response):
                with self.assertRaisesRegex(RuntimeError, f"(?i){diagnostic}"):
                    rust_quantum.evaluate(self.circuit, self.worker, self.pin)

    def test_rotations_and_controlled_phase_never_launch(self):
        for op, args in (("rx", "0.5 0"), ("ry", "0.5 0"),
                         ("rz", "0.5 0"), ("cp", "0.5 0 1")):
            circuit = quantum.parse(f"qubits 2; {op} {args}; measure_all;")
            with self.subTest(op=op), patch.object(rust_quantum, "_run_worker") as runner:
                with self.assertRaisesRegex(ValueError, f"does not support {op}"):
                    rust_quantum.evaluate(circuit, self.worker, self.pin)
                runner.assert_not_called()


class WorkerTransport(unittest.TestCase):
    def run_fixture(self, script, *, expected=16, timeout=5, diagnostic=None):
        processes = []
        popen = subprocess.Popen

        def start(_command, *args, **kwargs):
            proc = popen([sys.executable, "-I", "-c", script], *args, **kwargs)
            processes.append(proc)
            return proc

        start_time = time.monotonic()
        with patch.object(rust_quantum.subprocess, "Popen", side_effect=start):
            if diagnostic is None:
                value = rust_quantum._run_worker(Path(sys.executable), b"candidate\n",
                                                 expected, timeout=timeout)
            else:
                with self.assertRaisesRegex(RuntimeError, diagnostic):
                    rust_quantum._run_worker(Path(sys.executable), b"candidate\n",
                                             expected, timeout=timeout)
                value = None
        self.assertEqual(len(processes), 1)
        self.assertIsNotNone(processes[0].returncode, "direct worker not reaped")
        self.assertLess(time.monotonic() - start_time, timeout + 5)
        return value

    def test_exact_framing_and_stderr_drain_or_discard(self):
        output = self.run_fixture(
            "import sys; d=sys.stdin.buffer.read(); "
            "sys.stderr.buffer.write(b'D' * 2097152); sys.stderr.buffer.flush(); "
            "sys.stdout.buffer.write(d + b'123456')",
            expected=16)
        self.assertEqual(output, b"candidate\n123456")

    def test_oversize_detected_before_exit(self):
        self.run_fixture("import os, time; os.write(1, b'X' * 17); time.sleep(60)",
                         diagnostic="(?i)response length|oversiz|output.*limit")

    def test_short_output_refused(self):
        self.run_fixture("import os; os.write(1, b'0' * 15)",
                         diagnostic="(?i)response length|short|truncated")

    def test_nonzero_exit_refused(self):
        self.run_fixture("import os, sys; os.write(1, b'0' * 16); sys.exit(7)",
                         diagnostic="(?i)exited with status")

    def test_timeout_during_silent_read(self):
        self.run_fixture("import time; time.sleep(60)", timeout=0.35,
                         diagnostic="(?i)timed out")

    def test_timeout_after_exact_output_without_eof(self):
        self.run_fixture("import os, time; os.write(1, b'0' * 16); time.sleep(60)",
                         timeout=0.35, diagnostic="(?i)timed out")
