"""Stratified exact tests, frozen reports and fictional, privacy-safe input fixtures."""

import io
import json
import os
import shutil
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import tutoring
from tools import study_tutoring as study

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def records():
    rows = [study.HEADER]
    for title, label in study.LESSONS.items():
        for arm, count in zip(tutoring.ARMS, tutoring.SIZES[label], strict=True):
            for _ in range(count):
                post = "0.333" if arm == "No-hint control" else "0.666"
                rows.append([f"private-{len(rows)}", title, arm, "0.333", post, "secret", "11", "ignored"])
    return rows


class TutoringTests(unittest.TestCase):
    def test_exact_tail_matches_all_labelled_subsets_with_ties_and_negative_changes(self):
        # Distinct learners can have the same gain. Enumerate identities even on ties.
        cases = [([1, 1, -1], [0, 1]), ([-3, 2], [2, -3, 1, 2])]
        strata = [(Counter(a), Counter(b)) for a, b in cases]
        choices = [list(combinations(a + b, len(a))) for a, b in cases]
        observed = sum(sum(a) for a, _ in cases)
        sums = [sum(map(sum, selected)) for selected in product(*choices)]
        expected = Fraction(sum(x >= observed for x in sums), len(sums))
        self.assertEqual(tutoring.permutation_tail(strata), expected)
        self.assertEqual(tutoring.permutation_tail(strata[::-1]), expected)
        self.assertEqual(tutoring.permutation_tail([(Counter({0: 9}), Counter({0: 11}))]), 1)
        self.assertEqual(tutoring.allocations(Counter({1: 3, -1: 1}), 2), {2: 3, 0: 3})

    def test_primary_secondary_separation_and_attrition_bounds(self):
        rows = study.validate(records())
        raw, result = study.aggregate(rows)
        self.assertEqual(study.aggregate(rows[::-1]), (raw, result))
        self.assertEqual(len(raw.splitlines()), 193)
        for token in ("private-", "secret", "ignored", "anonUserID", "sessionTime"):
            self.assertNotIn(token, raw + json.dumps(result))
        self.assertEqual((result["participants"], result["recruited"]), (274, 394))
        self.assertTrue(result["criterion_met"])
        primary = result["primary"]
        self.assertEqual(primary["gain_difference_exact"], "1/3")
        self.assertEqual(primary["positive_lessons"], 4)
        self.assertEqual(primary["approximate_95_interval"], [1 / 3, 1 / 3])
        low, high = primary["unstratified_all_recruit_bounds"]
        self.assertAlmostEqual(low, (98 / 3 - 36) / 134 - 41 / 131)
        self.assertAlmostEqual(high, (98 / 3 + 36) / 134 + 41 / 131)
        self.assertFalse(result["secondary"]["criterion_met"])
        self.assertEqual(result["secondary"]["p_exact"], "1")
        # A passing secondary comparison cannot override a failed primary one.
        swapped = [(k, arm, a, 1 if arm == "Human tutor" else 2) for k, arm, a, _ in rows]
        _, result = study.aggregate(swapped)
        self.assertFalse(result["criterion_met"])
        self.assertTrue(result["secondary"]["criterion_met"])

    def test_two_lessons_alone_cannot_pass(self):
        rows = study.validate(records())
        changed = [(k, arm, a, 1 if k in ("addition", "linear") else b) for k, arm, a, b in rows]
        _, result = study.aggregate(changed)
        primary = result["primary"]
        self.assertEqual(primary["positive_lessons"], 2)
        self.assertGreater(primary["gain_difference"], 0.05)
        self.assertLess(primary["p"], 0.025)
        self.assertFalse(result["criterion_met"])

    def test_reject_bad_source_and_anomalous_individual_rows(self):
        fixture = records()
        for idx, value in (
            (0, ""),
            (0, "private-2"),
            (1, "?"),
            (2, "none"),
            (3, "0.5"),
            (4, "-1"),
            (6, "10"),
        ):
            row = fixture[1].copy()
            row[idx] = value
            with self.subTest(idx=idx, value=value), self.assertRaises(ValueError):
                study.validate([fixture[0], row, *fixture[2:]])
        with self.assertRaises(ValueError):
            study.validate(fixture[:-1])
        folder = Path(self.enterContext(TemporaryDirectory()))
        fake = folder / "Participants.csv"
        fake.write_bytes(b"forged")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            study.generate(fake)

    def test_reject_unexpected_or_unbalanced_cells(self):
        raw, _ = study.aggregate(study.validate(records()))
        for invalid in (
            raw.replace("lesson,", "x,"),
            raw.replace("addition,ChatGPT,1,2,26", "addition,ChatGPT,1,2,25"),
            raw.replace("linear,ChatGPT,0,0,0", "linear,ChatGPT,0,0,-1"),
            raw.replace("probability,ChatGPT,0,1,0", "probability,ChatGPT,0,0,0"),
            raw + raw.splitlines()[-1],
            raw.splitlines()[0],
        ):
            with self.assertRaises(ValueError):
                tutoring.recount(invalid)

    def test_cli_never_overwrites_and_rejects_changed_input(self):
        folder = Path(self.enterContext(TemporaryDirectory())) / "study"
        args = ["--archive", "fixture.csv"]
        with (
            patch.object(study, "_decode", return_value=records()),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(study.main(args + ["--out", str(folder)]), 0)
            self.assertEqual(study.main(args + ["--check", str(folder)]), 0)
            with self.assertRaises(SystemExit):
                study.main(args + ["--out", str(folder)])
            (folder / "trials.csv").write_bytes(b"edited")
            with self.assertRaises(SystemExit):
                study.main(args + ["--check", str(folder)])

    @unittest.skipUnless(os.environ.get("NODERA_TEST_DATABASE_URL"), "requires PostgreSQL")
    def test_postgres_recounts_cells_and_comparisons(self):
        import psycopg

        rows = study.validate(records())
        text, result = study.aggregate(rows)
        with psycopg.connect(os.environ["NODERA_TEST_DATABASE_URL"]) as db:
            study.sql_check(db, rows, text, result)
            db.rollback()
            with self.assertRaisesRegex(ValueError, "score counts"):
                study.sql_check(db, rows, text.replace(",26\n", ",27\n"), result)
            db.rollback()
            result["primary"]["gain_difference"] = 0
            with self.assertRaisesRegex(ValueError, "weighted gains"):
                study.sql_check(db, rows, text, result)
            db.rollback()

    def test_report_integrity_and_replay(self):
        summary = tutoring.verify(REPORTS)
        self.assertTrue(summary["criterion_met"])
        self.assertEqual(summary["primary"]["gain_difference_exact"], "69467/444921")
        self.assertAlmostEqual(summary["primary"]["p"], 0.0006937052010885307)
        self.assertFalse(summary["secondary"]["criterion_met"])
        self.assertEqual(summary["secondary"]["gain_difference_exact"], "182/2979")
        self.assertAlmostEqual(summary["secondary"]["p"], 0.11686852508197121)
        root = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(REPORTS / "tutoring", root / "tutoring")
        for name in ("summary.json", "trials.csv"):
            path = root / "tutoring" / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                tutoring.verify(root)
            path.write_bytes(original)
