"""Compare model probabilities with full enumeration and the frozen pilot decision."""

import json
import unittest
from fractions import Fraction
from itertools import product
from math import prod

from nodera import live, live_design
from tests.test_live import session


class LiveDesignTests(unittest.TestCase):
    def test_design_is_deterministic_and_explicitly_hypothetical(self):
        result = live_design.analyze()
        self.assertEqual(result, json.loads(json.dumps(live_design.analyze(), allow_nan=False)))
        self.assertEqual(result["status"], "design_only")
        self.assertFalse(result["uses_participant_data"])
        self.assertEqual(result["unit"], "participant")
        self.assertEqual(result["participants_per_cohort"], 64)
        self.assertEqual(result["minimum_net_change"], 20)
        null, threshold, larger, losses = result["scenarios"]
        self.assertEqual(
            [s["expected_difference_exact"] for s in result["scenarios"]], ["0", "1/20", "1/15", "1/15"]
        )
        for scenario, expected in zip(
            (null, threshold, larger, losses),
            (0.000762474021021, 0.483335388368662, 0.874022443782446, 0.477732549263182),
            strict=True,
        ):
            self.assertAlmostEqual(scenario["decision_probability"], expected, places=14)
            self.assertEqual(
                float(Fraction(scenario["decision_probability_exact"])), scenario["decision_probability"]
            )
        self.assertLess(Fraction(losses["decision_probability_exact"]), Fraction(99, 100) ** 64)

    def test_small_cohort_matches_all_ordered_outcomes_with_losses(self):
        n = 6
        passing = tuple(live_design._passing_counts(n))
        # Enumerate all 4^6 ordered cohorts. Enumerate the possible sign swaps separately.
        rates = (50, 9, 40, 1)
        numerator = 0
        for cohort in product(range(4), repeat=n):
            if 3 in cohort:
                continue
            net = cohort.count(0) - cohort.count(1)
            if Fraction(net, n * live.PAIRS) < Fraction(1, 20):
                continue
            active = n - cohort.count(2)
            tail = sum(sum(signs) >= net for signs in product((-1, 1), repeat=active))
            if Fraction(tail, 2**active) <= Fraction(1, 20):
                numerator += prod(rates[t] for t in cohort)
        expected = Fraction(numerator, 100**n)
        self.assertGreater(expected, 0)
        result = live_design._scenario(n, passing, "small", *rates)
        self.assertEqual(Fraction(result["decision_probability_exact"]), expected)

    def test_all_possible_counts_match_registered_sign_swap_test(self):
        n = live.TARGET
        passing = {(x, y) for x, y, _, _ in live_design._passing_counts(n)}
        for plus in range(n + 1):
            for minus in range(n - plus + 1):
                gap = Fraction(plus - minus, n * live.PAIRS)
                expected = gap >= Fraction(1, 20) and live._tail([1] * plus + [-1] * minus) <= Fraction(1, 20)
                self.assertEqual((plus, minus) in passing, expected, (plus, minus))

    def test_registered_analyzer_agrees_at_boundary_and_with_advice_loss(self):
        design = live.bank()
        n = live.TARGET
        passing = {(x, y) for x, y, _, _ in live_design._passing_counts(n)}
        for plus, minus, lost in [(19, 0, 0), (20, 0, 0), (42, 22, 0), (42, 21, 1)]:
            rows = [session(design, i) for i in range(n)]
            for i, row in enumerate(rows):
                for answer in row["responses"]:
                    answer["final"] = answer["first"]
                if i >= plus + minus + lost:
                    continue
                receives_advice = i < plus or i >= plus + minus
                j = 0 if live.assigned(row["mask"], 0) == receives_advice else live.PAIRS
                key = "first" if i >= plus + minus else "final"
                row["responses"][j][key] = design["tasks"][j]["correct"]
            result = live.analyze(rows, design)
            self.assertEqual(result["advice"]["lost"], lost)
            self.assertEqual(result["difference_exact"], str(Fraction(plus - minus - lost, n * live.PAIRS)))
            self.assertEqual(result["criterion_met"], lost == 0 and (plus, minus) in passing)
