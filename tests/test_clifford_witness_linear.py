import copy
import itertools
import unittest
from unittest.mock import patch

from tools import clifford_witness_linear as linear


class Budget:
    def __init__(self, remaining):
        self.remaining = remaining

    def take(self, cost):
        if cost > self.remaining:
            raise RuntimeError("test budget exhausted")
        self.remaining -= cost


class LinearWitnessTests(unittest.TestCase):
    def test_exhaustive_small_spans_and_ranks(self):
        for width in range(4):
            for count in range(5):
                for columns in itertools.product(range(1 << width), repeat=count):
                    span = {0}
                    incremental = linear.make_span([], width)
                    for column in columns:
                        span |= {value ^ column for value in span}
                        incremental.append(column)
                    factor, proof = linear.make_projection(columns, width)
                    rank = linear.check_projection(columns, width, proof, Budget(20_000))
                    self.assertEqual(1 << rank, len(span))
                    for target in range(1 << width):
                        witness = factor.witness(target)
                        self.assertEqual(incremental.witness(target), witness)
                        coordinates = linear.check_span(
                            columns, width, target, witness, Budget(20_000)
                        )
                        self.assertEqual(coordinates is not None, target in span)
                        with self.assertRaises(ValueError):
                            linear.check_span(
                                columns, width, target, [witness[0] ^ 1, witness[1]], None
                            )

    def test_separators_and_noncanonical_valid_rank_witness(self):
        # A missing pivot may overlap a stored row. The raw free bit 1 alone
        # cannot annihilate column 3, so the separator must include its pivot.
        factor = linear.make_span([3], 2)
        self.assertEqual(factor.witness(1), [0, 3])
        self.assertIsNone(linear.check_span([3], 2, 1, [0, 3], None))
        with self.assertRaisesRegex(ValueError, "annihilate"):
            linear.check_span([3], 2, 1, [0, 1], None)
        # Use columns 0 and 2, rather than the producer's earliest basis.
        self.assertEqual(linear.check_projection(
            [1, 2, 3], 2, [[0, 2], [3, 2], [3]], None
        ), 2)

    def test_checker_does_not_factor_and_refuses_corruption(self):
        columns = [3, 5, 6]
        factor, proof = linear.make_projection(columns, 3)
        member = factor.witness(6)
        with patch.object(linear, "_SpanFactor", side_effect=AssertionError("elimination")):
            self.assertEqual(linear.check_projection(columns, 3, proof, None), 2)
            self.assertIsNotNone(linear.check_span(columns, 3, 6, member, None))
        mutations = ((0, True), (0, 9), (1, 0), (1, 8), (2, 0), (2, 4))
        for part, value in mutations:
            changed = copy.deepcopy(proof)
            changed[part][0] = value
            with self.assertRaises(ValueError):
                linear.check_projection(columns, 3, changed, None)

    def test_width_types_bounds_and_budget(self):
        with self.assertRaises(ValueError):
            linear.make_span([True], 1)
        with self.assertRaises(ValueError):
            linear.make_span([], True)
        with self.assertRaises(ValueError):
            linear.make_projection([1 << 1000], 1000)
        with self.assertRaises(ValueError):
            linear.make_span([0] * 1001, 0)
        with self.assertRaises(RuntimeError):
            linear.make_span([1], 1, Budget(0))
        with self.assertRaises(RuntimeError):
            linear.check_span([1], 1, 1, [1, 1], Budget(0))
        _, proof = linear.make_projection([1], 1)
        with self.assertRaises(RuntimeError):
            linear.check_projection([1], 1, proof, Budget(0))
        self.assertEqual(linear.check_span([], 0, 0, [1, 0], None), 0)
        self.assertEqual(linear.check_projection([0, 0], 0, [[], [], [0, 0]], None), 0)


if __name__ == "__main__":
    unittest.main()
