"""Portable fixture-oracle checks for the optional trust-zero Lean replay."""
import unittest

from tools import clifford_witness_binary as wire
from tools import replay_scw3_lean_adversarial as suite


class FixtureOracles(unittest.TestCase):
    def test_fixture_categories_and_semantic_differential(self):
        first = suite.make_cases()
        self.assertEqual(first, suite.make_cases())
        self.assertEqual(len({case.name for case in first}), len(first))
        self.assertEqual(sum(case.accepts for case in first), 8)
        self.assertEqual(sum(not case.accepts for case in first), 27)
        self.assertEqual(sum(case.category == "fresh-resealed-math" for case in first), 9)
        self.assertEqual(sum(case.category == "fresh-resealed-width" for case in first), 2)
        for case in first:
            with self.subTest(case=case.name):
                observed = suite.oracle_result(case)
                self.assertEqual(observed, case.accepts)
                if case.category in ("fresh-resealed-math", "external-request-binding"):
                    self.assertEqual(wire.encode(wire.decode(case.certificate)), case.certificate)

    def test_large_positive_fixture_covers_signed_boundary_queries(self):
        cases = {case.name: case for case in suite.make_cases()}
        positive = wire.decode(cases["positive-sparse-high-wire-ghz-1000"].certificate)
        self.assertEqual(positive["request"]["circuit"]["qubits"], 1000)
        self.assertEqual([row["sign"] for row in positive["amplitudes"]], [1, -1, 0])
        self.assertEqual([row["denominator_power_of_two"] for row in positive["probabilities"]],
                         [1, 0, 1])
        self.assertTrue(suite.oracle_result(cases["positive-alternate-separator"]))
