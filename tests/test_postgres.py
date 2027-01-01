"""Opt-in integration tests. Point NODERA_TEST_DATABASE_URL at a test database."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from nodera import civilization, postgres, scenario
from nodera.core import Config
from nodera.engine import Engine
from nodera.experiments import experiment, resume_batch, status

URL = os.getenv("NODERA_TEST_DATABASE_URL")


@unittest.skipUnless(URL, "set NODERA_TEST_DATABASE_URL to an isolated test database")
class PostgresTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, NODERA_DATABASE_URL=URL)
        env.start()
        self.addCleanup(env.stop)
        postgres.initialize()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rid = "test-" + uuid4().hex
        self.run_ids = [self.rid]
        self.addCleanup(self.remove_fixture)

    def remove_fixture(self):
        with postgres.connect() as db, db.transaction():
            for table in ("reminders", "requests", "events", "sessions", "runs"):
                db.execute(f"DELETE FROM nodera.{table} WHERE run_id=ANY(%s)", (self.run_ids,))

    def test_recovery_and_parity(self):
        config = scenario.configuration()
        with Engine(config, self.root, run_id=self.rid, backend="postgres") as e:
            e.run(until=125)
        with Engine.resume(self.root) as e, Engine(config, run_id=self.rid) as control:
            self.assertEqual(e.turn, 125)
            e.run()
            control.run()
            self.assertEqual(list(e.events()), list(control.events()))
            self.assertEqual(e.metadata()["balances"], control.metadata()["balances"])
            self.assertEqual(e.state["spent"], 46)
            with postgres.connect() as db:
                for table in ("sessions", "reminders"):
                    query = f"SELECT count(*) FROM nodera.{table} WHERE run_id=%s"
                    self.assertEqual(db.execute(query, (self.rid,)).fetchone(), (1,))
            self.assertNotIn(URL, (self.root / "postgres.json").read_text())

    def test_writer_exclusion_and_rollback(self):
        import psycopg

        config = Config(turns=5, policy="idle")
        with Engine(config, self.root, run_id=self.rid, backend="postgres") as e:
            with self.assertRaisesRegex(ValueError, "active worker"):
                Engine.resume(self.root)
            e.step({"a01": {"type": "signal", "to": "a02", "symbol": 3}})
            before = list(e.events())
            commit = e.store.commit

            def inject(state, events, receipts, boundary):
                commit(state, events, [*receipts, receipts[-1]], boundary)

            with patch.object(e.store, "commit", inject), self.assertRaises(psycopg.errors.UniqueViolation):
                e.step()
            self.assertEqual(e.turn, 1)
            self.assertEqual(list(e.events()), before)
            e.run()
            self.assertEqual(sum(ev["kind"] == "signal" for ev in e.events()), 1)
        with self.assertRaises(FileExistsError):
            Engine(config, self.root / "duplicate", run_id=self.rid, backend="postgres")

    def test_batch_restores_partial_and_closed_worlds_and_keeps_dsn_private(self):
        cancel = Event()
        cancel.set()
        path = self.root / "batch"
        results = experiment(path, seeds=1, turns=10, agents=5, backend="postgres", cancel=cancel)
        tasks = list(results.tasks())
        self.run_ids.extend(p.name for p, _ in tasks)
        for (directory, config), turn in zip(tasks[:2], (4, 10), strict=True):
            with Engine(config, directory, run_id=directory.name, backend="postgres") as engine:
                engine.run(until=turn)
        restored = resume_batch(path, jobs=2)
        self.assertEqual(status(path)["status"], "completed")
        self.assertEqual(len(restored), 3)
        for directory, config in tasks:
            with Engine(config, run_id=directory.name) as control:
                control.run()
                self.assertEqual(
                    (directory / "events.jsonl").read_text().splitlines(), list(control.store.lines())
                )
                self.assertEqual(
                    json.loads((directory / "postgres.json").read_text()), {"run_id": directory.name}
                )
        self.assertTrue(all(URL not in f.read_text() for f in path.rglob("*.json")))

    def test_civilization_reopens_completed_postgres_parent_and_matches_sqlite(self):
        lineage = self.root / "lineage"
        other = self.root / "sqlite"
        token = uuid4()
        self.run_ids.extend(f"g{n:04}-inherit-{token.hex}" for n in (1, 2))
        with patch.object(civilization, "uuid4", return_value=token):
            civilization.start(lineage, generations=1, turns=40, paired=False, backend="postgres")
        civilization.resume(lineage, extend=1)
        civilization.start(other, generations=2, turns=40, paired=False, backend="sqlite")
        for name in ("chronicle.md", "generations.csv", "civilization.json"):
            self.assertEqual((lineage / name).read_bytes(), (other / name).read_bytes())
        for n in (1, 2):

            def record(folder):
                return next(folder.glob(f"g{n:04}-inherit-*/generation.json")).read_bytes()

            self.assertEqual(record(lineage), record(other))
        self.assertTrue(all(URL not in f.read_text() for f in lineage.rglob("*.json")))

    def test_invalid_dsn_is_not_echoed(self):
        with patch.dict(os.environ, NODERA_DATABASE_URL="invalid_option_private_value=redacted"):
            with self.assertRaisesRegex(ValueError, "connection failed") as error:
                postgres.connect()
        self.assertNotIn("private_value", str(error.exception))
