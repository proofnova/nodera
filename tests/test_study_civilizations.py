"""Exercise the study CLI with real chronicle aggregates and stubbed world processes."""

import csv
import io
import json
import os
import subprocess
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import chronicle
from tools import study_civilizations as study


def rows(seed, *, missing=False):
    """Invent source counts, not precomputed gap statistics."""
    for generation in range(1, 4):
        for mode in ("inherit", "reset"):
            received = mode == "inherit" and generation > 1
            no_early = missing or (seed == 10_001 and generation == 3)
            early = {1: 6, 10_001: 2}.get(seed, 5) if received else 5
            yield dict(
                generation=generation,
                seed=seed + generation - 1,
                condition=mode,
                agents=12,
                last_turn=96,
                dreams=1,
                signals=7,
                proposals=1,
                accepted=1,
                rejected=0,
                retired=int(received),
                inherited=int(received),
                active=1,
                inherited_works=int(received),
                new_works=1,
                remixes=int(received),
                hits=0 if missing else 10 + int(received),
                trials=0 if missing else 20,
                early_hits=0 if no_early else early,
                early_trials=0 if no_early else 10,
                used=0,
                correct=0,
            )


def value(command, flag):
    return command[command.index(flag) + 1]


def simulate(command, **kwargs):
    out = Path(value(command, "--out"))
    seed = int(value(command, "--seed"))
    result = chronicle.build(rows(seed), out)
    result["extra"] = "never-publish-this"
    (out / "civilization.json").write_text(json.dumps(result), encoding="utf-8")


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NODERA_SHARE_CONFIG=""))
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "study"

    def launch(self, worker, *extra):
        argv = ["--seeds", "3", "--generations", "3", "--out", str(self.out), *extra]
        with patch.object(study.subprocess, "run", side_effect=worker) as invoke:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                code = study.main(argv)
        return code, invoke

    def test_founding_seeds_never_share_a_generation(self):
        self.assertEqual(list(study.founders(3, 4)), [1, 10_001, 20_001])
        for generations in (2, 4, 10_000, 20_001):
            first, second = study.founders(2, generations)
            self.assertGreater(second, first + generations - 1)

    def test_paired_means_weight_founders_equally_even_with_missing_pairs(self):
        code, invoke = self.launch(simulate, "--jobs", "2", "--shift-at", "3", "--store", "postgres")
        self.assertEqual((code, invoke.call_count), (0, 3))
        for call in invoke.call_args_list:
            command = call.args[0]
            self.assertEqual(command[1:4], ["-m", "nodera", "civilization"])
            self.assertNotIn("--no-control", command)
            self.assertEqual(value(command, "--store"), "postgres")
            self.assertEqual(value(command, "--shift-at"), "3")
            self.assertEqual(value(command, "--turns"), "96")
            self.assertEqual(value(command, "--agents"), "12")
            self.assertTrue(call.kwargs["check"])
        with (self.out / "study.csv").open(encoding="utf-8") as file:
            data = list(csv.DictReader(file))
        self.assertEqual([int(row["founder_seed"]) for row in data], [1, 10_001, 20_001])
        self.assertEqual([int(row["early_eligible"]) for row in data], [2, 1, 2])
        self.assertEqual([float(row["early_mean_gap_pp"]) for row in data], [10, -30, 0])
        self.assertEqual([int(row["inherit_remixes"]) for row in data], [2, 2, 2])
        self.assertEqual([int(row["reset_remixes"]) for row in data], [0, 0, 0])
        report = (self.out / "study.md").read_text(encoding="utf-8")
        self.assertIn("-6.67%p", report)  # average of 10, -30 and 0, not an average of five pairs
        self.assertIn("1 / 1 / 1", report)
        self.assertIn("+5.00%p", report)
        self.assertIn("3 / 0 / 0", report)
        self.assertIn("| 2 | -6.67%p | 1 / 1 / 1 | +5.00%p | 3 |", report)
        self.assertIn("| 3 | +5.00%p | 1 / 1 / 0 | +5.00%p | 3 |", report)
        with (self.out / "pairs.csv").open(encoding="utf-8") as file:
            pairs = list(csv.DictReader(file))
        self.assertEqual(len(pairs), 9)
        self.assertEqual(pairs[1]["inherit_early_hits"], "6")
        self.assertEqual(pairs[1]["reset_early_hits"], "5")
        self.assertTrue(all(v.isdecimal() for pair in pairs for v in pair.values()))
        self.assertNotIn("never-publish-this", report + str(data) + str(pairs))

    def test_empty_denominators_are_not_ties(self):
        def empty(command, **kwargs):
            chronicle.build(rows(1, missing=True), Path(value(command, "--out")))

        code, invoke = self.launch(empty, "--seeds", "1")
        self.assertEqual(code, 0)
        self.assertNotIn("--shift-at", invoke.call_args.args[0])
        with (self.out / "study.csv").open(encoding="utf-8") as file:
            row = next(csv.DictReader(file))
        for part in study.PERIODS:
            self.assertEqual(row[f"{part}_mean_gap_pp"], "")
            self.assertEqual(row[f"{part}_ties"], "0")
        report = (self.out / "study.md").read_text(encoding="utf-8")
        self.assertIn("0/1", report)
        self.assertIn("| 2 | — | — | — | 1 |", report)

    def test_long_timeline_keeps_edges_shift_and_recovery(self):
        timeline = study._timeline(Namespace(generations=10**9, shift_at=500))
        self.assertEqual(len(timeline), 14)
        self.assertTrue({2, 500, 501, 10**9}.issubset(timeline))
        self.assertNotIn(1, timeline)

    def test_republish_requires_consistent_complete_generation_pairs(self):
        self.assertEqual(self.launch(simulate, "--seeds", "1")[0], 0)
        args = Namespace(seeds=1, agents=12, turns=96, generations=3, shift_at=None, out=self.out)
        path = self.out / "founders/1/generations.csv"
        with path.open(encoding="utf-8", newline="") as file:
            header, *records = csv.reader(file)
        reports = {name: (self.out / name).read_bytes() for name in ("pairs.csv", "study.csv", "study.md")}
        for name in reports:
            (self.out / name).unlink()
        with patch.object(study.subprocess, "run", side_effect=AssertionError):
            study._publish(args)
        self.assertEqual(reports, {name: (self.out / name).read_bytes() for name in reports})

        def corrupt(key, value):
            altered = [row.copy() for row in records]
            altered[2][header.index(key)] = value
            return altered

        for broken in (
            records[:-1],
            records + records[-1:],
            corrupt("condition", "reset"),
            corrupt("generation", "3"),
            corrupt("seed", "999"),
            corrupt("early_hits", "12"),
            corrupt("early_gap_pp", "nan"),
            corrupt("retired", "7"),
        ):
            with path.open("w", encoding="utf-8", newline="") as file:
                csv.writer(file).writerows([header, *broken])
            with self.assertRaisesRegex(ValueError, "founder 1"):
                study._publish(args)
            self.assertEqual(reports, {name: (self.out / name).read_bytes() for name in reports})
        path.unlink()
        with self.assertRaisesRegex(ValueError, "founder 1"):
            study._publish(args)

    def test_failed_worker_stops_dispatch_and_leaves_no_study(self):
        def failed(command, **kwargs):
            if value(command, "--seed") == "10001":
                raise subprocess.CalledProcessError(1, command)
            simulate(command)

        code, invoke = self.launch(failed, "--jobs", "1")
        self.assertEqual((code, invoke.call_count), (1, 2))
        self.assertTrue((self.out / "founders/1/civilization.json").is_file())
        self.assertFalse((self.out / "study.md").exists())
        self.assertFalse((self.out / "study.csv").exists())
        code, invoke = self.launch(simulate)
        self.assertEqual((code, invoke.call_count), (1, 0))

    def test_malformed_or_absent_aggregate_prevents_publication(self):
        def invalid(command, **kwargs):
            path = Path(value(command, "--out"))
            report = chronicle.build(rows(1), path)
            report["transfer"]["early"]["mean_gap_pp"] = float("nan")
            (path / "civilization.json").write_text(json.dumps(report), encoding="utf-8")

        for i, worker in enumerate((invalid, lambda *args, **kw: None)):
            self.out = self.root / f"invalid-{i}"
            code, _ = self.launch(worker, "--seeds", "1")
            self.assertEqual(code, 1)
            self.assertFalse((self.out / "study.md").exists())
            self.assertFalse((self.out / "study.csv").exists())

    def test_bad_settings_do_not_create_or_launch_jobs(self):
        for flag, number in (
            ("--agents", 7),
            ("--seeds", 0),
            ("--turns", 0),
            ("--jobs", 0),
            ("--generations", 1),
            ("--shift-at", 1),
            ("--shift-at", 4),
        ):
            with self.subTest(flag=flag, number=number):
                code, invoke = self.launch(simulate, flag, str(number))
                self.assertEqual((code, invoke.call_count), (1, 0))
                self.assertFalse(self.out.exists())
