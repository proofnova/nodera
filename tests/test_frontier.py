"""End-to-end tests for the public discovery experiment and its restart boundary."""

import csv
import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from nodera import civilization, frontier, loom, observatory, postgres, runner
from nodera.engine import Engine
from nodera.frontier_store import Journal

ROOT = Path(__file__).resolve().parents[1] / "reports" / "frontier"
URL = os.getenv("NODERA_TEST_DATABASE_URL")


class FrontierTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NODERA_SHARE_CONFIG=""))
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.path = self.root / "experiment"

    def test_cancel_mid_generation_restarts_from_last_commit_and_extension_matches(self):
        cancel = Event()
        original = loom.invent

        def interrupt(*args):
            if args[3] == 3:
                cancel.set()
            return original(*args)

        with patch.object(loom, "invent", side_effect=interrupt):
            result = frontier.start(self.path, generations=4, cancel=cancel)
        self.assertEqual((result["status"], result["completed"]), ("paused", 2))
        with Journal(self.path) as journal:
            self.assertEqual(len(list(journal.rows())), 2)
        with self.assertRaisesRegex(ValueError, "finish"):
            frontier.resume(self.path, extend=2)
        self.assertFalse((self.path / "frontier.json").exists())
        self.assertEqual(frontier.resume(self.path)["completed"], 4)
        frontier.resume(self.path, extend=2)
        reference = self.root / "other"
        frontier.start(reference, generations=6)
        for name in (frontier.VIEW, frontier.REPORT):
            self.assertEqual((reference / name).read_bytes(), (self.path / name).read_bytes())
        self.assertEqual(frontier.status(self.path)["status"], "completed")
        with self.assertRaisesRegex(ValueError, "complete"):
            frontier.resume(self.path)
        with self.assertRaisesRegex(ValueError, "resume-frontier"):
            Engine.resume(self.path)

    def test_checkpoint_commit_precedes_status_file(self):
        frontier.start(self.path, generations=2)
        manifest = self.path / frontier.MANIFEST
        info = json.loads(manifest.read_text())
        manifest.write_text(json.dumps(dict(info, status="running", completed=1)))
        self.assertEqual(frontier.status(self.path)["status"], "interrupted")
        with runner.exclusive(self.path):
            self.assertEqual(frontier.status(self.path)["status"], "running")
            with self.assertRaises(runner.BusyError):
                frontier.resume(self.path)
        prior = (self.path / frontier.REPORT).read_bytes()
        with patch.object(loom, "advance", side_effect=AssertionError):
            frontier.resume(self.path)
            (self.path / frontier.VIEW).unlink()
            frontier.resume(self.path)
        self.assertTrue((self.path / frontier.VIEW).is_file())
        self.assertEqual((self.path / frontier.REPORT).read_bytes(), prior)

    def test_incorrect_plan_and_report_never_change_the_state(self):
        frontier.start(self.path, generations=2, budget=5)
        report = self.path / frontier.REPORT
        data = json.loads(report.read_text())
        data["timeline"][-1]["shared"]["solved"] += 1
        report.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            frontier.verify(self.path)
        manifest = self.path / frontier.MANIFEST
        info = json.loads(manifest.read_text())
        info["config"]["seed"] += 1
        manifest.write_text(json.dumps(info))
        with self.assertRaisesRegex(ValueError, "disagree"):
            frontier.resume(self.path, extend=1)
        with Journal(self.path) as journal:
            self.assertEqual(journal.generation, 2)

    def test_invalid_limits_do_not_create_output(self):
        for kwargs in (
            dict(seed=True),
            dict(societies=0),
            dict(generations=257),
            dict(budget=0),
            dict(societies=33),
            dict(budget=4097),
            dict(backend="invalid"),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                frontier.start(self.path, **kwargs)
            self.assertFalse(self.path.exists())

    def test_cli_including_no_discoveries_and_offline_verification(self):
        def cli(*args):
            return subprocess.run(
                [sys.executable, "-m", "nodera", *args], capture_output=True, timeout=45, text=True
            )

        result = cli(
            "frontier",
            "--store",
            "sqlite",
            "--out",
            self.path,
            "--budget",
            "1",
            "--societies",
            "1",
            "--generations",
            "1",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(cli("status", self.path, "--json").stdout)["completed"], 1)
        self.assertEqual(cli("resume-frontier", self.path, "--extend", "1").returncode, 0)
        self.assertIn("Verified 2 generations", cli("verify-frontier", self.path).stdout)
        result = cli("verify-frontier", self.path / frontier.MANIFEST)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_live_handoff_uses_eight_s11_works_only_and_refuses_edited_exports(self):
        source = self.root / "community"
        civilization.start(source, generations=1, paired=False, turns=40)
        gen = next(source.glob("g0001-inherit-*/generation.json"))
        data = json.loads(gen.read_text())
        rows = data["heritage"]["works"]
        self.assertEqual(len(rows), 8)
        frontier.start(self.path, from_civilization=source, generations=2)
        result = frontier.verify(self.path)
        self.assertEqual(result["input"], "".join(str(v) for work in rows for v in work["symbols"]))
        self.assertEqual(result["primitives"][-1]["name"], "작품 행 이동")
        self.assertNotEqual(result["primitives"][-1]["order"], list(loom.PRIMITIVES["p8"]))
        self.assertNotIn("run_id", json.dumps(result))
        self.assertNotIn(str(self.root), json.dumps(result))
        rows[0]["symbols"][0] ^= 1
        gen.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "does not match"):
            frontier.start(self.root / "edited", from_civilization=source)
        self.assertFalse((self.root / "edited").exists())

    @unittest.skipUnless(URL, "set NODERA_TEST_DATABASE_URL to an isolated test database")
    def test_postgres_extension_matches_uninterrupted_sqlite(self):
        self.enterContext(patch.dict(os.environ, NODERA_DATABASE_URL=URL))
        postgres.initialize()

        def cleanup(rid):
            with postgres.connect() as db, db.transaction():
                db.execute("DELETE FROM nodera.events WHERE run_id=%s", (rid,))
                db.execute("DELETE FROM nodera.runs WHERE run_id=%s", (rid,))

        info = frontier.start(self.path, generations=2, backend="postgres")
        self.addCleanup(cleanup, info["run_id"])
        frontier.resume(self.path, extend=2)
        other = self.root / "local"
        frontier.start(other, generations=4)
        for file in (frontier.VIEW, frontier.REPORT):
            self.assertEqual((self.path / file).read_bytes(), (other / file).read_bytes())
        self.assertTrue(all(URL not in f.read_text() for f in self.path.glob("*.json")))


class PublicReportTests(unittest.TestCase):
    def test_public_inventions_replay_and_rerender(self):
        for folder in ("example", "heritage"):
            result = frontier.verify(ROOT / folder)
            self.assertEqual(len(result["tools"]), 59 if folder == "example" else 62)
            if folder == "example":
                self.assertEqual(
                    (ROOT / folder / frontier.VIEW).read_text(encoding="utf-8"), observatory.render(result)
                )
            for tool in result["tools"]:
                self.assertEqual(sorted(tool["order"]), list(range(64)))
                self.assertEqual(tool["output"], "".join(result["input"][i] for i in tool["order"]))

    def test_study_numbers_match_paired_observations(self):
        with (ROOT / "study" / "study.csv").open(encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 32 * 12 * 3)
        self.assertTrue(all(int(r["probes"]) == 384 for r in rows))
        last = {(int(r["seed"]), r["arm"]): r for r in rows if r["generation"] == "12"}
        self.assertEqual(len(last), 96)

        def series(arm, field):
            return [int(last[(n, arm)][field]) for n in range(1, 33)]

        averages = [round(mean(series(arm, "solved")), 2) for arm in loom.ARMS]
        self.assertEqual(averages, [51.84, 41.38, 16.66])
        self.assertEqual([median(series(arm, "longest")) for arm in loom.ARMS], [256, 128, 8])
        gaps = [a - b for a, b in zip(series("shared", "solved"), series("isolated", "solved"), strict=True)]
        self.assertEqual(sum(g > 0 for g in gaps), 28)
        self.assertEqual(sum(g < 0 for g in gaps), 4)
        self.assertEqual(round(mean(gaps), 2), 10.47)
