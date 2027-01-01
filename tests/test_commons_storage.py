"""A commons run commits a completed generation or none of it, on either backend."""

import io
import json
import os
import sqlite3
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from nodera import basin, commons, frontier, postgres, runner
from nodera.frontier_store import Journal
from nodera.store import encode

URL = os.getenv("NODERA_TEST_DATABASE_URL")
SMALL = dict(villages=3, generations=3, trials=4, drought_at=2)
AMENDMENT = dict(reserve=2, minimum=75, priority=2, withhold=[1], sharing=True)


class CommonsStorageTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "basin"
        self.manifest = self.path / commons.MANIFEST
        self.report = self.path / commons.REPORT
        self.view = self.path / commons.VIEW
        self.charter = self.root / "change.json"
        self.charter.write_text(encode(AMENDMENT))

    def test_pause_drops_partial_generation_and_extension_matches_uninterrupted_run(self):
        cancel = Event()
        original = basin.advance

        def interrupted(config, n, state):
            result = original(config, n, state)
            if n == 2:
                cancel.set()
            return result

        with patch.object(basin, "advance", interrupted):
            info = commons.start(self.path, cancel=cancel, **SMALL)
        self.assertEqual((info["status"], info["completed"]), ("paused", 1))
        self.assertEqual(info["protocol"], "commons-v1")
        self.assertRegex(info["run_id"], r"^commons-[a-f0-9]{32}$")
        self.assertFalse(self.report.exists())
        self.assertFalse(self.view.exists())
        with Journal(self.path, protocol=commons.PROTOCOL) as journal:
            self.assertEqual(journal.generation, 1)
            self.assertEqual(len(list(journal.rows())), 1)
            self.assertEqual(journal.store.load()["kind"], "commons")
            self.assertEqual(json.loads(next(journal.store.lines()))["service_id"], "commons")
        with self.assertRaisesRegex(ValueError, "finish"):
            commons.resume(self.path, extend=1)
        self.assertEqual(commons.resume(self.path)["status"], "completed")
        self.assertEqual(commons.resume(self.path, extend=2)["completed"], 5)
        other = self.root / "uninterrupted"
        commons.start(other, **dict(SMALL, generations=5))
        for name in (commons.VIEW, commons.REPORT):
            self.assertEqual((self.path / name).read_bytes(), (other / name).read_bytes())
        self.assertEqual(commons.status(self.path)["total"], 5)
        with self.assertRaisesRegex(ValueError, "complete"):
            commons.resume(self.path)

    def test_charter_applies_only_to_new_generations_and_genesis_stays_immutable(self):
        initial = commons.start(self.path, **SMALL)
        before = commons.verify(self.report)
        with self.assertRaisesRegex(ValueError, "extend"):
            commons.resume(self.path, charter=self.charter)
        commons.resume(self.path, extend=2, charter=self.charter)
        self.charter.unlink()
        commons.resume(self.path, extend=1)
        result = commons.verify(self.path)
        self.assertEqual(result["timeline"][:3], before["timeline"])
        self.assertEqual([r["rules"] for r in result["timeline"][3:]], [AMENDMENT] * 3)
        self.assertEqual(result["config"]["charters"][1:], [dict(generation=4, rules=AMENDMENT)])
        with Journal(self.path, protocol=commons.PROTOCOL) as journal:
            self.assertEqual(journal.config, initial["config"])
            self.assertEqual(list(journal.rows()), result["timeline"])
        self.assertEqual(self.report.read_text(), encode(result) + "\n")
        self.assertEqual(self.view.read_text(), commons.render(result))
        for path in (self.report, self.view):
            self.assertNotIn(initial["run_id"], path.read_text())
            self.assertNotIn(str(self.root), path.read_text())

    def test_paused_extension_binds_unwritten_charter_and_rejects_edited_schedule(self):
        commons.start(self.path, **SMALL)
        old_public = self.report.read_bytes()
        cancel = Event()
        cancel.set()
        info = commons.resume(self.path, extend=2, charter=self.charter, cancel=cancel)
        self.assertEqual((info["status"], info["completed"], info["total"]), ("paused", 3, 5))
        self.assertEqual(old_public, self.report.read_bytes())
        saved = self.manifest.read_bytes()
        for field in ("past", "future", "total", "seed", "cursor", "run_id"):
            changed = json.loads(saved)
            if field in ("past", "future"):
                changed["config"]["charters"][int(field == "future")]["rules"]["minimum"] += 1
            elif field == "total":
                changed["total"] += 1
            elif field == "cursor":
                changed["completed"] -= 2
            elif field == "run_id":
                changed["run_id"] = "commons-" + "0" * 32
            else:
                changed["config"]["seed"] += 1
            self.manifest.write_text(encode(changed))
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "disagree"):
                commons.resume(self.path)
        self.manifest.write_bytes(saved)
        self.charter.unlink()
        self.assertEqual(commons.resume(self.path)["completed"], 5)
        self.assertEqual(commons.verify(self.path)["timeline"][3]["rules"], AMENDMENT)

    def test_approved_extension_survives_crash_before_manifest_replacement(self):
        commons.start(self.path, **SMALL)
        with patch.object(runner, "_save", side_effect=OSError), self.assertRaises(OSError):
            commons.resume(self.path, extend=2, charter=self.charter)
        self.charter.unlink()
        self.assertEqual(commons.resume(self.path)["completed"], 5)
        self.assertEqual(commons.verify(self.path)["timeline"][3]["rules"], AMENDMENT)

    def test_failed_checkpoint_cannot_authorize_a_rule_change(self):
        commons.start(self.path, **SMALL)
        prior = self.manifest.read_bytes()
        with Journal(self.path, protocol=commons.PROTOCOL) as journal:
            journal.store.db.execute(
                "CREATE TRIGGER fail_plan BEFORE INSERT ON checkpoints "
                "BEGIN SELECT RAISE(ABORT, 'test interruption'); END"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            commons.resume(self.path, extend=1, charter=self.charter)
        self.assertEqual(self.manifest.read_bytes(), prior)
        with Journal(self.path, protocol=commons.PROTOCOL) as journal:
            self.assertEqual(journal.plan["changes"], [])
            self.assertEqual(journal.generation, 3)
            journal.store.db.execute("DROP TRIGGER fail_plan")
        commons.resume(self.path, extend=1)
        self.assertEqual(commons.verify(self.path)["timeline"][-1]["rules"], basin.DEFAULT)

    def test_recovery_rechecks_every_historical_charter_even_for_a_valid_checksum(self):
        cancel = Event()
        cancel.set()
        info = commons.start(self.path, cancel=cancel, **SMALL)
        with Journal(self.path, protocol=commons.PROTOCOL) as journal:
            state, row = basin.advance(info["config"], 1, {})
            journal.append(1, state, dict(row, rules=AMENDMENT))
        with self.assertRaisesRegex(ValueError, "generation 1"):
            commons.resume(self.path)
        self.assertFalse(self.report.exists())

    def test_lease_cursor_recovery_and_export_repair_do_not_simulate_twice(self):
        info = commons.start(self.path, **SMALL)
        prior = self.report.read_bytes()
        self.manifest.write_text(encode(dict(info, status="running", completed=2)))
        self.assertEqual(commons.status(self.path)["status"], "interrupted")
        with runner.exclusive(self.path):
            self.assertEqual(commons.status(self.path)["status"], "running")
            with self.assertRaises(runner.BusyError):
                commons.resume(self.path)
        with patch.object(basin, "advance", side_effect=AssertionError):
            commons.resume(self.path)
            self.view.unlink()
            commons.resume(self.path)
        self.assertTrue(self.view.is_file())
        self.assertEqual(self.report.read_bytes(), prior)

    def test_failure_during_publication_keeps_prior_report_and_can_be_resumed(self):
        commons.start(self.path, **SMALL)
        before = self.report.read_bytes(), self.view.read_bytes()
        with patch.object(commons, "render", side_effect=OSError), self.assertRaises(OSError):
            commons.resume(self.path, extend=1)
        self.assertEqual(commons.status(self.path)["status"], "failed")
        self.assertEqual((self.report.read_bytes(), self.view.read_bytes()), before)
        with patch.object(basin, "advance", side_effect=AssertionError):
            self.assertEqual(commons.resume(self.path)["completed"], 4)
        self.assertEqual(commons.verify(self.path)["generations"], 4)

    def test_frontier_and_commons_are_not_interchangeable(self):
        commons.start(self.path, **SMALL)
        with self.assertRaisesRegex(ValueError, "frontier journal"):
            Journal(self.path)
        original = self.root / "original"
        original.mkdir()
        with Journal(original, config={}) as journal:
            self.assertIsNone(journal.plan)
            with self.assertRaises(ValueError):
                journal.revise_plan({})
        with self.assertRaisesRegex(ValueError, "commons journal"):
            Journal(original, protocol=commons.PROTOCOL)
        with self.assertRaises(ValueError):
            Journal(original, protocol="other-v1")

    def test_verification_is_offline_bounded_and_compares_the_whole_report(self):
        commons.start(self.path, **SMALL)
        report = json.loads(self.report.read_bytes())
        public = self.root / "shared.json"
        public.write_text(json.dumps(report, sort_keys=True))
        with (
            patch.object(commons, "Journal", side_effect=AssertionError),
            patch.object(commons, "render", side_effect=AssertionError),
        ):
            self.assertEqual(commons.verify(public), report)
            cancel = Event()
            cancel.set()
            with self.assertRaises(InterruptedError):
                commons.verify(public, cancel=cancel)
        forged = json.loads(public.read_bytes())
        forged["timeline"][0]["commons"]["villages"][0]["served"] += 1
        public.write_text(encode(forged))
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            commons.verify(public)
        for modified in (
            dict(report, schema_version=True),
            dict(report, unknown=1),
            dict(report, generations=-1),
            dict(report, config=dict(report["config"], trials=10**8)),
        ):
            public.write_text(encode(modified))
            with self.assertRaises(ValueError):
                commons.verify(public)
        public.write_text('{"config":{},"config":{}}')
        with self.assertRaises(ValueError):
            commons.verify(public)
        with public.open("wb") as f:
            f.truncate(16 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ValueError, "too large"):
            commons.verify(public)
        public.unlink()
        public.symlink_to(self.report)
        with self.assertRaisesRegex(ValueError, "linked"):
            commons.verify(public)

    def test_real_frontier_recipes_can_be_verified_without_the_source(self):
        source = self.root / "source"
        frontier.start(source, societies=2, generations=2, budget=16)
        commons.start(self.path, from_frontier=source, **SMALL)
        (source / frontier.REPORT).unlink()
        result = commons.verify(self.path)
        tools = result["config"]["heritage"]["tools"]
        self.assertTrue(tools)
        self.assertEqual(set(tools[0]), {"id", "left", "right", "steps"})

    def test_invalid_settings_do_not_create_or_extend_an_experiment(self):
        for kwargs in (
            dict(seed=True),
            dict(villages="three"),
            dict(villages=2),
            dict(trials=129),
            dict(drought_at=-1),
            dict(generations=129),
            dict(backend="other"),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                commons.start(self.path, **dict(SMALL, **kwargs))
            self.assertFalse(self.path.exists())
        commons.start(self.path, **SMALL)
        self.charter.write_text(encode(dict(AMENDMENT, priority=4)))
        saved = self.manifest.read_bytes()
        for kwargs in (
            dict(extend=-1),
            dict(extend=True),
            dict(extend=126),
            dict(extend=1, charter=self.charter),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                commons.resume(self.path, **kwargs)
            self.assertEqual(self.manifest.read_bytes(), saved)
        with Journal(self.path, protocol=commons.PROTOCOL) as journal:
            self.assertEqual(journal.plan["total"], 3)

    @unittest.skipUnless(URL, "set NODERA_TEST_DATABASE_URL to an isolated test database")
    def test_postgres_pause_charter_extension_and_sqlite_outputs_are_identical(self):
        def cleanup(run_id):
            with postgres.connect() as db, db.transaction():
                db.execute("DELETE FROM nodera.events WHERE run_id=%s", (run_id,))
                db.execute("DELETE FROM nodera.runs WHERE run_id=%s", (run_id,))

        self.enterContext(patch.dict(os.environ, NODERA_DATABASE_URL=URL))
        postgres.initialize()
        local = self.root / "local"
        for directory, backend in ((self.path, "postgres"), (local, "sqlite")):
            info = commons.start(directory, backend=backend, **SMALL)
            if backend == "postgres":
                self.addCleanup(cleanup, info["run_id"])
            cancel = Event()
            cancel.set()
            self.assertEqual(
                commons.resume(directory, extend=2, charter=self.charter, cancel=cancel)["status"], "paused"
            )
            self.assertEqual(commons.resume(directory)["completed"], 5)
        for name in (commons.REPORT, commons.VIEW):
            self.assertEqual((self.path / name).read_bytes(), (local / name).read_bytes())
        self.assertTrue(all(URL not in p.read_text() for p in self.path.glob("*.json")))
