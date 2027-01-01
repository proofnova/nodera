"""Exercise the frozen forecast and replay safeguards with invented annual series."""

import csv
import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import ensemble
from tools import study_ensemble as study
from tools import study_history


def _series():
    return {year: Fraction((year * 7) % 23 - 11, 100) for year in ensemble.YEARS}


class ForecastTests(unittest.TestCase):
    def test_constant_series_ties_and_linear_series_half_slope(self):
        rows = ensemble.replay(dict.fromkeys(ensemble.YEARS, Fraction(-3, 2)))
        self.assertEqual(len(rows), 100)
        for _, pred, choice, target in rows:
            self.assertEqual(set(pred.values()), {target})
            self.assertEqual(choice, 1)
        cell = ensemble._block(rows, 1971)
        self.assertFalse(cell["beats_both"])
        self.assertTrue(all(c["equal"] == 25 for c in cell["comparisons"].values()))

        rows = ensemble.replay({y: y - 1880 for y in ensemble.YEARS})
        year, pred, choice, observed = rows[0]
        self.assertEqual((year, choice, observed), (1921, 1, 41))
        self.assertEqual((pred["mean_1"], pred["mean_5"]), (40, 38))
        self.assertEqual((pred["damped"], pred["ensemble"]), (Fraction(79, 2), Fraction(159, 4)))
        cell = ensemble._block(rows, 1996)
        self.assertEqual(cell["ensemble_mae_exact"], "5/4")
        self.assertEqual(cell["comparisons"]["mean_1"]["difference_exact"], "1/4")
        self.assertEqual(cell["comparisons"]["mean_1"]["ensemble_larger"], 25)
        self.assertEqual(cell["comparisons"]["mean_30"]["ensemble_smaller"], 25)

    def test_suffix_invariance_and_updated_next_forecast(self):
        series = _series()
        before = ensemble.replay(series)
        for cutoff in (*ensemble.STARTS, 2019, 2020):
            after = ensemble.replay({y: x + (100 if y >= cutoff else 0) for y, x in series.items()})
            index = cutoff - 1921
            with self.subTest(cutoff=cutoff):
                self.assertEqual(before[:index], after[:index])
                self.assertEqual(before[index][:3], after[index][:3])
                self.assertNotEqual(before[index][3], after[index][3])
                if cutoff < 2020:
                    self.assertNotEqual(before[index + 1][1]["ensemble"], after[index + 1][1]["ensemble"])

    def test_references_reproduce_the_original_coordinator(self):
        series = _series()
        expected = study_history.replay(series)
        for row, old in zip(ensemble.replay(series), expected, strict=True):
            year, forecasts, choice, value = row
            self.assertEqual((year, choice, value), (old[0], old[2], old[3]))
            self.assertEqual(forecasts["coordinator"], old[1][choice])
            for n, mean in old[1].items():
                self.assertEqual(forecasts[f"mean_{n}"], mean)

    def test_only_primary_cells_decide_and_either_reference_can_veto(self):
        def sample(year):
            pred = dict.fromkeys(ensemble.COMPARATORS, 2)
            pred.update(ensemble=1 if year >= 1971 else 3, mean_5=0, coordinator=0)
            return year, pred, 5, 0

        data = {k: [sample(y) for y in range(1921, 2021)] for k in ensemble.SERIES}
        result = ensemble._summarize(data)
        self.assertEqual((result["primary_cells"], result["passed_cells"]), (8, 8))
        self.assertTrue(result["criterion_met"])
        for reference in ("mean_1", "mean_30"):
            # Force an exact tie in just the final cell of one series.
            for _, pred, _, _ in data["south"][-25:]:
                pred[reference] = 1
            result = ensemble._summarize(data)
            self.assertEqual(result["passed_cells"], 7)
            self.assertFalse(result["criterion_met"])
            self.assertFalse(result["series"]["south"]["criterion_met"])
            for _, pred, _, _ in data["south"][-25:]:
                pred[reference] = 2
        data["north"].pop()
        with self.assertRaises(ValueError):
            ensemble._summarize(data)


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        history = "year,anomaly_c\n" + "".join(f"{y},-0.23\n" for y in ensemble.YEARS)
        transfer = "year,north_c,south_c,atlantic_hurricanes\n" + "".join(
            f"{y},0.01,-1.00,{y % 6}\n" for y in ensemble.YEARS
        )
        pins = {}
        for name, data in (("history", history), ("transfer", transfer)):
            directory = self.root / name
            directory.mkdir()
            (directory / "annual.csv").write_bytes(data.encode())
            pins[name] = hashlib.sha256(data.encode()).hexdigest()
        self.enterContext(patch.object(ensemble, "INPUTS", pins))
        self.enterContext(patch.object(study, "REPORTS", self.root))
        self.enterContext(patch.object(study, "PROGRAMS", "a" * 40))

    def test_offline_commands_replay_exact_rows_and_reject_changes(self):
        folder = self.root / "ensemble"
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(study.main(["--out", str(folder)]), 0)
            self.assertEqual(study.main(["--check", str(folder)]), 0)
        self.assertEqual(
            [json.loads(line)["mode"] for line in output.getvalue().splitlines()], ["generated", "verified"]
        )
        summary = json.loads((folder / "summary.json").read_bytes())
        self.assertEqual((summary["rows"], summary["primary_cells"]), (400, 8))
        self.assertFalse(summary["criterion_met"])
        rows = list(csv.DictReader(io.StringIO((folder / "predictions.csv").read_text())))
        self.assertEqual(len(rows), 400)
        self.assertEqual(rows[0]["ensemble_exact"], "-23/100")
        self.assertEqual(len({(r["series"], r["year"]) for r in rows}), 400)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            study.main(["--out", str(folder)])
        with patch.object(ensemble, "_published", return_value=summary):
            self.assertEqual(ensemble.verify(self.root), summary)
            for path in folder.iterdir():
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                with (
                    self.subTest(path=path.name),
                    self.assertRaisesRegex(ValueError, "published file changed"),
                ):
                    ensemble.verify(self.root)
                path.write_bytes(original)

    def test_input_pins_and_order_even_when_digest_is_updated(self):
        path = self.root / "history" / "annual.csv"
        original = path.read_bytes()
        path.write_bytes(original.replace(b"0.23", b"0.33"))
        with self.assertRaisesRegex(ValueError, "published file changed"):
            study.generate()
        for altered in (
            original.replace(b"1945,-0.23\n", b""),
            original.replace(b"1945,", b"1946,"),
            original.replace(b"0.23", b"nan"),
            original.replace(b"year,", b"index,"),
        ):
            path.write_bytes(altered)
            ensemble.INPUTS["history"] = hashlib.sha256(altered).hexdigest()
            with self.assertRaises(ValueError):
                study.generate()
