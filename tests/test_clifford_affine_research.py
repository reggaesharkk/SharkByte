"""Compare signed compact amplitudes to the independent dense ideal reference."""
from fractions import Fraction
import hashlib
import random
import unittest

from sharkbyte_alpha.quantum_exact import exact_state
from tools.clifford_affine import run
from tools.clifford_certificate import canonical, verify
from tools.clifford_research import make_certificate


def circuit(n, gates, basis=0):
    return {"qubits": n, "initial_basis": basis, "gates": [[op, list(w)] for op, w in gates]}


def seal(report):
    body = {k: v for k, v in report.items() if k != "record_sha256"}
    report["record_sha256"] = hashlib.sha256(canonical(body)).hexdigest()


class CompactResearch(unittest.TestCase):
    def test_signed_amplitudes_and_marginals(self):
        rng = random.Random(7102)
        for n in range(1, 7):
            ops = ("x", "z", "h", "cx") if n > 1 else ("x", "z", "h")
            for length in (0, 1, 2, 5, 12, 37, 64, 128):
                basis = rng.randrange(1 << n)
                gates = []
                for _ in range(length):
                    op = rng.choice(ops)
                    gates.append((op, tuple(rng.sample(range(n), 2 if op == "cx" else 1))))
                with self.subTest(qubits=n, gates=length, basis=basis):
                    integers, h = exact_state({"n": n, "initial_basis": basis, "gates": gates})
                    state = run(n, gates, basis)
                    for i, value in enumerate(integers):
                        sign, rank = state.amplitude(i)
                        if value == 0:
                            self.assertEqual((sign, rank), (0, 0))
                        else:
                            self.assertEqual(sign, 1 if value > 0 else -1)
                            self.assertEqual(value * value * (1 << rank), 1 << h)
                    wires = list(reversed(range(min(n, 3))))
                    probs = [Fraction(0)] * (1 << len(wires))
                    for i, value in enumerate(integers):
                        code = sum(((i >> q) & 1) << j for j, q in enumerate(wires))
                        probs[code] += Fraction(value * value, 1 << h)
                    for code, expected in enumerate(probs):
                        num, power = state.probability(wires, code)
                        self.assertEqual(Fraction(num, 1 << power), expected)
                    manifest = circuit(n, gates, basis)
                    cert = make_certificate(manifest, state, amplitude_queries=[0, (1 << n) - 1],
                                            probability_queries=[(wires, 0)])
                    self.assertIsInstance(verify(cert, manifest), dict)

    def test_large_compact_queries_and_enumeration_refusals(self):
        n = 1000
        row = [("h", (0,)), *(("cx", (0, i)) for i in range(1, n)), ("z", (n - 1,))]
        state = run(n, row)
        self.assertEqual(state.rank, 1)
        self.assertEqual(state.amplitude(0), (1, 1))
        self.assertEqual(state.amplitude((1 << n) - 1), (-1, 1))
        self.assertEqual(state.amplitude(1), (0, 0))
        self.assertEqual(state.probability([999, 0], 3), (1, 1))
        self.assertEqual(state.probability([999, 0], 1), (0, 0))
        samples = state.sample([999, 0], 32, 756)
        self.assertEqual(samples, state.sample([999, 0], 32, 756))
        self.assertTrue(set(samples) <= {0, 3})
        self.assertEqual(len(samples), 32)
        with self.assertRaises((ValueError, RuntimeError)):
            state.enumerate_dense()

        gates = [("h", (i,)) for i in range(n)]
        product = run(n, gates)
        self.assertEqual(product.rank, 1000)
        self.assertEqual(product.amplitude(42), (1, 1000))
        self.assertEqual(product.probability([999, 500, 0], 5), (1, 3))
        with self.assertRaises((ValueError, RuntimeError)):
            product.enumerate_support()
        manifest = circuit(n, row)
        report = make_certificate(manifest, state, [0, (1 << n) - 1], [([0, n - 1], 3)])
        self.assertIsInstance(verify(report, manifest), dict)

    def test_rehashed_global_phase_forgery(self):
        gates = [("x", (0,)), ("z", (0,)), ("x", (0,)), ("z", (0,))]
        c = circuit(1, gates)
        state = run(1, gates)
        self.assertEqual(state.amplitude(0), (-1, 0))
        self.assertEqual(state.probability([0], 0), (1, 0))
        report = make_certificate(c, state, [0], [([0], 0)])
        self.assertIsInstance(verify(report, c), dict)
        report["state"]["global_phase"] ^= 1
        report["amplitudes"][0]["sign"] *= -1
        seal(report)
        with self.assertRaises((ValueError, RuntimeError)):
            verify(report, c)


if __name__ == "__main__":
    unittest.main()
