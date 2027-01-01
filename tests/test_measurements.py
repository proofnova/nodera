"""Check the grouping, refitting, baselines and registered measurement decisions."""

import csv
import io
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import laws, measurements
from tools import study_measurements as study

REPORTS = Path(__file__).resolve().parents[1] / "reports"
DIRECTORY = REPORTS / "measurements"


class MeasurementsTests(unittest.TestCase):
    def test_filter_and_input_only_partition(self):
        text = "x,y,z,carat\n3.92,4.01,2.5,0.2\n3.93,4,2.5,0.3\n0,4,1,2\n3,0,1,2\n3,4,-1,2\n5,58.9,31.8,4\n"
        rows = list(study.observations("diamonds", text))
        self.assertEqual(rows, [((3.965, 2.5), 0.2), ((3.965, 2.5), 0.3), ((31.95, 31.8), 4)])
        rows.extend(((i, 5), i + 1) for i in range(1, 18))
        folds = study.partition(rows)
        expected = [{x for x, _ in fold} for fold in folds]
        self.assertEqual([len(g) for g in expected], [4, 4, 4, 4, 3])
        self.assertEqual(len(set.union(*expected)), sum(map(len, expected)))
        self.assertCountEqual([row for fold in folds for row in fold], rows)
        changed = study.partition([(x, y + 10) for x, y in reversed(rows)])
        self.assertEqual([{x for x, _ in fold} for fold in changed], expected)

    def test_ols_includes_intercept_and_continuous_fit_can_use_off_grid_powers(self):
        pairs = [(1, 1), (2, 3), (3, 2), (4, 4)]
        plain = study.regression([((x, z), 9 + 2 * x - z) for x, z in pairs], logarithmic=False)
        self.assertAlmostEqual(plain((1, 15)), -4)
        logged = study.regression([((x, z), 9 * x**1.23 * z**0.12) for x, z in pairs], logarithmic=True)
        self.assertAlmostEqual(logged((5, 2)), 9 * 5**1.23 * 2**0.12)
        with self.assertRaises(ValueError):
            study.regression([((1, 1), 2), ((2, 2), 3)], logarithmic=False)

    def test_both_domains_hold_out_the_same_fold_and_calibrate_only_on_training(self):
        pairs = [(i, j) for i in range(1, 7) for j in range(1, 5)]
        samples = {
            "trees": [((x, z), 2 * x**2 * z) for x, z in pairs],
            "diamonds": [((x, z), 3 * x * z**2) for x, z in pairs],
        }
        with (
            patch.object(laws, "best", wraps=laws.best) as fit,
            patch.object(laws, "calibrate", wraps=laws.calibrate) as calibrate,
        ):
            rows = study.evaluate(samples)
        self.assertEqual(len(rows), 10)
        self.assertEqual((fit.call_count, calibrate.call_count), (10, 10))
        for row, local, refit in zip(rows, fit.call_args_list, calibrate.call_args_list, strict=True):
            sample = samples[row["domain"]]
            test = study.partition(sample)[row["fold"]]
            training = [r for r in sample if r not in test]
            self.assertCountEqual(local.args[0], training)
            self.assertCountEqual(refit.args[0], training)
            self.assertEqual(refit.args[1], (2, 4) if row["domain"] == "trees" else (4, 2))
            self.assertLess(row["local_mae"], 1e-10)
            self.assertGreater(row["transfer_mae"], 0.1)

    def test_weighting_and_thresholds(self):
        rows = [
            dict(domain=k, groups=1, test=n, local_sum=5, transfer_sum=5.5, linear_sum=8, continuous_sum=4)
            for k in measurements.DOMAINS
            for n in (1, 9)
        ]
        result = measurements.summarize(rows)
        self.assertTrue(result["transfer_met"])
        self.assertEqual(result["domains"]["trees"]["mae"]["local"], 1)
        rows[0]["transfer_sum"] += 0.0001
        result = measurements.summarize(rows)
        self.assertTrue(result["criterion_met"])
        self.assertFalse(result["transfer_met"])
        rows[0]["linear_sum"] = 2
        self.assertFalse(measurements.summarize(rows)["criterion_met"])

    def test_reject_wrong_peer_missing_groups_or_altered_error(self):
        text = (DIRECTORY / "trials.csv").read_text(encoding="utf-8")
        for key, value in (
            ("peer_a", "-3"),
            ("groups", "0"),
            ("test", "1"),
            ("linear_sum", "nan"),
            ("local_mae", "6"),
            ("a", "2.3"),
        ):
            rows = list(csv.DictReader(io.StringIO(text)))
            rows[0][key] = value
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=measurements.COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
            with self.subTest(key=key), self.assertRaises(ValueError):
                measurements.recount(buf.getvalue())
        with self.assertRaises(ValueError):
            measurements.recount(text.rsplit("\n", 2)[0])

    def test_source_must_match_before_fitting(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        (folder / "trees.csv").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            study.generate(folder)

    def test_public_files_and_decisions(self):
        result = measurements.verify(REPORTS)
        self.assertTrue(result["criterion_met"])
        self.assertFalse(result["transfer_met"])
        self.assertTrue(result["kepler_met"])
        self.assertEqual(result["planets"]["Uranus"]["distinct_codes"], 29)
        self.assertEqual(result["planets"]["Uranus"]["rows"], 30)
        trees, diamonds = (result["domains"][name] for name in measurements.DOMAINS)
        self.assertEqual((trees["rows"], diamonds["rows"], diamonds["excluded"]), (31, 53920, 20))
        self.assertAlmostEqual(trees["mae"]["local"], 1.94649275)
        self.assertGreater(diamonds["mae"]["local"], diamonds["mae"]["continuous"])
        self.assertTrue(diamonds["transfer_met"])
        self.assertFalse(trees["transfer_met"])
        root = Path(self.enterContext(TemporaryDirectory()))
        folder = root / "measurements"
        shutil.copytree(DIRECTORY, folder)
        for name in ("summary.json", "satellites.csv", "trials.csv"):
            path = folder / name
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "changed"):
                measurements.verify(root)
            path.write_bytes(data)
