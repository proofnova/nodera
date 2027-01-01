"""Recovery, consistency and opt-in PostgreSQL parity for the frontier journal."""

import json
import os
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from nodera import postgres
from nodera.frontier_store import MARKER, Journal
from nodera.store import encode

URL = os.getenv("NODERA_TEST_DATABASE_URL")


def report(n):
    return {"generation": n, "arms": {"계승": {"hits": n}, "reset": {"hits": 0}}}


def snapshot(n):
    # The simulation's nested keys must not collide with the backend envelope.
    return {"agents": {"이름": [True, 0.2, None]}, "turn": n, "format": "custom"}


class JournalTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)

    def test_resume_empty_and_extend_without_leaking_mutable_state(self):
        config = {"seed": 0, "arms": ["계승", "reset"]}
        with Journal(self.path, config=config) as journal:
            rid = journal.run_id
            self.assertRegex(rid, r"^frontier-[a-f0-9]{32}$")
            self.assertEqual((journal.backend, journal.generation, journal.state), ("sqlite", 0, {}))
            self.assertEqual(list(journal.rows()), [])
            config["arms"].clear()
            journal.config["arms"].clear()
            self.assertEqual(journal.config["arms"], ["계승", "reset"])
        with Journal(self.path) as journal:
            state, row = snapshot(1), report(1)
            journal.append(1, state, row)
            state["agents"].clear()
            row["arms"].clear()
            journal.state["agents"].clear()
            self.assertEqual(journal.state, snapshot(1))
            self.assertEqual(list(journal.rows()), [report(1)])
        with Journal(self.path) as journal:
            self.assertEqual((journal.run_id, journal.generation, journal.state), (rid, 1, snapshot(1)))
            journal.append(2, snapshot(2), report(2))
            self.assertEqual(list(journal.rows()), [report(1), report(2)])
            self.assertEqual(journal.store.load()["status"], "running")
        with self.assertRaises(FileExistsError):
            Journal(self.path, config={})

    def test_only_the_next_whole_generation_is_accepted(self):
        with Journal(self.path, config={}) as journal:
            for n, state, row in (
                (0, {}, report(0)),
                (2, {}, report(2)),
                (True, {}, report(1)),
                (1, {}, report(True)),
                (1, {}, report(2)),
                (1, {}, {}),
                (1, [], report(1)),
                (1, {1: "lossy"}, report(1)),
                (1, {"bad": float("nan")}, report(1)),
                (1, {}, {"generation": 1, "bad": float("inf")}),
            ):
                with self.subTest(n=n, state=state, row=row), self.assertRaises(ValueError):
                    journal.append(n, state, row)
            self.assertEqual(journal.generation, 0)
            self.assertEqual(list(journal.rows()), [])
            journal.append(1, {}, report(1))
            with self.assertRaises(ValueError):
                journal.append(1, {}, report(1))

    def check_atomicity(self, journal, error):
        journal.append(1, snapshot(1), report(1))
        commit = journal.store.commit

        def duplicate(state, events, receipts):
            # Violate a unique key inside the real transaction, after the first insert.
            commit(state, events + events, receipts)

        with patch.object(journal.store, "commit", duplicate), self.assertRaises(error):
            journal.append(2, snapshot(2), report(2))
        self.assertEqual((journal.generation, journal.state), (1, snapshot(1)))
        self.assertEqual(list(journal.rows()), [report(1)])

    def test_sqlite_failed_commit_rolls_back_cursor_state_and_event(self):
        with Journal(self.path, config={}) as journal:
            self.check_atomicity(journal, sqlite3.IntegrityError)
        with Journal(self.path) as journal:
            self.assertEqual((journal.generation, journal.state), (1, snapshot(1)))
            journal.append(2, snapshot(2), report(2))
            self.assertEqual(list(journal.rows()), [report(1), report(2)])

    def test_replay_and_resume_reject_missing_extra_changed_or_foreign_rows(self):
        for issue in ("missing", "extra", "foreign", "generation", "payload", "order", "null"):
            path = self.path / issue
            path.mkdir()
            with self.subTest(issue=issue):
                with Journal(path, config={}) as journal:
                    for n in (1, 2):
                        journal.append(n, snapshot(n), report(n))
                    with journal.store.db as db:
                        if issue == "missing":
                            db.execute("DELETE FROM events WHERE seq=2")
                        elif issue == "extra":
                            db.execute(
                                "INSERT INTO events(event_id,body) SELECT 'extra',body FROM events WHERE seq=2"
                            )
                        elif issue == "order":
                            db.execute("UPDATE events SET seq=3 WHERE seq=1")
                        elif issue == "null":
                            db.execute("UPDATE events SET body=NULL WHERE seq=1")
                        else:
                            first = json.loads(next(journal.store.lines()))
                            if issue == "foreign":
                                first["run_id"] = "frontier-" + uuid4().hex
                            elif issue == "generation":
                                first["data"]["generation"] = 2
                            else:
                                first["data"]["arms"]["reset"]["hits"] = 10
                            db.execute("UPDATE events SET body=? WHERE seq=1", (encode(first),))
                    with self.assertRaises(ValueError):
                        list(journal.rows())
                with self.assertRaises(ValueError):
                    Journal(path)

    def test_checkpoint_cannot_disagree_with_the_ledger_or_marker(self):
        with Journal(self.path, config={"seed": 7}) as journal:
            journal.append(1, snapshot(1), report(1))
            saved = journal.store.load()
            journal.append(2, snapshot(2), report(2))
            journal.store.commit(saved, [], [])
        with self.assertRaisesRegex(ValueError, "unexpected frontier event"):
            Journal(self.path)
        other = self.path / "other"
        other.mkdir()
        with Journal(other, config={}) as journal:
            journal.append(1, snapshot(1), report(1))
            saved = journal.store.load()
            saved["state"]["turn"] = 99
            journal.store.commit(saved, [], [])
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            Journal(other)

    def test_rejects_missing_mixed_linked_and_foreign_markers(self):
        with Journal(self.path, config={}):
            pass
        marker = self.path / MARKER
        identity = json.loads(marker.read_bytes())
        marker.unlink()
        with self.assertRaises(ValueError):
            Journal(self.path)
        marker.write_text(encode(dict(identity, run_id="frontier-" + uuid4().hex)))
        with self.assertRaisesRegex(ValueError, "run ID"):
            Journal(self.path)
        marker.write_text(encode(identity))
        other = self.path / "postgres.json"
        other.write_text(encode({"run_id": identity["run_id"]}))
        with self.assertRaisesRegex(ValueError, "backend"):
            Journal(self.path)
        other.unlink()
        for name in (MARKER, "postgres.json", "world.sqlite", "world.sqlite-wal", "world.sqlite-shm"):
            path = self.path / name
            backup = self.path / "backup"
            if path.exists():
                path.rename(backup)
            path.symlink_to(backup)
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "linked"):
                Journal(self.path)
            path.unlink()
            if backup.exists():
                backup.rename(path)

    @unittest.skipUnless(URL, "set NODERA_TEST_DATABASE_URL to an isolated test database")
    def test_postgres_atomicity_exclusion_and_sqlite_parity(self):
        import psycopg

        def cleanup(run_id):
            with postgres.connect() as db, db.transaction():
                db.execute("DELETE FROM nodera.events WHERE run_id=%s", (run_id,))
                db.execute("DELETE FROM nodera.runs WHERE run_id=%s", (run_id,))

        self.enterContext(patch.dict(os.environ, NODERA_DATABASE_URL=URL))
        postgres.initialize()
        pg, sql = self.path / "pg", self.path / "sqlite"
        pg.mkdir()
        sql.mkdir()
        config = {"seed": 12}
        with Journal(pg, config=config, backend="postgres") as journal:
            self.addCleanup(cleanup, journal.run_id)
            with self.assertRaisesRegex(ValueError, "active worker"):
                Journal(pg)
            self.check_atomicity(journal, psycopg.errors.UniqueViolation)
        with Journal(pg) as a, Journal(sql, config=config) as b:
            self.assertEqual(a.backend, "postgres")
            self.assertEqual((a.generation, a.state), (1, snapshot(1)))
            b.append(1, snapshot(1), report(1))
            for n in (2, 3):
                for journal in (a, b):
                    journal.append(n, snapshot(n), report(n))
            self.assertEqual(a.state, b.state)
            self.assertEqual(list(a.rows()), list(b.rows()))
        with Journal(pg) as journal:
            self.assertEqual(list(journal.rows()), [report(n) for n in (1, 2, 3)])
        for path in pg.glob("*.json"):
            self.assertNotIn(URL, path.read_text())
        (pg / "postgres.json").write_text(encode({"run_id": "frontier-" + uuid4().hex}))
        with self.assertRaisesRegex(ValueError, "run ID"):
            Journal(pg)
