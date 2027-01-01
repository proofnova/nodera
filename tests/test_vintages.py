"""Check vintage isolation, both primary blocks and the pinned public trial table."""

import csv
import hashlib
import io
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from nodera import vintages
from tools import study_vintages as study

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def constant():
    return {year: (50,) * 30 for year in vintages.VINTAGES}


def workbook(path, *, early=False, changed=False, missing=False):
    """Build a miniature archive with January rows and plausible Q4 release timing."""
    strings = []

    def shared(cell, label):
        strings.append(label)
        return f'<c r="{cell}" t="s"><v>{len(strings) - 1}</v></c>'

    def column(n):
        prefix, suffix = divmod(n - 1, 26)
        return (chr(64 + prefix) if prefix else "") + chr(65 + suffix)

    header = shared("A1", "DATE")
    for i, year in enumerate(vintages.VINTAGES):
        header += shared(f"{column(2 * i + 2)}1", f"RUC{(year - 1) % 100:02}Q4")
        header += shared(f"{column(2 * i + 3)}1", f"RUC{year % 100:02}Q1")
    body = f"<row>{header}</row>"
    for j in range(1956, 2026):
        row = j - 1954
        cells = shared(f"A{row}", f"{j}:01")
        for i, year in enumerate(vintages.VINTAGES):
            if j == year - 1 or (early and j == year):
                cells += f'<c r="{column(2 * i + 2)}{row}"><v>5</v></c>'
            if year - 29 <= j <= year and not (missing and j == 1956):
                rate = 6 if changed and j == 1956 else 5
                cells += f'<c r="{column(2 * i + 3)}{row}"><v>{rate}</v></c>'
            if j == year + 1:
                cells += shared(f"{column(2 * i + 3)}{row}", "#N/A")
        body += f"<row>{cells}</row>"
    with ZipFile(path, "w") as book:
        book.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<s>{s}</s>" for s in strings) + "</sst>")
        book.writestr("xl/worksheets/sheet1.xml", f"<worksheet><sheetData>{body}</sheetData></worksheet>")


class VintageTests(unittest.TestCase):
    def test_constant_ties_fail_and_trend_is_hand_computable(self):
        report = vintages.recount(vintages.trials(constant()))
        self.assertFalse(report["criterion_met"])
        for period in report["periods"].values():
            self.assertFalse(period["criterion_met"])
            self.assertEqual(period["comparisons"]["prior"]["ties"], 20)
        # Latest 7, latest five average 6, preceding five average 5, 30-year mean 4.
        self.assertEqual(
            vintages.forecast(70, 300, 250, 1200),
            (Fraction(25, 4), 7, 4, Fraction(133, 20)),
        )

    def test_target_and_all_later_revisions_cannot_change_the_forecast(self):
        before = constant()
        original = list(csv.DictReader(io.StringIO(vintages.trials(before))))
        for t in (1986, 2005, 2006, 2025):
            revised = {year: (80,) * 30 if year >= t else row for year, row in before.items()}
            rows = list(csv.DictReader(io.StringIO(vintages.trials(revised))))
            index = t - 1986
            self.assertEqual(rows[:index], original[:index])
            for name in vintages.METHODS:
                self.assertEqual(rows[index][name], original[index][name])
            self.assertNotEqual(rows[index]["first_release"], original[index]["first_release"])
            if t < 2025:
                self.assertNotEqual(rows[index + 1]["blend"], original[index + 1]["blend"])

    def test_ties_and_descriptive_method_do_not_rescue_or_veto(self):
        errors = [dict(blend=1, prior=2, mean30=3, ensemble=0) for _ in range(20)]
        self.assertTrue(vintages._period(errors)["criterion_met"])
        errors[0]["blend"] = 21
        self.assertFalse(vintages._period(errors)["criterion_met"])

    def test_reject_gaps_bad_dates_and_inconsistent_predictions(self):
        panel = constant()
        raw = vintages.trials(panel)
        del panel[1998]
        with self.assertRaises(ValueError):
            vintages.trials(panel)
        for bad in (
            raw.replace("1986Q1", "1987Q1", 1),
            raw.replace(",50,250,", ",51,250,", 1),
            raw.replace(",5,5,5,5,5", ",5,5,5,5,6", 1),
            raw.replace(",5,5,5,5,5", ",5,5,5,5,1/0", 1),
            raw + raw.splitlines()[-1],
            "\n".join(raw.splitlines()[:-1]),
        ):
            with self.assertRaises(ValueError):
                vintages.recount(bad)

    def test_updated_file_still_requires_frozen_values_and_release_timing(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "fixture.xlsx"
        workbook(path)
        with self.assertRaisesRegex(ValueError, "workbook SHA"):
            study.read_panel(path)
        panel = "".join(f"{y},{j},50\n" for y in vintages.VINTAGES for j in range(y - 29, y + 1))
        with patch.object(vintages, "PANEL", hashlib.sha256(panel.encode()).hexdigest()):
            self.assertEqual(study.read_panel(path, allow_updated=True), constant())
            for flag, error in (
                ("early", "prior Q4"),
                ("missing", "missing January"),
                ("changed", "panel changed"),
            ):
                workbook(path, **{flag: True})
                with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, error):
                    study.read_panel(path, allow_updated=True)

    def test_cli_no_overwrite_or_changed_reports(self):
        root = Path(self.enterContext(TemporaryDirectory())) / "out"
        args = ["--archive", "dummy.xlsx"]
        with (
            patch.object(study, "read_panel", return_value=constant()),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(study.main(args + ["--out", str(root)]), 0)
            self.assertEqual(study.main(args + ["--check", str(root)]), 0)
            with self.assertRaises(SystemExit):
                study.main(args + ["--out", str(root)])
            (root / "summary.json").write_bytes(b"edited")
            with self.assertRaises(SystemExit):
                study.main(args + ["--check", str(root)])

    def test_pinned_recount_and_single_failed_block(self):
        data = vintages.verify(REPORTS)
        self.assertEqual(data["targets"], 40)
        self.assertFalse(data["criterion_met"])
        first, last = data["periods"].values()
        self.assertFalse(first["criterion_met"])
        self.assertEqual(first["mae_exact"]["blend"], "4121/8000")
        self.assertTrue(last["criterion_met"])
        self.assertEqual(last["mae_exact"]["blend"], "1761/2000")
        root = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(REPORTS / "vintages", root / "vintages")
        for name in ("summary.json", "trials.csv"):
            path = root / "vintages" / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                vintages.verify(root)
            path.write_bytes(original)
