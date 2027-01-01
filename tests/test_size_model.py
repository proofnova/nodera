"""Test the closed form, CLI veto and independent external score."""

import csv
import io
import math
import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import academy, laws, scalinglaw, size_model, sprint

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
LESSON = {"version": 1, "powers_twice": [4, 2]}


def example():
    return academy.read(ROOT / "examples/size.json")


class SizeModelTests(unittest.TestCase):
    def test_analytic_fit_has_zero_objective_gradient(self):
        rows = example()["train"]
        s, t, c = model = size_model.fit(rows, (2, 1))
        residuals = [
            (math.log(y) - size_model.log_prediction(model, (a, b)), math.log(a), math.log(b / a))
            for (a, b), y in rows
        ]
        self.assertAlmostEqual(sum(e for e, _, _ in residuals), 0)
        self.assertAlmostEqual(sum(e * x for e, x, _ in residuals), s - 3)
        self.assertAlmostEqual(sum(e * h for e, _, h in residuals), 0.5 * (t - 0.5))
        self.assertAlmostEqual(size_model.predict(model, [3, 5]), math.exp(c) * 3 ** (s - t) * 5**t)

    def test_unit_changes_rescale_predictions_and_leave_exponents_alone(self):
        sample = example()
        shifted = {
            key: [[[x * 10, h / 5], y * 1000] for (x, h), y in sample[key]] for key in ("train", "validation")
        }
        shifted["queries"] = [[x * 10, h / 5] for x, h in sample["queries"]]
        first = size_model.assess(sample, LESSON, 0.05)
        second = size_model.assess(shifted, LESSON, 0.05)
        for key in ("size_exponent", "shape_exponent", "validation_max_log_error"):
            self.assertAlmostEqual(first[key], second[key])
        self.assertEqual(len(first["predictions"]), 2)
        for a, b in zip(first["predictions"], second["predictions"], strict=True):
            self.assertAlmostEqual(a * 1000, b)

    def test_unseen_queries_and_validation_cannot_tune_the_fit(self):
        data = example()
        held = size_model.assess(data, LESSON, 0.01)
        self.assertEqual((held["status"], held["predictions"]), ("abstained", []))
        self.assertNotIn("powers", held)
        ok = size_model.assess(data, LESSON, 0.05)
        data["validation"][0][1] *= 1.1
        data["queries"] = [[35, 14]]
        again = size_model.assess(data, LESSON, 0.25)
        self.assertNotEqual(ok["validation_max_log_error"], again["validation_max_log_error"])
        self.assertEqual(ok["powers"], again["powers"])
        self.assertEqual(ok["log_scale"], again["log_scale"])

    def test_wrong_schema_invalid_inputs_and_duplicate_queries(self):
        for invalid in (
            None,
            dict(LESSON, raw=True),
            dict(LESSON, powers_twice=[-2, 2]),
            dict(LESSON, powers_twice=[True, 3]),
        ):
            with self.assertRaises(ValueError):
                size_model.assess(example(), invalid, 0.1)
        for value in (math.nan, math.inf, True, 0, -1, 2):
            with self.assertRaises(ValueError):
                size_model.assess(example(), LESSON, value)
        data = example()
        with self.assertRaises(ValueError):
            size_model.assess(dict(data, queries=[data["validation"][0][0]]), LESSON, 0.1)
        with self.assertRaises(ValueError):
            size_model.assess(dict(data, train=[[[z, 2 * z], z] for z in range(1, 6)]), LESSON, 0.1)

    def test_prior_from_cli_example(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "donor.json"
            lesson = laws.discover(academy.read(ROOT / "examples/rule-donor.json"))["lesson"]
            self.assertEqual(lesson, LESSON)
            academy.save(path, lesson)
            output = size_model.run(Namespace(data=ROOT / "examples/size.json", lesson=path, max_error=0.05))
            self.assertEqual([round(n, 2) for n in output["predictions"]], [230.71, 591.08])

    def test_prior_failure_remains_distinct_from_new_study(self):
        report = scalinglaw.verify(REPORTS)
        self.assertTrue(report["criterion_met"])
        self.assertEqual(report["settings"], 32)
        old, new = report["retrospective_only"], report["external"]
        self.assertEqual((old["observations"], new["observations"]), (4175, 342))
        self.assertEqual(new["comparisons"]["local"]["wins"], 70)
        self.assertEqual(new["comparisons"]["local"]["winning_folds"], 5)
        self.assertGreater(old["mae"]["selected"], old["mae"]["local"])
        self.assertLess(new["mae"]["soft"], new["mae"]["fixed"])

    def test_reordered_cells_missing_settings_and_changed_prior_are_rejected(self):
        table = (REPORTS / "scalinglaw/trials.csv").read_text()
        grid = (REPORTS / "scalinglaw/settings.csv").read_text()
        earlier = (REPORTS / "adaptation/trials.csv").read_text()
        bad_grid = grid.splitlines(keepends=True)
        bad_grid[3] = bad_grid[4]
        old = next(csv.DictReader(io.StringIO(earlier)))
        for a, b, c in (
            (table.replace("abalone,0,0", "abalone,0,1", 1), grid, earlier),
            (table, "".join(bad_grid), earlier),
            (table, grid, earlier.replace(old["local_sum"], "1.5", 1)),
            (table + table, grid, earlier),
        ):
            with self.assertRaises(ValueError):
                scalinglaw.recount(a, b, c)


class SprintTests(unittest.TestCase):
    def test_normal_renderer_verifies_bound_and_exact_recipes(self):
        for family in ("mixed", "layered"):
            with self.subTest(family=family):
                record = sprint.build(family, 42)
                self.assertEqual(record, sprint.build(family, 42, reference=True))
                self.assertTrue(record["goal_reached"])
                self.assertEqual(record["attempts"], sum(record["sizes"]))
                self.assertLessEqual(record["attempts"], 4608)
                self.assertEqual(record["solved"], len(record["recipes"]))

    def test_verified_file_and_alterations(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "work.json"
            args = Namespace(seed=240001, family="mixed", out=path, check=None)
            first = sprint.run(args)
            self.assertEqual(first["solved"], 33)
            with self.assertRaises(FileExistsError):
                sprint.run(args)
            replay = Namespace(seed=None, family=None, out=None, check=path)
            self.assertEqual(sprint.run(replay), dict(first, replayed=True))
            packet = academy.read(path)
            packet["recipes"][0]["steps"] += 1
            path.unlink()
            academy.save(path, packet)
            with self.assertRaises(ValueError):
                sprint.run(replay)

    def test_invalid_world_and_seed_rejected(self):
        for family, seed in (("invalid", 42), ("layered", True), ("mixed", 2**53)):
            with self.assertRaises(ValueError):
                sprint.build(family, seed)
