import unittest
from itertools import permutations
from random import Random

from nodera import circuit_bounds as bounds


class BoundTests(unittest.TestCase):
    def test_bounds_against_exhaustive_search(self):
        rng = Random(0)
        for n in range(3, 9):
            for _ in range(3):
                points = [(rng.randrange(12), rng.randrange(12)) for _ in range(n)]
                w = bounds.weights(points)
                exact = min(bounds.cost(w, [0, *p, 0]) for p in permutations(range(1, n)))
                order = [*range(n), 0]
                full = bounds.bracket(w, order)
                self.assertTrue(full["complete"])
                self.assertEqual(full["lower_units"], exact)
                self.assertEqual(bounds.cost(w, full["candidate_order"]), exact)
                capped = bounds.bracket(w, order, limit=0)
                self.assertLessEqual(capped["lower_units"], exact)
                self.assertGreaterEqual(capped["candidate_units"], exact)
                self.assertEqual(capped["visits"], 0)

    def test_intervals_include_collocation_and_irrational_edges(self):
        w = bounds.weights([(0, 0), (0, 0), (1, 1), (3, 4)])
        self.assertEqual(w[0][1], 0)
        self.assertEqual(w[0][3], 5 * bounds.SCALE)
        self.assertLess(w[0][2] ** 2, 2 * bounds.SCALE**2)
        self.assertGreater((w[0][2] + 1) ** 2, 2 * bounds.SCALE**2)

    def test_threshold_is_inclusive_and_strata_are_required(self):
        rows = [
            dict(id=i, cities=10, human_units=100000, lower_units=90009, candidate_units=90012)
            for i in range(15)
        ]
        self.assertFalse(bounds.summary(rows)["majority_impossible"])
        for row in rows[:5]:
            row["lower_units"] += 1
        summary = bounds.summary(rows)
        self.assertTrue(summary["majority_impossible"])
        self.assertEqual(summary["groups"]["A"]["max_possible_wins"], 4)
        self.assertEqual(summary["groups"]["all"]["max_possible_wins"], 10)

    def test_completion_covers_only_pending_layouts(self):
        order = [0, 1, 2, 0]
        first = dict(id=2, candidate_order=order, complete=False, candidate_units=11)
        report = dict(layouts=[dict(complete=True), first])
        final = dict(first, complete=True, lower_units=11, visits=100)
        extra = dict(post_hoc=True, visit_limit=bounds.EXTENDED_LIMIT, layouts=[final])
        self.assertEqual(bounds.check_completion(report, extra), 2)
        for bad in ([], [dict(final, lower_units=10)], [dict(final, complete=False)], [dict(final, id=1)]):
            with self.assertRaises(ValueError):
                bounds.check_completion(report, dict(extra, layouts=bad))
