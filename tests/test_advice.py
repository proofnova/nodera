"""Paired changes use people as the test unit. All source fixtures are fictional."""

import io
import json
import os
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import advice
from tools import study_advice as study

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def sessions():
    # Three net corrections per 60 trials without a deadline. All ties with one.
    return [
        (f"private-{i}", order, int(order > 5), trial, 0, 1, 0, int(order == 1 and trial <= 3), 0)
        for i in range(40)
        for order in range(1, 11)
        for trial in range(1, 13)
    ]


class AdviceTests(unittest.TestCase):
    def test_ties_and_exact_sign_tails(self):
        self.assertEqual(advice.sign_test(0, 0), 1)
        self.assertEqual(advice.sign_test(0, 40), 1)
        self.assertEqual(advice.sign_test(3, 1), Fraction(5, 16))
        self.assertEqual(advice.sign_test(40, 0), Fraction(1, 2**40))

    def test_inclusive_threshold_and_no_pooling(self):
        rows = study.validate(sessions())
        raw, result = study.aggregate(rows)
        self.assertEqual(study.aggregate(rows[::-1]), (raw, result))
        self.assertNotIn("private-", raw + json.dumps(result))
        self.assertEqual(len(raw.splitlines()), 17)
        untimed, timed = (result["conditions"][k] for k in advice.CONDITIONS)
        self.assertEqual((untimed["gain_exact"], untimed["recoveries"]), ("1/20", 120))
        self.assertTrue(untimed["criterion_met"])
        self.assertFalse(untimed["beat_advice"])
        self.assertEqual((timed["tied"], timed["p_exact"]), (40, "1"))
        self.assertFalse(result["criterion_met"])
        # Same aggregate gain concentrated in just two people fails the sign test.
        changed = advice.recount(raw, {"unlimited": {"60": 2, "0": 38}, "seven_seconds": {"0": 40}})
        self.assertFalse(changed["conditions"]["unlimited"]["criterion_met"])

    def test_incomplete_unbalanced_repeated_or_malformed_sessions(self):
        records = sessions()
        for indexes in ({0: ""}, {1: 11}, {2: 1}, {3: 2}, {4: -1}, {6: 1}, {7: 2}, {7: 0, 8: 1}):
            row = list(records[0])
            for k, v in indexes.items():
                row[k] = v
            with self.subTest(indexes=indexes), self.assertRaises(ValueError):
                study.validate([row, *records[1:]])
        with self.assertRaises(ValueError):
            study.validate(records[:-1])
        with self.assertRaises(ValueError):
            study.validate([(r[0], r[1], 0, *r[3:]) for r in records])

    def test_histograms_must_match_public_cells(self):
        raw, result = study.aggregate(study.validate(sessions()))
        hist = {k: v["changes"] for k, v in result["conditions"].items()}
        for wrong in ({"3": 39}, {"4": 40}, {"61": 2, "-2": 1, "0": 37}, {"5": 30, "-3": 10}):
            with self.subTest(histogram=wrong), self.assertRaises(ValueError):
                advice.recount(raw, dict(hist, unlimited=wrong))
        for wrong in (
            raw.replace("condition,", "unregistered,"),
            raw.replace("unlimited,0,1,1,0,120", "unlimited,0,1,1,1,119"),
            raw.splitlines()[0],
            raw + raw.splitlines()[-1],
        ):
            with self.subTest(data=wrong), self.assertRaises(ValueError):
                advice.recount(wrong, hist)

    def test_duplicated_archive_or_wrong_source_rejected_before_unpacking(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        fake = folder / "archive.zip"
        fake.write_bytes(b"not the published archive")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            study.generate(fake)

    def test_cli_never_overwrites_or_accepts_modified_counts(self):
        folder = Path(self.enterContext(TemporaryDirectory())) / "study"
        args = ["--archive", "fixture.zip"]
        with (
            patch.object(study, "_decode", return_value=sessions()),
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
    def test_independent_sql_counts_see_wrong_sign_or_mismatched_cell(self):
        import psycopg

        rows = study.validate(sessions())
        raw, result = study.aggregate(rows)
        with psycopg.connect(os.environ["NODERA_TEST_DATABASE_URL"]) as db:
            study.sql_check(db, rows, raw, result)
            db.rollback()
            with self.assertRaises(ValueError):
                study.sql_check(db, rows, raw.replace(",120\n", ",121\n"), result)
            db.rollback()
            result["conditions"]["seven_seconds"]["positive"] = 1
            with self.assertRaises(ValueError):
                study.sql_check(db, rows, raw, result)
            db.rollback()

    def test_pinned_files_and_aggregate_recount(self):
        summary = advice.verify(REPORTS)
        self.assertTrue(summary["criterion_met"])
        for name, counts in (("unlimited", (1233, 1987, 764, 10)), ("seven_seconds", (1286, 1917, 659, 28))):
            stats = summary["conditions"][name]
            self.assertEqual(tuple(stats[k] for k in ("initial", "final", "recoveries", "losses")), counts)
            self.assertEqual((stats["positive"], stats["advice"]), (40, 1600))
            self.assertEqual(stats["p_exact"], "1/1099511627776")
            self.assertTrue(stats["beat_advice"])
        root = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(REPORTS / "advice", root / "advice")
        for name in ("summary.json", "trials.csv"):
            path = root / "advice" / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                advice.verify(root)
            path.write_bytes(original)
