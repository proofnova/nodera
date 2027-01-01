"""Exercise the post-study lower bound independently of the optimization packages."""

import unittest
from itertools import combinations, permutations, product
from pathlib import Path

from nodera import optimality, tours

ROOT = Path(__file__).resolve().parents[1]


class GeometricProofTests(unittest.TestCase):
    def test_small_grids_against_brute_force(self):
        for n in range(3, 7):
            for points in combinations(product(range(3), repeat=2), n):
                lower = optimality.certificate(points)["lower_bound"]
                best = min(tours.cost(points, [0, *p, 0]) for p in permutations(range(1, n)))
                self.assertLessEqual(lower, best)
        with self.assertRaises(ValueError):
            optimality.certificate([(0, 0), (1, 1), (0, 0)])

    def test_step_and_separated_components(self):
        for points in ([(0, 0), (9, 0), (9, 3), (0, 3)], [(1, -3), (10, -3), (10, 0), (1, 0)]):
            proof = optimality.certificate(points)
            self.assertEqual(proof["component_sizes"], [2, 2])
            self.assertEqual((proof["lower_bound"], proof["step"]), (24, 6))
        joined = optimality.certificate([(0, 0), (0, 1), (1, 1)])
        self.assertEqual((joined["crossings"], joined["raw_bound"], joined["lower_bound"]), (0, 3, 4))

    def test_no_strict_majority_is_possible_for_this_panel(self):
        raw = tours.verify(ROOT / "reports")
        self.assertEqual(raw["overall"]["certified_optimal"], 5)
        proof = optimality.verify(ROOT / "reports")
        self.assertEqual((proof["checked"], proof["strict_wins_at_most"]), (6, 2))
        self.assertFalse(proof["majority_possible_by_bound"])
        for row in proof["certificates"]:
            self.assertEqual((row["length"], row["lower_bound"]), (6060, 6060))
            self.assertEqual(row["crossings"], 5)
            self.assertEqual((row["step"], row["nearest"], row["bridge"]), (60, 30, 60))
