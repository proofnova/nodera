"""One atomic SQLite commit per world turn. No executable serialization."""

import json
import sqlite3
import zlib
from pathlib import Path


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class Store:
    backend = "sqlite"

    def __init__(self, directory=None, *, resume=False):
        self.directory = None if directory is None else Path(directory)
        path = ":memory:"
        if self.directory is not None:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = self.directory / "world.sqlite"
            if not resume:
                if (self.directory / "postgres.json").exists():
                    raise FileExistsError(self.directory)
                path.touch(mode=0o600, exist_ok=False)
            elif not path.is_file():
                raise FileNotFoundError(path)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS checkpoints(slot INTEGER PRIMARY KEY, state BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, event_id TEXT UNIQUE, body TEXT);
            CREATE TABLE IF NOT EXISTS requests(
                actor TEXT, request_id TEXT, turn INTEGER, body TEXT, response TEXT,
                PRIMARY KEY(actor, request_id), UNIQUE(actor, turn));
            CREATE TABLE IF NOT EXISTS reminders(
                run_id TEXT, actor TEXT, schedule_id TEXT, PRIMARY KEY(run_id, actor, schedule_id));
        """)

    def commit(self, state, events, receipts, boundary=False):
        with self.db:
            self.db.executemany(
                "INSERT INTO events(event_id,body) VALUES(?,?)", ((e["event_id"], encode(e)) for e in events)
            )
            self.db.executemany("INSERT INTO requests VALUES(?,?,?,?,?)", receipts)
            self.db.executemany(
                "INSERT INTO reminders VALUES(?,?,?)",
                (
                    (e["run_id"], e["owner"], e["data"]["schedule_id"])
                    for e in events
                    if e["kind"] == "reminder"
                ),
            )
            snapshot = snapshot_bytes(state)
            self.db.execute("INSERT OR REPLACE INTO checkpoints VALUES(0,?)", (snapshot,))
            if boundary:
                self.db.execute("INSERT INTO checkpoints VALUES(?,?)", (state["turn"], snapshot))

    def load(self):
        row = self.db.execute("SELECT state FROM checkpoints WHERE slot=0").fetchone()
        if not row:
            raise ValueError("no completed checkpoint")
        return restore(row[0], self._fetch)

    def _fetch(self, ids):
        for start in range(0, len(ids), 500):
            chunk = ids[start : start + 500]
            placeholders = ",".join("?" for _ in chunk)
            for row in self.db.execute(f"SELECT body FROM events WHERE event_id IN ({placeholders})", chunk):
                yield row[0]

    def lookup(self, actor, request_id):
        return self.db.execute(
            "SELECT body,response FROM requests WHERE actor=? AND request_id=?", (actor, request_id)
        ).fetchone()

    def lines(self):
        for row in self.db.execute("SELECT body FROM events ORDER BY seq"):
            yield row[0]

    def close(self):
        self.db.close()


def snapshot_bytes(state):
    """Point at immutable ledger rows instead of rewriting up to 4,096 records per turn."""
    compact = dict(state, agents={}, format="references-v1")
    for key, a in state["agents"].items():
        compact["agents"][key] = dict(
            a, memory=[r["event_id"] for r in a["memory"]], history=[r["event_id"] for r in a["history"]]
        )
    return zlib.compress(encode(compact).encode(), 1)


def restore(snapshot, fetch):
    state = json.loads(zlib.decompress(snapshot))
    if state.pop("format", None) != "references-v1":
        return state  # full JSON checkpoint
    names = ("memory", "history")
    ids = {i for a in state["agents"].values() for key in names for i in a[key]}
    records = {}
    for body in fetch(sorted(ids)):
        event = json.loads(body)
        key, row = event["event_id"], event["data"]
        if event["kind"] == "observation":
            records[key] = dict(row, event_id=key, turn=event["turn"])
        elif event["kind"] == "score":
            records[key] = dict(row, event_id=key)
        elif event["kind"] == "action" and row["action"]["type"] == "explore":
            records[key] = row["result"]["observation"]
    if records.keys() != ids:
        raise ValueError("incomplete event lineage in checkpoint")
    for a in state["agents"].values():
        for key in names:
            a[key] = [records[i].copy() for i in a[key]]
    return state


def open_store(directory, *, backend="sqlite", run_id=None, resume=False):
    if resume:
        marker = Path(directory) / "postgres.json"
        if marker.is_file():
            backend = "postgres"
            run_id = json.loads(marker.read_text(encoding="utf-8"))["run_id"]
    if backend == "sqlite":
        return Store(directory, resume=resume)
    if backend != "postgres" or not directory or not run_id:
        raise ValueError("PostgreSQL requires a run directory and ID")
    from .postgres import PostgresStore

    return PostgresStore(directory, run_id, resume=resume)
