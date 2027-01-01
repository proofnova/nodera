"""Test missing visits, unknown submission order and the finite population calculation."""

import csv
import io
import math
import unittest
from fractions import Fraction
from itertools import combinations
from pathlib import Path

from nodera import attempt_bounds, blindfold
from tools import blindfold_packets, study_bounds

ROOT = Path(__file__).resolve().parents[1]


class ArchiveTests(unittest.TestCase):
    def test_zeros_mixed_and_unambiguous_visits(self):
        header = "task_ID,task_set,test_index,session_ID,submissions,correct_submissions\n"
        rows = [
            f"sample,Public Eval,0,example{i},{n},{k}\n"
            for i, (n, k) in enumerate([(0, 0), (1, 0), (3, 1), (2, 2), (1, 1)])
        ]
        data = header + "".join(rows)
        stats, n = study_bounds._counts(data.encode())
        self.assertEqual(n, 5)
        self.assertEqual(stats["evaluation", "sample.json", 0], dict(visits=5, empty=1, lower=2, upper=3))
        for tail in [rows[0], "sample,Public Train,0,other,0,1\n", "sample,Public Train,0,,-1,0\n"]:
            with self.assertRaises(ValueError):
                study_bounds._counts((data + tail).encode())

    def test_macro_means_and_missing_task_guard(self):
        def item(name, n, z, low, high, hit):
            return dict(task=name, visits=n, empty=z, lower=low, upper=high, program=str(hit))

        rows = [
            item("a", 2, 0, 0, 1, 1),
            item("a", 100, 0, 100, 100, 0),
            item("b", 1, 1, 0, 0, 1),
            item("c", 0, 0, 0, 0, 0),
            item("c", 12, 0, 9, 10, 0),
        ]
        result = attempt_bounds.compare(rows, "program")
        self.assertEqual((result["lower"], result["upper"], result["first"]), ("1/4", "3/8", "3/4"))
        self.assertEqual((result["matched"], result["partial"], result["attempts"]), (2, 1, 103))
        alternate = attempt_bounds.compare(rows, "program", True)
        self.assertEqual((alternate["matched"], alternate["missing"], alternate["first"]), (1, 1, "1/2"))
        self.assertEqual(alternate["comparison"], "unresolved")
        self.assertIsNone(attempt_bounds.compare([], "program")["comparison"])
        block = blindfold._condition(rows, True)
        self.assertEqual((block["above"], block["tied"], block["below"]), (0, 0, 1))

    def test_hypergeometric_inversion_against_enumerated_draws(self):
        for n in range(1, 10):
            for size in range(n + 1):
                draws = list(combinations(range(n), size))
                for successes in range(size + 1):
                    expected = next(
                        k
                        for k in range(n + 1)
                        if sum(sum(i < k for i in draw) >= successes for draw in draws) * 20 >= len(draws)
                    )
                    self.assertEqual(blindfold.floor_count(successes, n, size), expected)
        self.assertEqual(blindfold.floor_count(0), 0)
        bound = blindfold.floor_count(24)
        self.assertLess(Fraction(math.comb(bound - 1, 24), math.comb(74, 24)), Fraction(1, 20))
        self.assertGreaterEqual(Fraction(math.comb(bound, 24), math.comb(74, 24)), Fraction(1, 20))

    def test_disjoint_sample_and_no_test_inputs(self):
        rows = list(csv.DictReader(io.StringIO((ROOT / "reports/bounds/trials.csv").read_text())))
        selected = blindfold_packets.draw(rows)
        self.assertEqual(selected, blindfold_packets.draw(rows[::-1]))
        self.assertEqual(list(selected.values()), blindfold._sample(rows))
        self.assertEqual(len(set(selected.values())), 24)
        self.assertFalse(set(selected.values()) & {r["task"] for r in rows if r["adaptive"]})
        task = dict(
            train=[dict(input=[[0]], output=[[5]], extra="hidden")], test=[dict(input=[[2]], output=[[1]])]
        )
        packets = blindfold_packets.packets(selected, {n: task for n in selected.values()})
        self.assertEqual(list(packets), list("abc"))
        for raw in packets.values():
            self.assertNotIn(b"hidden", raw)
            self.assertNotIn(b".json", raw)
            self.assertNotIn(b"[[2]]", raw)
            self.assertNotIn(b"[[1]]", raw)
            self.assertEqual(raw.count(b"input"), 8)

    def test_direct_recount_and_absent_comparison(self):
        data = attempt_bounds.verify(ROOT / "reports")
        fixed = data["all_visits"]["fixed"]
        self.assertEqual((fixed["training"]["matched"], fixed["evaluation"]["matched"]), (72, 83))
        self.assertEqual([row["comparison"] for row in fixed.values()], ["below", "below"])
        adaptive = data["all_visits"]["adaptive"]
        self.assertIsNone(adaptive["training"]["first"])
        self.assertEqual(adaptive["evaluation"]["matched"], 9)
        self.assertEqual(adaptive["evaluation"]["first"], "1")
        self.assertFalse(data["criterion_met"])
