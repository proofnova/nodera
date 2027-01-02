"""Reproduce the held-out series and check the two release tables independently."""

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

from nodera import replication as study
from tools import study_replication as tool

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def constant():
    return {y: (800,) * len(study.years(y)) for y in study.VINTAGES}


def pack(path, sheet, rows):
    strings = []
    xml = []
    for i, row in rows.items():
        cells = []
        for column, value in row.items():
            kind = "n"
            if isinstance(value, str):
                strings.append(value)
                kind, value = "s", len(strings) - 1
            cells.append(f'<c r="{column}{i}" t="{kind}"><v>{value}</v></c>')
        xml.append(f'<row r="{i}">{"".join(cells)}</row>')
    with ZipFile(path, "w") as book:
        book.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<s>{s}</s>" for s in strings) + "</sst>")
        book.writestr(
            f"xl/worksheets/sheet{sheet}.xml", f"<worksheet><sheetData>{''.join(xml)}</sheetData></worksheet>"
        )


def fixture(archive, releases, issue=""):
    histories = {1: {"A": "DATE"}}
    first = {5: {"A": "Date", "B": "First", "C": "Second"}}
    data = {}
    for i, y in enumerate(study.VINTAGES):
        a, b = divmod(i, 26)
        suffix = chr(65 + b)
        jan, feb = chr(66 + 2 * a) + suffix, chr(67 + 2 * a) + suffix
        histories[1].update({jan: f"CUM{y % 100:02}M1", feb: f"CUM{y % 100:02}M2"})
        data[f"{y - 1}:12"] = {jan: 79}
        for j in study.years(y):
            data.setdefault(f"{j}:01", {})[feb] = 80
        first[i + 6] = {"A": f"{y}:01", "B": 80, "C": 81}
        if i == 0:
            if issue == "early":
                data[f"{y}:01"][jan] = 80
            if issue == "late":
                data[f"{y}:02"] = {feb: 80}
            if issue == "missing":
                del data["1957:01"][feb]
            if issue == "change":
                data["1957:01"][feb] = 78
            if issue == "revision":
                first[6]["B"] = 81
    for i, (date, cells) in enumerate(sorted(data.items()), 2):
        histories[i] = {"A": date, **cells}
    pack(archive, 1, histories)
    pack(releases, 2, first)


class ReplicationTests(unittest.TestCase):
    def test_constant_ties_fail_and_two_blends_are_exact(self):
        result = study.recount(study.trials(constant()))
        self.assertFalse(result["criterion_met"])
        self.assertEqual([p["comparisons"]["prior"]["ties"] for p in result["periods"].values()], [19, 20])
        self.assertEqual(study.forecast(800, 21000), (Fraction(159, 2), 80, 70, Fraction(155, 2)))
        rows = [dict(blend5=Fraction(1), prior=2, mean30=3, blend25=0)] * 19
        self.assertTrue(study._period(rows)["criterion_met"])

    def test_target_outcomes_and_future_revisions_do_not_change_predictions(self):
        panel = constant()
        original = list(csv.DictReader(io.StringIO(study.trials(panel))))
        self.assertNotIn(1998, study.TARGETS)
        for target in (1987, 1997, 1999, 2006, 2007, 2026):
            revised = {y: (720,) * len(row) if y >= target else row for y, row in panel.items()}
            changed = list(csv.DictReader(io.StringIO(study.trials(revised))))
            k = study.TARGETS.index(target)
            self.assertEqual(original[:k], changed[:k])
            for method in study.METHODS:
                self.assertEqual(original[k][method], changed[k][method])
            self.assertNotEqual(original[k]["first_release_tenths"], changed[k]["first_release_tenths"])
        panel[1997] += (720,)
        with self.assertRaisesRegex(ValueError, "coverage"):
            study.trials(panel)

    def test_reject_wrong_dates_gaps_predictions_and_discontinuous_releases(self):
        raw = study.trials(constant())
        for invalid in (
            raw.replace("1987M2", "1986M2", 1),
            raw.replace("1999,", "1998,", 1),
            raw.replace(",24000,", ",23000,", 1),
            raw.replace(",800\n", ",810\n", 1),
            raw.replace(",800,", ",+800,", 1),
            raw + raw.splitlines()[-1],
            "\n".join(raw.splitlines()[:-1]),
        ):
            with self.assertRaises(ValueError):
                study.recount(invalid)

    def test_updated_workbooks_require_matching_releases_and_panel(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        archive, releases = root / "history.xlsx", root / "first.xlsx"
        fixture(archive, releases)
        with self.assertRaisesRegex(ValueError, "workbook SHA"):
            tool.read_panel(archive, releases)
        lines = "".join(f"{y},{j},800\n" for y in study.VINTAGES for j in study.years(y))
        with patch.object(study, "PANEL", hashlib.sha256(lines.encode()).hexdigest()):
            self.assertEqual(tool.read_panel(archive, releases, True), constant())
            for issue, message in (
                ("early", "premature"),
                ("late", "future"),
                ("missing", "coverage"),
                ("change", "panel changed"),
                ("revision", "first release mismatch"),
            ):
                fixture(archive, releases, issue)
                with self.subTest(issue=issue), self.assertRaisesRegex(ValueError, message):
                    tool.read_panel(archive, releases, True)

    def test_generate_then_check_and_reject_overwrite(self):
        out = Path(self.enterContext(TemporaryDirectory())) / "study"
        options = ["--archive", "archive.xlsx", "--releases", "first.xlsx"]
        with (
            patch.object(tool, "read_panel", return_value=constant()),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(tool.main(options + ["--out", str(out)]), 0)
            self.assertEqual(tool.main(options + ["--check", str(out)]), 0)
            with self.assertRaises(SystemExit):
                tool.main(options + ["--out", str(out)])
            (out / "trials.csv").write_bytes(b"changed")
            with self.assertRaises(SystemExit):
                tool.main(options + ["--check", str(out)])

    def test_pinned_replay_both_blocks_and_faster_reversion(self):
        result = study.verify(REPORTS)
        self.assertTrue(result["criterion_met"])
        self.assertEqual(result["targets"], 39)
        for block, exact in zip(result["periods"].values(), ("87249/38000", "42697/24000"), strict=True):
            self.assertEqual(block["mae_exact"]["blend5"], exact)
            self.assertLess(block["mae"]["blend25"], block["mae"]["blend5"])
        root = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(REPORTS / "replication", root / "replication")
        for filename in ("trials.csv", "summary.json"):
            path = root / "replication" / filename
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                study.verify(root)
            path.write_bytes(data)
