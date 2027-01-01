"""Check the retrospective GISTEMP replay without network access or downloaded files."""

import csv
import hashlib
import json
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import academy
from tools import study_history as study

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "reports" / "history"


def _rows(name):
    with (PUBLISHED / name).open(encoding="ascii", newline="") as stream:
        return list(csv.DictReader(stream))


class HistoricalForecastTests(unittest.TestCase):
    def test_original_column_selection_and_integrity(self):
        # Deliberately misleading neighboring columns and missing data outside the study period.
        source = (
            b"Land-Ocean: Global Means\nYear,Dec,J-D,D-N\n"
            + b"".join(f"{y},1.00,-.17,.88\n".encode() for y in range(1880, 2021))
            + b"2021,***,***,***\n"
        )
        self.assertEqual(study._parse(source, True), dict.fromkeys(range(1880, 2021), Fraction(-17, 100)))
        for replacement in (b"", b"1880,1.00,-.17,.88\n" * 2, b"1880,1.00,***,.88\n"):
            with self.assertRaises(ValueError):
                study._parse(source.replace(b"1880,1.00,-.17,.88\n", replacement), True)
        with self.assertRaises(ValueError):
            study._parse(source.replace(b"J-D", b"MAM"), True)
        with self.assertRaises(ValueError):
            study._parse(source.replace(b"D-N", b"J-D"), True)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "changed.csv"
            path.write_bytes(source)
            output = Path(tmp) / "results"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                study.study(output, source=path)
            path.write_bytes((PUBLISHED / "annual.csv").read_bytes().replace(b"-0.17", b"-0.16", 1))
            with patch.object(study, "ANNUAL", path), self.assertRaisesRegex(ValueError, "SHA-256"):
                study.study(output)
            self.assertFalse(output.exists())

    def test_linear_example_exact_ties_and_strict_primary_criterion(self):
        linear = {y: Fraction(y - 1880) for y in range(1880, 2021)}
        year, predictions, choice, value = study.replay(linear)[0]
        self.assertEqual((year, choice, value), (1921, 1, 41))
        self.assertEqual(predictions, {1: 40, 5: 38, 10: Fraction(71, 2), 30: Fraction(51, 2)})
        equal = study.replay(dict.fromkeys(linear, Fraction(2, 3)))
        self.assertTrue(all(choice == 1 for _, _, choice, _ in equal))
        self.assertFalse(study._block(equal, 1921, 1970)["criterion_met"])
        with self.assertRaises(ValueError):
            study.replay(dict(reversed(list(linear.items()))))

    def test_current_and_future_values_cannot_affect_the_boundary_prediction(self):
        series = study._load()
        expected = study.replay(series)
        for year in range(1971, 2021):
            series[year] += 5
        altered = study.replay(series)
        self.assertEqual(expected[:50], altered[:50])
        self.assertEqual(expected[50][:3], altered[50][:3])
        self.assertEqual(expected[50][0], 1971)
        self.assertEqual(expected[50][2], 5)
        self.assertNotEqual(expected[50][-1], altered[50][-1])
        self.assertNotEqual(expected[51][1], altered[51][1])

    def test_independent_integer_replay_from_published_annual_observations(self):
        annual = _rows("annual.csv")
        self.assertEqual([int(r["year"]) for r in annual], list(range(1880, 2021)))
        # Forecasts are integers in units of 1/3000 C, since each window divides 30.
        cents = {int(r["year"]): int(Fraction(r["anomaly_c"]) * 100) for r in annual}

        def estimate(y, n):
            return sum(cents[t] for t in range(y - n, y)) * (30 // n)

        published = _rows("forecasts.csv")
        self.assertEqual([int(r["year"]) for r in published], list(range(1921, 2021)))
        results = json.loads((PUBLISHED / "results.json").read_text(encoding="ascii"))
        self.assertEqual(len(results["blocks"]), 2)
        for idx, first in enumerate((1921, 1971)):
            errors = {n: [] for n in (1, 5, 10, 30)}
            selected = []
            choices = []
            for y in range(first, first + 50):
                row = published[y - 1921]
                scores = {
                    n: sum(abs(estimate(t, n) - 30 * cents[t]) for t in range(y - 10, y)) for n in errors
                }
                winner = min(scores, key=lambda n: (scores[n], n))
                choices.append(winner)
                self.assertEqual(int(row["choice_years"]), winner)
                self.assertEqual(Fraction(row["observed_c"]), Fraction(cents[y], 100))
                self.assertEqual(Fraction(row["coordinator_exact"]), Fraction(estimate(y, winner), 3000))
                self.assertEqual(Fraction(row["mean_30_exact"]), Fraction(estimate(y, 30), 3000))
                for n in errors:
                    self.assertAlmostEqual(float(row[f"mean_{n}_c"]), estimate(y, n) / 3000, places=11)
                    errors[n].append(abs(estimate(y, n) - 30 * cents[y]))
                selected.append(errors[winner][-1])
            block = results["blocks"][idx]
            self.assertEqual((block["first_year"], block["last_year"]), (first, first + 49))
            self.assertEqual(Fraction(block["coordinator_mae_c_exact"]), Fraction(sum(selected), 150000))
            for n, values in errors.items():
                baseline = block["fixed_windows"][str(n)]
                self.assertEqual(Fraction(baseline["mae_c_exact"]), Fraction(sum(values), 150000))
                self.assertEqual(baseline["years_selected"], choices.count(n))
                gaps = [a - b for a, b in zip(selected, values, strict=True)]
                self.assertEqual(baseline["coordinator_smaller"], sum(g < 0 for g in gaps))
                self.assertEqual(baseline["equal"], gaps.count(0))
                self.assertEqual(baseline["coordinator_larger"], sum(g > 0 for g in gaps))
                self.assertEqual(baseline["coordinator_lower_mae"], sum(gaps) < 0)
            passed = all(sum(selected) < sum(errors[n]) for n in (1, 30))
            self.assertEqual(block["criterion_met"], passed)
        self.assertEqual([b["criterion_met"] for b in results["blocks"]], [False, True])
        self.assertFalse(results["criterion_met"])

    def test_offline_reproduction_notebook_and_frozen_inputs(self):
        note = academy.read(ROOT / "examples" / "history-notebook.json")
        self.assertEqual(note["sources"], ["nasa-gistemp", "nasa-validation"])
        self.assertEqual(academy.review(note, academy.catalog())["status"], "proposal")
        protocol = (ROOT / "docs" / "history-protocol.md").read_text(encoding="utf-8")
        self.assertIn(study.NASA_SHA, protocol)
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "replay"
            result = study.study(out)
            self.assertEqual(result["protocol_commit"], "8413123f822b1e104c82d8d4abd8e19c3b1493d5")
            for name in ("annual.csv", "forecasts.csv", "results.json"):
                self.assertEqual(
                    (out / name).read_bytes(), (PUBLISHED / name).read_bytes().replace(b"\r\n", b"\n")
                )
            self.assertEqual(
                hashlib.sha256((out / "forecasts.csv").read_bytes()).hexdigest(), result["forecasts_sha256"]
            )
            with self.assertRaises(FileExistsError):
                study.study(out)
