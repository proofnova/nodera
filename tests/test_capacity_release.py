"""Synthetic workbook checks for the unscored 2027 forecast. No actual outcome is embedded."""

import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.test_replication import pack
from tools import check_capacity_release as tool


class CapacityReleaseTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.archive, self.releases = root / "archive.xlsx", root / "first.xlsx"
        self.args = ["--archive", str(self.archive), "--releases", str(self.releases)]
        self.history = {1: {"A": "DATE", "B": "CUM26M1", "C": "CUM26M2"}}
        self.first = {
            1: {"A": "Capacity Utilization Rate: Manufacturing (CUM)"},
            5: {"A": "Date", "B": "First", "C": "Second", "D": "Most_Recent"},
            6: {"A": "2026:01", "B": 75.6, "C": 76},
        }
        # The same public sum and latest rate, with an artificial history for the fixture.
        lines = ""
        for year in range(1997, 2027):
            tenths = {2025: 773, 2026: 756}.get(year, 764)
            self.history[year - 1995] = {"A": f"{year}:01", "C": tenths / 10}
            lines += f"2026,{year},{tenths}\n"
        self.history[32] = {"A": "2025:12", "B": 76}
        self.enterContext(patch.object(tool, "ORIGIN", hashlib.sha256(lines.encode()).hexdigest()))

    def add_release(self):
        self.history[1].update(D="CUM27M1", E="CUM27M2", F="CUM27M3")
        self.history[33] = {"A": "2026:12", "D": 73.1}
        self.history[34] = {"A": "2027:01", "E": 74, "F": 76.3}
        self.first[7] = {"A": "2027:01", "B": 74, "C": 76.3, "D": 79.6}

    def write(self):
        pack(self.archive, 1, self.history)
        pack(self.releases, 2, self.first)

    def run_check(self):
        self.write()
        return tool.check(self.archive, self.releases)

    def test_unpublished_is_pending_with_no_score_and_no_writes(self):
        self.write()
        root = self.archive.parent
        before = {p.name: p.read_bytes() for p in root.iterdir()}
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(tool.main(self.args), 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report["status"], "pending")
        self.assertEqual(report["forecast_exact"]["blend5"], "453841/6000")
        self.assertNotIn("first_release_exact", report)
        self.assertNotIn("absolute_error_exact", report)
        self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
        self.add_release()
        self.history[34]["E"] = self.first[7]["B"] = "#N/A"
        self.assertEqual(self.run_check()["status"], "pending")

    def test_first_values_only_and_exact_error(self):
        self.add_release()
        result = self.run_check()
        self.assertEqual(result["status"], "scored")
        self.assertEqual(result["first_release_exact"], "74")
        self.assertEqual(
            result["absolute_error_exact"],
            dict(blend5="9841/6000", prior="8/5", mean30="721/300", blend25="2161/1200"),
        )
        self.history[34]["F"] = self.first[7]["C"] = self.first[7]["D"] = 80
        self.assertEqual(self.run_check(), result)

    def test_one_sided_or_disagreeing_tables_fail_without_output(self):
        for monthly, first in ((74, "#N/A"), ("#N/A", 74), (74, 76.3)):
            with self.subTest(monthly=monthly, first=first):
                self.add_release()
                self.history[34]["E"], self.first[7]["B"] = monthly, first
                self.write()
                with (
                    redirect_stdout(io.StringIO()) as out,
                    redirect_stderr(io.StringIO()),
                    self.assertRaises(SystemExit) as err,
                ):
                    tool.main(self.args)
                self.assertEqual(err.exception.code, 2)
                self.assertEqual(out.getvalue(), "")

    def test_missing_or_wrong_forecast_history_and_series(self):
        self.history[2]["C"] = 76.3
        self.history[3]["C"] = 76.5
        with self.assertRaisesRegex(ValueError, "history changed"):
            self.run_check()
        self.history[2]["C"] = self.history[3]["C"] = 76.4
        self.first[6]["B"] = 77
        with self.assertRaisesRegex(ValueError, "January 2026"):
            self.run_check()
        self.first[6]["B"] = 75.6
        self.first[1]["A"] = "A different series"
        with self.assertRaisesRegex(ValueError, "wrong series"):
            self.run_check()
        del self.history[2]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.run_check()

    def test_reject_incorrect_publication_timing_or_reused_file(self):
        self.add_release()
        self.history[34]["D"] = 74
        with self.assertRaisesRegex(ValueError, "premature"):
            self.run_check()
        del self.history[34]["D"]
        self.history[35] = {"A": "2027:02", "E": 76}
        with self.assertRaisesRegex(ValueError, "future observation"):
            self.run_check()
        del self.history[35], self.history[33]
        with self.assertRaisesRegex(ValueError, "preceding December"):
            self.run_check()
        with self.assertRaisesRegex(ValueError, "separate"):
            tool.check(self.archive, self.archive)
