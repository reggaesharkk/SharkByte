"""Pure SBB2 manifest and response framing controls requiring no Rust compiler."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import struct
import tempfile
from time import monotonic
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sharkbyte_alpha import cli, rust_batch_process
from sharkbyte_alpha import rust_quantum_batch as batch


def manifest(*sources):
    return json.dumps(sources, ensure_ascii=True).encode("ascii")


def circuit(n=1, shots=1, gates="x 0;"):
    return f"qubits {n}; shots {shots}; seed 0; {gates} measure_all;"


class ManifestLimits(unittest.TestCase):
    def test_strict_manifest_shape_and_encoding(self):
        controls = (
            b"{}",
            b'"not an array"',
            b'["qubits 1; measure_all;",null]',
            b'["qubits 1; measure_all;", NaN]',
            manifest(circuit()) + b"{}",
            b"\xff",
            b'["\\ud800"]',
            b"[]",
            manifest(*[circuit()] * 1001),
        )
        for i, raw in enumerate(controls):
            with self.subTest(case=i):
                with self.assertRaises((ValueError, RuntimeError)):
                    batch._parse_manifest(raw)
        self.assertEqual(len(batch._parse_manifest(manifest(circuit()))), 1)

    def test_per_circuit_caps_and_gate_subset(self):
        for src in (
            circuit(n=7), circuit(shots=4097), circuit(gates="x 0;" * 257),
            circuit(n=2, gates="cp 0.1 0 1;"), circuit(gates="rx 0.1 0;"),
        ):
            with self.subTest(source=src[:64]):
                with self.assertRaises((ValueError, RuntimeError)):
                    batch._parse_manifest(manifest(circuit(), src))
        self.assertEqual(len(batch._parse_manifest(
            manifest(circuit(n=6, shots=4096, gates="h 0;" * 256)))), 1)

    def test_exact_aggregate_shot_budget(self):
        # 62*4096*64 + 2048*64 = 16,384,000 slots, with small gate work.
        initial = [circuit(n=6, shots=4096)] * 62
        self.assertEqual(len(batch._parse_manifest(
            manifest(*initial, circuit(n=6, shots=2048)))), 63)
        with self.assertRaises((ValueError, RuntimeError)):
            batch._parse_manifest(manifest(*initial, circuit(n=6, shots=2049)))

    def test_gate_work_and_manifest_count_at_joint_cap(self):
        # With 1000 items, this is the maximum gate work permitted by the
        # count/per-circuit caps; shot work is intentionally small.
        source = circuit(n=6, gates="x 0;" * 256)
        self.assertEqual(len(batch._parse_manifest(manifest(*[source] * 1000))), 1000)

    def test_exact_manifest_byte_cap(self):
        unit = manifest(circuit())
        limit = 4 * 1024 * 1024
        exact = unit + b" " * (limit - len(unit))
        self.assertEqual(len(batch._parse_manifest(exact)), 1)
        with self.assertRaises((ValueError, RuntimeError)):
            batch._parse_manifest(exact + b" ")


class ResponseBinding(unittest.TestCase):
    REQUEST = b"SBQ1\x01x\x00\x00"
    AMPLITUDES = struct.pack("<2d", 0.0, 1.0)

    def frame(self, *, index=0, echo=None, echo_length=None, state=None, state_length=None):
        echo = self.REQUEST if echo is None else echo
        state = self.AMPLITUDES if state is None else state
        return (struct.pack("<HH", index, len(echo) if echo_length is None else echo_length)
                + echo + struct.pack("<H", len(state) if state_length is None else state_length)
                + state)

    def decode(self, frame, index=0):
        reader = BytesIO(frame)

        def read_exact(count):
            self.assertLessEqual(count, 773, "decoder trusted an attacker-controlled frame length")
            self.assertGreaterEqual(count, 0)
            data = reader.read(count)
            if len(data) != count:
                raise RuntimeError("fixture response was truncated")
            return data

        result = batch._read_response(read_exact, index, self.REQUEST)
        self.assertEqual(reader.read(), b"")
        return result

    def test_frame_exact_binding(self):
        self.decode(self.frame())
        self.decode(self.frame(index=999), index=999)

    def test_frame_rejects_wrong_binding_and_size(self):
        controls = {
            "out of order": self.frame(index=1),
            "echo length too short": self.frame(echo_length=7),
            "echo length oversized": self.frame(echo_length=65535),
            "changed exact echo": self.frame(echo=b"SBQ1\x01z\x00\x00"),
            "wrong state length": self.frame(state_length=8),
            "state length oversized": self.frame(state_length=65535),
            "partial frame header": self.frame()[:3],
            "partial echo": self.frame()[:7],
            "partial state": self.frame()[:-1],
        }
        for name, frame in controls.items():
            with self.subTest(fault=name):
                with self.assertRaises((ValueError, RuntimeError)):
                    self.decode(frame)


    def test_bounded_reader_rejects_incomplete_reordered_and_trailing_responses(self):
        header = b"SBB2\x02\x00"
        first = self.frame()
        second = self.frame(index=1)
        exact = header + first + second
        cases = {
            "bad magic": b"SBB1" + exact[4:],
            "bad count": b"SBB2\x01\x00" + exact[6:],
            "reordered": header + second + first,
            "duplicate": header + first + first,
            "truncated": exact[:-1],
            "trailing byte": exact + b"X",
            "oversized stream": exact + b"X" * 131072,
        }

        @contextmanager
        def pinned(*_args, **_kwargs):
            yield Path("pinned-worker"), "a" * 64

        def run(wire):
            @contextmanager
            def worker(_staged, stdin, **_kwargs):
                submitted = stdin.read()
                expected = b"".join(
                    struct.pack("<HH", i, len(self.REQUEST)) + self.REQUEST for i in range(2)
                )
                self.assertEqual(submitted, header + expected)
                yield SimpleNamespace(stdout=BytesIO(wire))

            with patch.object(batch, "_pinned_worker", pinned), patch.object(
                rust_batch_process, "managed_worker", worker
            ), patch.object(rust_batch_process, "finish_worker", return_value=0):
                return batch._native_responses(
                    "worker", "a" * 64, [self.REQUEST, self.REQUEST], None, monotonic() + 5
                )

        self.assertEqual(run(exact), ([self.AMPLITUDES] * 2, "a" * 64))
        for name, response in cases.items():
            with self.subTest(fault=name):
                with self.assertRaises(RuntimeError):
                    run(response)


class WorkerValues(unittest.TestCase):
    def test_later_forged_state_refuses_entire_cli_batch(self):
        # Same squared probabilities and unit norm, but incorrect phase/sign.
        good = struct.pack("<2d", 0.0, 1.0)
        controls = {
            "incorrect reference phase": ((0.0, -1.0), "reference mismatch"),
            "nan": ((float("nan"), 1.0), "invalid amplitude"),
            "infinite": ((float("inf"), 1.0), "invalid amplitude"),
            "out of unit range": ((0.0, 1e300), "invalid amplitude"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            request = root / "sources.json"
            output = root / "must-not-exist.json"
            profile = root / "must-not-profile.json"
            request.write_bytes(manifest(circuit(), circuit()))
            options = [
                "quantum-batch", str(request), "--backend", "rust-batch",
                "--rust-worker", str(root / "mock-worker"), "--rust-worker-sha256", "a" * 64,
                "--output", str(output), "--profile", str(profile),
            ]
            for name, (values, diagnostic) in controls.items():
                stdout, stderr = StringIO(), StringIO()
                with self.subTest(fault=name), patch.object(
                    batch, "_native_responses", return_value=(
                        [good, struct.pack("<2d", *values)], "a" * 64)
                ), redirect_stdout(stdout), redirect_stderr(stderr):
                    self.assertNotEqual(cli.main(options), 0)
                    self.assertIn(diagnostic, stderr.getvalue().casefold())
                    self.assertEqual(stdout.getvalue(), "")
                    self.assertFalse(output.exists())
                    self.assertFalse(profile.exists())
