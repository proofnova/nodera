"""Hindsight feasibility cannot change the registered one-quarter-weight result."""

import shutil
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import vintage_bounds as bounds

REPORTS = Path(__file__).resolve().parents[1] / "reports"


class VintageBoundsTests(unittest.TestCase):
    def test_equal_losses_and_monotone_objectives_have_no_strict_improvement(self):
        for rows in ([(1, 1, 1)], [(0, 1, 0)], [(0, 1, 2)], [(0, 2, 0), (0, 2, 2)]):
            result = bounds.period(rows)
            self.assertFalse(result["feasible"])
            self.assertIsNone(result["weight_interval_open"])
        self.assertEqual(bounds.period([(1, 1, 3)])["minimizing_weights_closed"], ["0", "1"])
        with self.assertRaises(ValueError):
            bounds.period([])

    def test_exact_open_bounds_and_flat_minimum(self):
        result = bounds.period([(0, 4, 1), (0, 4, 2)])
        self.assertEqual(result["minimizing_weights_closed"], ["1/4", "1/2"])
        self.assertEqual(result["minimum_mae_exact"], "1/2")
        self.assertEqual(result["weight_interval_open"], ["0", "3/4"])
        result = bounds.period([(4, 0, 1)] * 3)
        self.assertEqual(result["interior_breakpoints"], 1)
        self.assertEqual(result["weight_interval_open"], ["1/2", "1"])

    def test_touching_open_intervals_have_no_common_solution(self):
        a = bounds.period([(0, 4, 1)])
        b = bounds.period([(0, 4, 3)])
        self.assertIsNone(bounds.intersection(dict(a=a, b=b)))
        self.assertIsNone(bounds.intersection(dict(a=a, b=bounds.period([(0, 1, 1)]))))

    def test_published_intersection_and_tampering(self):
        result = bounds.verify(REPORTS)
        self.assertTrue(result["post_hoc"])
        self.assertFalse(result["changes_registered_decision"])
        self.assertTrue(result["common_weight_exists"])
        self.assertEqual(result["common_weight_interval_open"], ["0", "120/1271"])
        first, second = result["periods"].values()
        self.assertEqual(first["minimum_mae_exact"], "33941/72600")
        self.assertEqual(second["minimum_mae_exact"], "44979/53300")
        self.assertEqual(second["weight_interval_open"], ["0", "81/298"])
        self.assertLess(Fraction(first["weight_interval_open"][1]), Fraction(1, 4))
        self.assertGreater(Fraction(second["weight_interval_open"][1]), Fraction(1, 4))
        root = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(REPORTS / "vintages", root / "vintages")
        (root / "vintages" / "trials.csv").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            bounds.verify(root)
