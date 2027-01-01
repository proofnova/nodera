"""Regression tests for bounded scheduling, interruption and result publication."""

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from nodera import batch, experiments, runner
from nodera.core import Config
from nodera.engine import Engine
from nodera.experiments import experiment, resume_batch, status


class SchedulingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NODERA_SHARE_CONFIG=""))
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root / "paired"

    def paused(self, **kwargs):
        cancel = Event()
        cancel.set()
        return experiment(self.directory, seeds=1, agents=3, turns=6, cancel=cancel, **kwargs)

    def test_invalid_parameters_leave_no_output(self):
        for kwargs in (
            {"seeds": 0},
            {"jobs": 0},
            {"shard": 2, "shards": 2},
            {"agents": 1025},
            {"turns": -1},
            {"seconds": float("inf")},
            {"memory_mib": 0},
            {"backend": "other"},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                experiment(self.directory, **kwargs)
            self.assertFalse(self.directory.exists())

    def test_million_seeds_create_only_the_requested_window(self):
        cancel = Event()
        constructed = 0
        original = experiments._world

        def count(*args):
            nonlocal constructed
            constructed += 1
            if constructed > 4:
                raise AssertionError("eagerly scheduled future worlds")
            return original(*args)

        def pause(*args):
            cancel.set()
            return False

        with patch.object(experiments, "_world", count), patch.object(experiments, "_one", pause):
            result = runner.experiment(self.directory, seeds=1_000_000, jobs=3, cancel=cancel)
        self.assertLessEqual(constructed, 4)  # one validation and at most three slots
        self.assertEqual(len(result), 0)
        self.assertEqual(result.info["total"], 3_000_000)
        self.assertEqual(status(self.directory)["status"], "paused")
        self.assertFalse((self.directory / "report.md").exists())

    def test_recovery_skips_finished_resumes_active_and_reexports_committed(self):
        results = self.paused()
        (done, cfg), (active, cfg2), (closed, cfg3) = list(results.tasks())
        with Engine(cfg, done, run_id=done.name) as e:
            e.run()
            runner.export(e)
        before = (done / "summary.json").stat()
        with Engine(cfg2, active, run_id=active.name) as e:
            e.run(until=3)
        with Engine(cfg3, closed, run_id=closed.name) as e:
            e.run()
        with patch.object(runner, "execute", side_effect=AssertionError("unexpected restart")):
            result = resume_batch(self.directory, jobs=2)
        self.assertEqual((len(result), result.info["status"]), (3, "completed"))
        self.assertEqual([r["condition"] for r in result], list(batch.CONDITIONS))
        self.assertEqual((done / "summary.json").stat().st_mtime_ns, before.st_mtime_ns)
        with Engine(cfg2, run_id=active.name) as e:
            e.run()
            self.assertEqual(list(e.store.lines()), (active / "events.jsonl").read_text().splitlines())
        self.assertTrue((closed / "events.jsonl").is_file())
        self.assertTrue((self.directory / "report.md").is_file())
        with self.assertRaisesRegex(ValueError, "already complete"):
            resume_batch(self.directory)

    def test_coordinator_and_single_world_are_exclusive(self):
        info = self.paused().info
        info["status"] = "running"
        runner._save(self.directory, "experiment.json", info)
        with runner.exclusive(self.directory):
            self.assertEqual(status(self.directory)["status"], "running")
            with self.assertRaises(runner.BusyError):
                resume_batch(self.directory)
            with self.assertRaises(runner.BusyError):
                runner.supervise(self.directory)
        self.assertEqual(status(self.directory)["status"], "interrupted")

    def test_unsafe_or_inconsistent_manifest_does_not_dispatch(self):
        info = self.paused().info
        for field, value in (
            ("experiment_id", "../escape"),
            ("engine_version", "stale"),
            ("completed", -1),
            ("total", 10),
            ("seconds", True),
            ("shard", 7),
        ):
            runner._save(self.directory, "experiment.json", {**info, field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                resume_batch(self.directory)
        self.assertEqual([p.name for p in self.directory.iterdir()], ["experiment.json"])

    def test_recovery_rejects_foreign_and_altered_records(self):
        (path, config) = next(self.paused().tasks())
        with Engine(config, path, run_id=path.name) as e:
            e.run()
            summary = runner.export(e)
        summary["spent"] += 1
        runner._save(path, "summary.json", summary)
        with self.assertRaisesRegex(ValueError, "budget"):
            resume_batch(self.directory)
        self.assertEqual(status(self.directory)["failed_run"], path.name)
        (path / "summary.json").unlink()
        info = status(self.directory)
        runner._save(self.directory, "experiment.json", {**info, "agents": 4})
        with self.assertRaisesRegex(ValueError, "does not match"):
            resume_batch(self.directory)
        self.assertFalse((self.directory / "report.md").exists())

    def test_recovery_rejects_symlinked_world(self):
        path, _ = next(self.paused().tasks())
        path.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "linked world"):
            resume_batch(self.directory)
        self.assertFalse((self.root / "world.sqlite").exists())

    def test_failed_worker_can_be_retried_without_publishing_partial_results(self):
        with patch.object(runner, "execute", side_effect=RuntimeError("private failure details")):
            with self.assertRaises(RuntimeError):
                experiment(self.directory, seeds=1, turns=2, agents=1)
        manifest = status(self.directory)
        self.assertEqual(manifest["status"], "failed")
        self.assertNotIn("private failure details", json.dumps(manifest))
        self.assertFalse((self.directory / "comparison.csv").exists())
        result = resume_batch(self.directory, jobs=2)
        self.assertEqual(len(result), 3)
        self.assertNotIn("failed_run", result.info)

    def test_limit_closed_world_is_never_replayed_or_merged(self):
        with self.assertRaisesRegex(ValueError, "time_limit"):
            experiment(self.directory, seeds=1, seconds=1e-6)
        with self.assertRaisesRegex(ValueError, "time_limit"), patch.object(runner, "execute") as create:
            resume_batch(self.directory)
        create.assert_not_called()
        self.assertEqual(status(self.directory)["status"], "failed")
        self.assertFalse((self.directory / "report.md").exists())
        with self.assertRaisesRegex(ValueError, "not complete"):
            batch.merge([self.directory], self.root / "merged", 1)

    def test_ledger_is_read_once_and_missing_or_disordered_events_block_publication(self):
        with Engine(Config(turns=3, policy="idle"), self.directory) as engine:
            engine.run()
            full = list(engine.store.lines())
            for records in (full[:-1], full[::-1]):
                with (
                    patch.object(engine.store, "lines", return_value=iter(records)),
                    self.assertRaises(RuntimeError),
                ):
                    runner.export(engine)
                self.assertFalse((self.directory / "summary.json").exists())
            with patch.object(engine.store, "lines", wraps=engine.store.lines) as ledger:
                runner.export(engine)
            ledger.assert_called_once_with()
            self.assertEqual(json.loads((self.directory / "run.json").read_text())["event_count"], len(full))

    def test_orphaned_final_commit_can_be_exported_once_without_replaying(self):
        with Engine(Config(turns=4, policy="idle"), self.directory) as engine:
            engine.run()
            ordered = list(engine.store.lines())
        with patch.object(runner.subprocess, "Popen") as spawn:
            report = runner.supervise(self.directory)
            with self.assertRaisesRegex(ValueError, "already closed"):
                runner.supervise(self.directory)
            spawn.assert_not_called()
        self.assertEqual(report["last_turn"], 4)
        self.assertEqual((self.directory / "events.jsonl").read_text().splitlines(), ordered)

    def test_cli_sigterm_preserves_an_active_checkpoint(self):
        command = [sys.executable, "-m", "nodera"]
        proc = subprocess.Popen(
            [
                *command,
                "experiment",
                "--store",
                "sqlite",
                "--out",
                str(self.directory),
                "--seeds",
                "1",
                "--agents",
                "12",
                "--turns",
                "80",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 20
            while not list(self.directory.glob("*/run.json")):
                if proc.poll() is not None or time.monotonic() > deadline:
                    self.fail("batch did not start")
                time.sleep(0.01)
            proc.terminate()
            out, err = proc.communicate(timeout=20)
            self.assertEqual(proc.returncode, 130, (out, err))
            self.assertIn("paused", out)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
            proc.stderr.close()
        info = subprocess.check_output([*command, "status", str(self.directory), "--json"], text=True)
        self.assertEqual(json.loads(info)["status"], "paused")
        self.assertFalse((self.directory / "report.md").exists())
        with Engine.resume(next(self.directory.glob("*/run.json")).parent) as e:
            self.assertTrue(e.active)
        env = dict(os.environ, NODERA_DATABASE_URL="service=unused")
        resumed = subprocess.run(
            [*command, "resume-batch", str(self.directory), "--jobs", "2"],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(status(self.directory)["completed"], 3)
        self.assertEqual(len(list(self.directory.glob("*/world.sqlite"))), 3)
