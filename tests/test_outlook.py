"""Verify the registered metric, information cutoff and post-hoc convexity check."""

import csv
import io
import json
import shutil
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import outlook
from tools import study_outlook as replay

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def fixture():
    cells, medians = {}, {}
    for j in range(1, 233):
        cells[j, 0] = outlook.quarter(j - 2).replace("Q", ":0")
        cells[j, 2], cells[j, 12], cells[j, 11] = 4.0, 7.0, 7.0
        cells[j, 26] = 5.0 if 2 <= j <= 227 else None
        medians[outlook.quarter(j - 3)] = 4.0
    return cells, medians


class OutlookTests(unittest.TestCase):
    def test_calendar_origin_coverage_units_and_rounded_ties(self):
        cells, medians = fixture()
        self.assertEqual(outlook.quarter(-1), "1968Q4")
        self.assertEqual(outlook.quarter(225), "2025Q2")
        errors = replay.extract(cells, medians)
        self.assertEqual(errors, [(1_000_000_000, 500_000_000, 2_000_000_000)] * 226)
        self.assertEqual(replay._normalize(1.000000005), 1_000_000_000)
        self.assertEqual(replay._normalize(1.000000015), 1_000_000_020)
        cells[2, 12] = cells[1, 11] = 6.00000001
        self.assertEqual(replay.extract(cells, medians)[0], (1_000_000_000, 5, 1_000_000_010))
        for change in (
            {(2, 26): None},
            {(2, 0): "1969:02"},
            {(7, 2): 3.0},
            {(17, 12): 2.0},
            {(228, 26): 2.0},
        ):
            with self.assertRaises(ValueError):
                replay.extract(cells | change, medians)

    def test_prior_window_never_uses_the_last_two_targets(self):
        self.assertEqual(outlook.select([]), (0, 0, (0, 0, 0), 0))
        old = (20, 5, 10)
        recent = (0, 1_000, 2_000)
        self.assertEqual(outlook.select([old, recent, recent]), (0, 1, old, 1))
        self.assertEqual(outlook.select([old] * 21 + [recent] * 2), (1, 21, (400, 100, 200), 1))
        self.assertEqual(outlook.select([(0, 0, 0)] * 3)[3], 0)
        self.assertEqual(outlook.select([(20, 10, 10)] * 3)[3], 1)
        self.assertEqual(outlook.select([(30, 20, 10)] * 3)[3], 2)

    def test_secondary_never_rescues_primary_and_both_halves_are_required(self):
        # Isolated short regime at end degrades a single half while the pooled gain persists.
        first = [(100, 0, 100)] * 113
        last = [(10, 15, 20)] * 113
        _, s = outlook.evaluate(first + last)
        self.assertTrue(s["periods"]["full"]["primary_better"])
        self.assertFalse(s["criterion_met"])
        raw, s = outlook.evaluate(first + first)
        self.assertTrue(s["criterion_met"])
        self.assertEqual(s["choices"], dict(median=3, half=223, hold=0))
        self.assertEqual(s, outlook.recount(raw))
        # A high-error median can be helped by switching to hold, even when a half blend fails overall.
        stable = [(0, 1000, 2000)] * 56 + [(1000, 500, 0)] * 57
        _, s = outlook.evaluate(stable * 2)
        self.assertFalse(s["criterion_met"])
        self.assertTrue(s["feedback_met"])

    def test_signed_errors_reconstructed_up_to_reflection(self):
        # Compare one-sided slope against finite differences of the signed residuals.
        scale = outlook.SCALE
        for m, h in ((0, 4), (-4, 0), (2, 2), (4, -2), (-2, -4), (-4, 1), (0, 0)):
            triple = (abs(m) * scale, abs(m + h) * scale // 2, abs(h) * scale)
            delta = Fraction(1, 1000)
            expected = (abs((1 - delta) * m + delta * h) - abs(m)) / delta
            self.assertEqual(outlook.right_slope([triple]), expected)
        self.assertTrue(outlook.diagnostic([(10, 0, 10)] * 226)["common_weight_exists"])
        self.assertFalse(outlook.diagnostic([(10, 10, 10)] * 226)["common_weight_exists"])
        with self.assertRaises(ValueError):
            outlook.right_slope([(10, 4, 10)])

    def test_source_hash_and_public_tampering(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        (root / "outlook.xls").write_bytes(b"unregistered source")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            replay.generate(root)
        shutil.copytree(REPORTS / "outlook", root / "outlook")
        path = root / "outlook/trials.csv"
        raw = path.read_text()
        for pattern, replacement in (
            ("1968Q4", "1969Q1"),
            (",,,0,median", ",,,0,half"),
            ("1969Q1,1969Q1,1,hold", "1969Q1,1969Q2,1,hold"),
            ("0.366666670", "0.366666671"),
            ("0.000000000", "0.000000001"),
        ):
            self.assertIn(pattern, raw)
            with self.assertRaises(ValueError):
                outlook.recount(raw.replace(pattern, replacement, 1))
        path.write_text(raw + raw.splitlines()[-1] + "\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            outlook.verify(root)

    def test_published_results_dates_and_separate_diagnostic(self):
        summary = outlook.verify(REPORTS)
        post = summary.pop("fixed_weight_diagnostic")
        self.assertEqual(summary, json.loads((REPORTS / "outlook/summary.json").read_bytes()))
        self.assertFalse(summary["criterion_met"])
        self.assertFalse(summary["feedback_met"])
        self.assertFalse(post["changes_registered_decision"])
        self.assertFalse(post["common_weight_exists"])
        self.assertEqual(post["periods"]["full"]["right_derivative_pp_exact"], "123830833/1412500000")
        self.assertTrue(all(p["unique_median_minimum"] for p in post["periods"].values()))
        raw = (REPORTS / "outlook/trials.csv").read_text()
        rows = list(csv.DictReader(io.StringIO(raw)))
        self.assertEqual(len(rows), 226)
        # Independently sum the exact published decimal losses for each eligible prior quarter.
        for i, row in enumerate(rows):
            prior = [r for j, r in enumerate(rows) if 3 <= i - j <= 22]
            for k in outlook.RULES:
                self.assertEqual(sum(Fraction(r["error_" + k]) for r in prior), Fraction(row["past_" + k]))
            self.assertEqual(row["error_feedback"], row["error_" + row["choice"]])
