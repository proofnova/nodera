"""Verify the published summary against the model and the study's paired comparisons."""

import csv
import io
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import study_commons as study

PUBLISHED = Path(__file__).resolve().parents[1] / "reports" / "commons" / "study"


def read_rows(directory):
    with (directory / "commons-study.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


class CommonsStudyTests(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(TemporaryDirectory())) / "study"

    def test_parallel_run_replays_the_first_two_published_seeds_without_private_files(self):
        study.study(2, 2, self.out)
        self.assertEqual({p.name for p in self.out.iterdir()}, {"study.md", "commons-study.csv"})
        rows = read_rows(self.out)
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows, read_rows(PUBLISHED)[:8])
        first = rows[1]
        self.assertEqual(first["arm"], "local")
        self.assertEqual(int(first["commons_gain"]), int(rows[0]["served"]) - int(first["served"]))
        self.assertEqual(int(first["villages_worse"]), 2)
        self.assertEqual(first["learned"], rows[0]["learned"])
        self.assertEqual(first["reused"], rows[0]["reused"])
        self.assertEqual(first["drought_need"], str(int(first["need"]) // 6))
        self.assertEqual(int(first["drought_sent"]), 0)
        self.assertNotIn(str(self.out), (self.out / "study.md").read_text(encoding="utf-8"))

    def test_published_tables_keep_all_seeds_and_aggregate_negative_results(self):
        rows = read_rows(PUBLISHED)
        self.assertEqual(
            [(int(r["seed"]), r["arm"]) for r in rows],
            [(i, arm) for i in range(1, 65) for arm in study.LABELS],
        )
        report = (PUBLISHED / "study.md").read_text(encoding="utf-8")
        for arm in ("local", "independent", "fresh"):
            selected = [r for r in rows if r["arm"] == arm]
            gaps = [int(r["commons_gain"]) for r in selected]
            losses = [int(r["villages_worse"]) for r in selected]
            for shared, compared, gap in zip(rows[::4], selected, gaps, strict=True):
                self.assertEqual(int(shared["served"]) - int(compared["served"]), gap)
                self.assertEqual(shared["need"], compared["need"])
                self.assertEqual(shared["drought_need"], compared["drought_need"])
            self.assertIn(
                f"| {study.LABELS[arm]} | {sum(gaps) / 64:+.2f} | {sum(g > 0 for g in gaps)} | "
                f"{gaps.count(0)} | {sum(g < 0 for g in gaps)} | {sum(n > 0 for n in losses)} | "
                f"{sum(losses)} / 384 |",
                report,
            )
        self.assertTrue(any(int(r["commons_gain"]) < 0 for r in rows))
        self.assertTrue(any(int(r["villages_worse"]) and int(r["commons_gain"]) > 0 for r in rows))

    def test_drought_and_worst_coverage_use_the_right_generations(self):
        original = study.commons.simulate
        with patch.object(study.commons, "simulate", side_effect=original) as wrapped:
            summary = study._run(6)
        config, generations = wrapped.call_args.args
        self.assertEqual((config["drought_at"], generations), (6, 12))
        self.assertIsNone(config["heritage"])
        self.assertEqual(summary["independent"]["commons_gain"], -59)
        self.assertEqual(summary["independent"]["villages_worse"], 3)
        rows = original(config, generations)["timeline"]
        for arm, values in summary.items():
            dry = [r[arm] for r in rows[5:7]]
            self.assertEqual(values["drought_served"], sum(a["served"] for a in dry))
            self.assertEqual(values["drought_sent"], sum(a["sent"] for a in dry))
            self.assertEqual(values["drought_worst"], min(a["worst"] for a in dry))
            self.assertEqual(values["worst"], min(r[arm]["worst"] for r in rows))
        rows[-1]["local"]["villages"][0]["captured"] += 1
        with self.assertRaises(ValueError):
            study._summarize(rows)
        with self.assertRaises(ValueError):
            study._summarize(rows[:-1])

    def test_no_partial_publication_on_failure_or_overwrite(self):
        with patch.object(study, "_results", return_value=iter(())):
            with self.assertRaises(ValueError):
                study.study(1, 1, self.out)
        self.assertEqual(list(self.out.iterdir()), [])
        (self.out / "study.md").write_text("existing", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            study.study(1, 1, self.out)
        self.assertEqual((self.out / "study.md").read_text(encoding="utf-8"), "existing")
        for flag, value in (("--seeds", "0"), ("--jobs", "0"), ("--jobs", "33")):
            with redirect_stderr(io.StringIO()):
                self.assertEqual(study.main([flag, value, "--out", str(self.out / "other")]), 1)
        self.assertFalse((self.out / "other").exists())
