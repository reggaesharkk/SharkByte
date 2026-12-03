"""Exact Clifford truth, strict admission, and an opt-in SBB2 fail-closed path."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from decimal import Decimal, localcontext
from fractions import Fraction
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sharkbyte_alpha import cli, quantum, quantum_exact, rust_batch_process
from sharkbyte_alpha import rust_quantum_batch as batch


def circuit(n=1, gates=(), **fields):
    return {"n": n, "gates": list(gates), **fields}


def bracket(value):
    """Adjacent floats below and above a high-precision, non-binary64 boundary."""
    nearest = float(value)
    represented = Decimal.from_float(nearest)
    if represented == value:
        raise RuntimeError("the selected boundary is exactly representable")
    if represented < value:
        return nearest, math.nextafter(nearest, math.inf)
    return math.nextafter(nearest, -math.inf), nearest


def dyadic(value):
    return Fraction(value["numerator"], 1 << value["denominator_power_of_two"])


class ExactTruth(unittest.TestCase):
    def test_independent_clifford_truth_vectors(self):
        cases = (
            (circuit(), ([1, 0], 0)),
            (circuit(gates=[("x", (0,))]), ([0, 1], 0)),
            (circuit(gates=[("z", (0,))], initial_basis=1), ([0, -1], 0)),
            (circuit(n=2, gates=[("cx", (0, 1))], initial_basis=3), ([0, 1, 0, 0], 0)),
            (circuit(gates=[("h", (0,))], initial_basis=1), ([1, -1], 1)),
            (circuit(n=2, gates=[("h", (0,)), ("cx", (0, 1))]), ([1, 0, 0, 1], 1)),
            (circuit(gates=[("h", (0,)), ("z", (0,)), ("h", (0,))]), ([0, 2], 2)),
            (circuit(n=2, gates=[("x", (1,)), ("h", (0,)), ("cx", (0, 1)), ("z", (1,))]),
             ([0, 1, -1, 0], 1)),
            (circuit(gates=[("h", (0,))] * 255), ([1 << 127, 1 << 127], 255)),
            (circuit(gates=[("h", (0,))] * 256), ([1 << 128, 0], 256)),
        )
        for input_circuit, expected in cases:
            with self.subTest(gates=len(input_circuit["gates"]), n=input_circuit["n"]):
                value = quantum_exact.exact_state(input_circuit)
                self.assertEqual(value, expected)
                nums, n_h = value
                self.assertTrue(all(type(value) is int for value in nums))
                self.assertEqual(sum(value * value for value in nums), 1 << n_h)

    def test_malformed_and_out_of_scope_circuits(self):
        cases = (
            {}, None, circuit(n=True), circuit(n=1.0), circuit(n=0), circuit(n=7),
            circuit(initial_basis=True), circuit(initial_basis=-1), circuit(initial_basis=2),
            circuit(initial_basis=0.5),
            {"n": 1, "gates": None}, {"n": 1, "gates": "h"},
            circuit(gates=[("h", ())]), circuit(gates=[("h", (0, 0))]),
            circuit(gates=[("h", (True,))]), circuit(gates=[("h", (0.0,))]),
            circuit(gates=[("h", (-1,))]), circuit(gates=[("h", (1,))]),
            circuit(gates=[("x", 0)]), circuit(gates=[("x", ("0",))]),
            circuit(n=2, gates=[("cx", (0, 0))]), circuit(n=2, gates=[("cx", (0, 2))]),
            circuit(n=2, gates=[("cp", (0.5, 0, 1))]), circuit(gates=[("rx", (0.5, 0))]),
            circuit(gates=[("h", (0,))] * 257),
        )
        for bad in cases:
            with self.subTest(bad=str(bad)[:90]):
                with self.assertRaises((ValueError, RuntimeError)):
                    quantum_exact.exact_state(bad)


class ExactComparison(unittest.TestCase):
    def test_even_and_odd_adjacent_float_boundary(self):
        # The decimal/scalar computation is an independent fixture oracle.
        # A one-coordinate offset near 1e-11 is far below the norm cutoff.
        with localcontext() as ctx:
            ctx.prec = 150
            tolerance = Decimal(1) / Decimal(10**11)
            cases = (
                (circuit(), 0, Decimal(1), 0.0, 0),
                (circuit(gates=[("h", (0,))]), 0, Decimal(2).sqrt() / 2, None, 1),
                (circuit(gates=[("h", (0,))], initial_basis=1),
                 1, -Decimal(2).sqrt() / 2, None, 1),
                (circuit(gates=[("h", (0,))] * 2), 0, Decimal(1), 0.0, 2),
            )
            for value, index, ideal, other, n_h in cases:
                for sign in (1, -1):
                    if sign > 0:
                        inside, outside = bracket(ideal + tolerance)
                    else:
                        outside, inside = bracket(ideal - tolerance)
                    accepted = [float(abs(ideal)) if other is None else other] * 2
                    rejected = accepted.copy()
                    accepted[index], rejected[index] = inside, outside
                    with self.subTest(h_count=n_h, index=index, direction=sign):
                        proof = quantum_exact.verify_state(value, accepted)
                        self.assertEqual(proof["hadamard_count"], n_h)
                        bound = dyadic(proof["max_component_error_upper"])
                        as_decimal = Decimal(bound.numerator) / Decimal(bound.denominator)
                        actual = abs(Decimal.from_float(inside) - ideal)
                        self.assertGreaterEqual(as_decimal, actual)
                        self.assertLessEqual(bound, Fraction(1, 10**11))
                        norm_error = abs(sum(Fraction(x)**2 for x in accepted) - 1)
                        self.assertEqual(dyadic(proof["candidate_norm_squared_error"]), norm_error)
                        with self.assertRaisesRegex(RuntimeError, "[Aa]mplitude mismatch"):
                            quantum_exact.verify_state(value, rejected)

    def test_norm_exact_adjacent_float_boundary(self):
        uniform = circuit(n=6, gates=[("h", (wire,)) for wire in range(6)])
        with localcontext() as ctx:
            ctx.prec = 150
            for sign in (1, -1):
                cutoff = ((1 + Decimal(sign) / Decimal(10**10)) / 64).sqrt()
                lo, hi = bracket(cutoff)
                inside, outside = (lo, hi) if sign > 0 else (hi, lo)
                with self.subTest(direction=sign):
                    proof = quantum_exact.verify_state(uniform, [inside] * 64)
                    actual = abs(64 * Fraction(inside)**2 - 1)
                    self.assertEqual(dyadic(proof["candidate_norm_squared_error"]), actual)
                    self.assertLessEqual(actual, Fraction(1, 10**10))
                    with self.assertRaisesRegex(RuntimeError, "[Nn]ormalization"):
                        quantum_exact.verify_state(uniform, [outside] * 64)

    def test_exact_norm_rejects_joint_deviations_and_wrong_phase(self):
        uniform = circuit(n=6, gates=[("h", (wire,)) for wire in range(6)])
        offset = float(Decimal("0.125000000008"))
        residual = abs(Fraction(offset) - Fraction(1, 8))
        self.assertLess(residual, Fraction(1, 10**11))
        self.assertGreater(64 * Fraction(offset)**2 - 1, Fraction(1, 10**10))
        with self.assertRaises((ValueError, RuntimeError)):
            quantum_exact.verify_state(uniform, [offset] * 64)
        with self.assertRaises((ValueError, RuntimeError)):
            quantum_exact.verify_state(circuit(gates=[("x", (0,))]), [0.0, -1.0])

    def test_subnormal_and_signed_zero_are_numerical_not_bit_identity(self):
        tiny = math.ulp(0.0)
        values = ([1.0, 0.0], [1.0, -0.0], [1.0, tiny], [1.0, -tiny],
                  [complex(1.0, -0.0), complex(-tiny, -0.0)])
        for state in values:
            with self.subTest(state=state):
                proof = quantum_exact.verify_state(circuit(), state)
                component = Fraction(state[1].real)
                self.assertGreaterEqual(dyadic(proof["max_component_error_upper"]), abs(component))
                self.assertEqual(dyadic(proof["candidate_norm_squared_error"]), component**2)

    def test_invalid_candidate_types_shapes_and_nonfinite(self):
        for state in ([], [1.0], [1.0, 0.0, 0.0], [1.0, "0"], [1.0, True], [1, 0.0],
                      [1.0, complex(0.0, math.ulp(0.0))],
                      [float("nan"), 0.0], [float("inf"), 0.0], [-float("inf"), 0.0],
                      [1.0, complex(0, float("nan"))]):
            with self.subTest(state=state):
                with self.assertRaises((ValueError, RuntimeError)):
                    quantum_exact.verify_state(circuit(), state)


class ExactBatchAdmission(unittest.TestCase):
    FLAG = "--experimental-exact-reference"
    PIN = "a" * 64
    SOURCE = "qubits 1; shots 13; seed 17; x 0; measure_all;"
    REQUEST = b"SBQ1\x01x\x00\x00"
    STATE = struct.pack("<2d", 0.0, 1.0)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.manifest = root / "sources.json"
        self.manifest.write_text(json.dumps([self.SOURCE] * 2), encoding="utf-8")
        self.receipt = root / "receipt.json"
        self.profile = root / "profile.json"
        self.command = [
            "quantum-batch", str(self.manifest), "--backend", "rust-batch",
            "--rust-worker", str(root / "synthetic-worker"), "--rust-worker-sha256", self.PIN,
            "--output", str(self.receipt), "--profile", str(self.profile),
        ]

    def invoke(self, exact=True):
        cout, cerr = StringIO(), StringIO()
        with redirect_stdout(cout), redirect_stderr(cerr):
            result = cli.main(self.command + ([self.FLAG] if exact else []))
        return result, cout.getvalue(), cerr.getvalue()

    def expect_refusal(self, needle):
        code, stdout, stderr = self.invoke()
        self.assertNotEqual(code, 0)
        self.assertEqual(stdout, "")
        self.assertIn(needle, stderr.casefold())
        self.assertFalse(self.receipt.exists())
        self.assertFalse(self.profile.exists())

    def test_exact_flag_chooses_exact_not_default_matrix(self):
        with patch.object(batch, "_native_responses", return_value=([self.STATE] * 2, self.PIN)), \
             patch.object(quantum, "independent_matrix_reference", side_effect=RuntimeError("matrix sentinel")):
            code, stdout, stderr = self.invoke(exact=False)
            self.assertNotEqual(code, 0)
            self.assertEqual(stdout, "")
            self.assertIn("matrix sentinel", stderr)
            result, _, error = self.invoke()
            self.assertEqual(result, 0, error)
        value = json.loads(self.receipt.read_text(encoding="utf-8"))
        self.assertEqual(value["verification"], "exact-integer-experimental/v1")
        self.assertTrue(all("exact_verification" in row["result"] for row in value["results"]))

    def test_normalized_wrong_phase_is_rejected_without_receipt(self):
        with patch.object(batch, "_native_responses", return_value=(
            [self.STATE, struct.pack("<2d", 0.0, -1.0)], self.PIN
        )):
            self.expect_refusal("exact")

    def test_exact_flag_does_not_bypass_wire_binding(self):
        def frame(index, request):
            return struct.pack("<HH", index, len(request)) + request + struct.pack("<H", 16) + self.STATE

        header = b"SBB2\x02\x00"
        first = frame(0, self.REQUEST)
        controls = {
            "index": header + first + frame(0, self.REQUEST),
            "binding": header + first + frame(1, b"SBQ1\x01z\x00\x00"),
        }

        @contextmanager
        def pinned(*_args, **_kwargs):
            yield Path("pinned-synthetic-worker"), self.PIN

        for diagnostic, wire in controls.items():
            @contextmanager
            def worker(_staged, _stdin, **_kwargs):
                yield SimpleNamespace(stdout=BytesIO(wire))

            with self.subTest(fault=diagnostic), patch.object(batch, "_pinned_worker", pinned), \
                 patch.object(rust_batch_process, "managed_worker", worker), \
                 patch.object(rust_batch_process, "finish_worker", return_value=0):
                self.expect_refusal(diagnostic)
