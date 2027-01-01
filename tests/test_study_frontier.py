"""Paired summaries reconstructed from frontier counts, with no simulation subprocesses."""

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

from tools import study_frontier as study


def fixture(seed):
    def metrics(n, new, longest, cross=0):
        return dict(solved=n, new=new, longest=longest, probes=384, cross=cross, rejected=0)

    # Shared minus isolated = +3, 0, -6. Shared minus reset = +4, +2, 0.
    solved = (6, 4, 2)[seed - 1]
    canvas = str(seed) * 64
    return dict(
        schema_version=1,
        seed=seed,
        generations=2,
        societies=4,
        budget=96,
        total=64,
        input=canvas,
        primitives=[dict(id=f"p{i}", name=f"primitive {i}", output=canvas) for i in range(1, 9)],
        tools=[dict(private="not-for-publication")],
        timeline=[
            dict(generation=1, **{arm: metrics(2, 2, 2) for arm in study.ARMS}),
            dict(
                generation=2,
                shared=metrics(solved, solved - 2, (12, 3, 2)[seed - 1], int(seed == 1)),
                isolated=metrics((3, 4, 8)[seed - 1], (1, 2, 6)[seed - 1], 4),
                reset=metrics(2, 2, 2),
            ),
        ],
    )


def arg(command, flag):
    return command[command.index(flag) + 1]


def simulate(command, **kwargs):
    directory = Path(arg(command, "--out"))
    directory.mkdir()
    data = fixture(int(arg(command, "--seed")))
    data["timeline"][1]["shared"]["secret"] = "not-for-publication"
    (directory / "frontier.json").write_text(json.dumps(data), encoding="utf-8")


class FrontierStudyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NODERA_SHARE_CONFIG=""))
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "study"
        self.args = Namespace(out=self.out, seeds=3, generations=2, societies=4, budget=96)

    def launch(self, worker=simulate, *extra):
        argv = ["--out", str(self.out), "--seeds", "3", "--generations", "2", *extra]
        with (
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
            patch.object(study.subprocess, "run", side_effect=worker) as run,
        ):
            code = study.main(argv)
        return code, run

    def test_paired_deltas_generation_means_medians_and_safe_fields(self):
        code, run = self.launch(simulate, "--store", "postgres", "--jobs", "2")
        self.assertEqual((code, run.call_count), (0, 3))
        for call in run.call_args_list:
            command = call.args[0]
            self.assertEqual(command[1:4], ["-m", "nodera", "frontier"])
            self.assertEqual(arg(command, "--generations"), "2")
            self.assertEqual(arg(command, "--societies"), "4")
            self.assertEqual(arg(command, "--budget"), "96")
            self.assertEqual(arg(command, "--store"), "postgres")
            self.assertTrue(call.kwargs["check"])
        report = (self.out / "study.md").read_text(encoding="utf-8")
        self.assertIn("| 공유 − 독립 | -1.00개 | 1 | 1 | 1 |", report)
        self.assertIn("| 공유 − 초기화 | +2.00개 | 2 | 1 | 0 |", report)
        self.assertIn("| 1 | 2.00 | 2.00 | 2.00 |", report)
        self.assertIn("| 2 | 4.00 | 5.00 | 2.00 |", report)
        self.assertIn("| 공유 | 3회 |", report)
        raw = (self.out / "study.csv").read_text(encoding="utf-8")
        self.assertNotIn("not-for-publication", report + raw)
        self.assertNotIn(str(self.root), report + raw)
        records = list(csv.DictReader(io.StringIO(raw)))
        self.assertEqual(
            [(int(r["seed"]), int(r["generation"]), r["arm"]) for r in records],
            [(s, g, arm) for s in (1, 2, 3) for g in (1, 2) for arm in study.ARMS],
        )
        self.assertTrue(all(v.isdecimal() for row in records for k, v in row.items() if k != "arm"))
        self.assertEqual(sum(int(row["cross"]) for row in records), 1)
        study._publish(self.args)
        self.assertEqual((self.out / "study.md").read_text(encoding="utf-8"), report)
        self.assertEqual((self.out / "study.csv").read_text(encoding="utf-8"), raw)

    def test_even_median_and_no_discoveries(self):
        self.assertEqual(self.launch(simulate, "--seeds", "2")[0], 0)
        self.assertIn("| 공유 | 7.5회 |", (self.out / "study.md").read_text(encoding="utf-8"))
        for arm in study.ARMS:
            raw = dict.fromkeys(study.FIELDS, 0)
            raw["probes"] = 1
            self.assertEqual(study._metrics(raw, arm, 0, 1, 64), raw)

    def test_incomplete_mixed_or_corrupt_results_never_replace_reports(self):
        self.assertEqual(self.launch()[0], 0)
        path = self.out / "founders/3/frontier.json"
        baseline = {name: (self.out / name).read_bytes() for name in ("study.md", "study.csv")}
        edits = (
            lambda d: d.update(seed=1),
            lambda d: d.update(schema_version=True),
            lambda d: d.update(total=65),
            lambda d: d.update(budget=97),
            lambda d: d.update(societies=3),
            lambda d: d["primitives"][0].update(name="different suite"),
            lambda d: d["primitives"].pop(),
            lambda d: d["timeline"].pop(),
            lambda d: d["timeline"][1].update(generation=1),
            lambda d: d["timeline"][1].pop("reset"),
            lambda d: d["timeline"][0]["reset"].update(rejected=1),
            lambda d: d["timeline"][1]["shared"].update(probes=383),
            lambda d: d["timeline"][1]["shared"].update(solved=1),
            lambda d: d["timeline"][1]["shared"].update(longest=0),
            lambda d: d["timeline"][1]["shared"].update(cross=1),
            lambda d: d["timeline"][1]["isolated"].update(cross=1),
            lambda d: d["timeline"][1]["reset"].update(new=0),
            lambda d: d["timeline"][1]["reset"].update(solved=65, new=65),
            lambda d: d["timeline"][1]["reset"].update(rejected=-1),
            lambda d: d["timeline"][1]["reset"].update(probes=384.0),
        )
        for index, edit in enumerate(edits):
            with self.subTest(index=index):
                data = fixture(3)
                edit(data)
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    study._publish(self.args)
        path.write_text('{"seed":3,' + json.dumps(fixture(3))[1:], encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            study._publish(self.args)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "seed 3"):
            study._publish(self.args)
        self.assertEqual(baseline, {name: (self.out / name).read_bytes() for name in baseline})

    def test_worker_failure_stops_dispatch_and_publishes_nothing(self):
        def fail_second(command, **kwargs):
            if arg(command, "--seed") == "2":
                raise subprocess.CalledProcessError(1, command)
            simulate(command)

        code, run = self.launch(fail_second, "--jobs", "1")
        self.assertEqual((code, run.call_count), (1, 2))
        self.assertTrue((self.out / "founders/1/frontier.json").is_file())
        self.assertFalse((self.out / "study.csv").exists())
        self.assertFalse((self.out / "study.md").exists())
        code, run = self.launch()
        self.assertEqual((code, run.call_count), (1, 0))

    def test_bad_options_fail_before_launch(self):
        for option, value in (
            ("jobs", 0),
            ("seeds", 0),
            ("generations", 257),
            ("societies", 33),
            ("budget", 4097),
        ):
            with self.subTest(option=option):
                code, run = self.launch(simulate, "--" + option, str(value))
                self.assertEqual((code, run.call_count), (1, 0))
                self.assertFalse(self.out.exists())
