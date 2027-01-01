"""Opt-in integration tests. Point NODERA_TEST_DATABASE_URL at a test database."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from nodera import postgres, scenario
from nodera.core import Config
from nodera.engine import Engine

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
        self.addCleanup(self.remove_fixture)

    def remove_fixture(self):
        with postgres.connect() as db, db.transaction():
            for table in ("reminders", "requests", "events", "sessions", "runs"):
                db.execute(f"DELETE FROM nodera.{table} WHERE run_id=%s", (self.rid,))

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
