"""PostgreSQL run ledger. One writer per world, independent commits across worlds."""

import os
from pathlib import Path

from .store import encode, restore, snapshot_bytes


def connect():
    if not os.getenv("NODERA_DATABASE_URL"):
        raise ValueError("set NODERA_DATABASE_URL to use the PostgreSQL backend")
    try:
        import psycopg
    except ImportError as exc:
        raise ValueError("install the PostgreSQL extra with python3 -m pip install '.[postgres]'") from exc
    try:
        return psycopg.connect(
            os.environ["NODERA_DATABASE_URL"], autocommit=True, application_name="nodera", connect_timeout=10
        )
    except psycopg.Error:
        # A malformed connection string can appear verbatim in a driver exception.
        raise ValueError(
            "PostgreSQL connection failed. Check NODERA_DATABASE_URL and server access"
        ) from None


def initialize():
    with connect() as db, db.transaction():
        db.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))


class PostgresStore:
    backend = "postgres"

    def __init__(self, directory, run_id, *, resume=False):
        self.directory = Path(directory)
        self.run_id = run_id
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.marker = self.directory / "postgres.json"
        if not resume and (self.marker.exists() or (self.directory / "world.sqlite").exists()):
            raise FileExistsError(self.directory)
        self.db = connect()
        self.revision = None
        try:
            locked = self.db.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))", (run_id,)
            ).fetchone()[0]
            if not locked:
                raise ValueError("this world already has an active worker")
            row = self.db.execute("SELECT revision FROM nodera.runs WHERE run_id=%s", (run_id,)).fetchone()
            if row is None and resume:
                raise ValueError("unknown PostgreSQL run")
            if row is not None and not resume:
                raise FileExistsError("run ID already exists in PostgreSQL")
        except BaseException:
            self.close()
            raise

    def commit(self, state, events, receipts, boundary=False):
        snapshot = snapshot_bytes(state)
        rid = self.run_id
        if self.revision is None:
            # The marker is also sufficient to resume on another machine. No DSN is persisted.
            with self.marker.open("x", encoding="utf-8") as file:
                file.write(encode({"run_id": rid}))
            try:
                self.db.execute(
                    """
                    INSERT INTO nodera.runs(run_id,config,engine_version,last_turn,status,state)
                    VALUES (%s,%s,%s,0,'running',%s)
                """,
                    (rid, encode(state["config"]), state["version"], snapshot),
                )
            except BaseException:
                self.marker.unlink(missing_ok=True)
                raise
            self.revision = 0
            return
        with self.db.transaction(), self.db.cursor() as cursor:
            cursor.execute(
                """
                UPDATE nodera.runs SET state=%s, last_turn=%s, status=%s, reason=%s,
                    revision=revision+1, updated_at=now()
                WHERE run_id=%s AND revision=%s AND status='running'
            """,
                (snapshot, state["turn"], state["status"], state["reason"], rid, self.revision),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("stale or finalized run")
            if events:
                first = state["serial"] - len(events) + 1
                with cursor.copy(
                    "COPY nodera.events (run_id,seq,event_id,turn,service_id,body) FROM STDIN"
                ) as copy:
                    for seq, event in enumerate(events, first):
                        copy.write_row(
                            (rid, seq, event["event_id"], event["turn"], event["service_id"], encode(event))
                        )
            if receipts:
                with cursor.copy(
                    "COPY nodera.requests (run_id,actor,request_id,turn,fingerprint,response) FROM STDIN"
                ) as copy:
                    for row in receipts:
                        copy.write_row((rid, *row))
            for event in events:
                if event["kind"] == "reminder":
                    cursor.execute(
                        "INSERT INTO nodera.reminders VALUES (%s,%s,%s)",
                        (rid, event["owner"], event["data"]["schedule_id"]),
                    )
            if boundary:
                cursor.execute(
                    "INSERT INTO nodera.sessions VALUES (%s,%s,%s)", (rid, state["turn"], snapshot)
                )
        self.revision += 1

    def _fetch(self, ids):
        # A large population can reference hundreds of thousands of observations.
        # Bound the array parameter and libpq result buffer during recovery.
        for start in range(0, len(ids), 4096):
            chunk = ids[start : start + 4096]
            for row in self.db.execute(
                "SELECT body FROM nodera.events WHERE run_id=%s AND event_id=ANY(%s)", (self.run_id, chunk)
            ):
                yield row[0]

    def load(self):
        self.revision, snapshot = self.db.execute(
            "SELECT revision,state FROM nodera.runs WHERE run_id=%s", (self.run_id,)
        ).fetchone()
        state = restore(snapshot, self._fetch)
        if state["run_id"] != self.run_id:
            raise ValueError("checkpoint run ID mismatch")
        return state

    def lookup(self, actor, request_id):
        return self.db.execute(
            """
            SELECT fingerprint,response FROM nodera.requests
            WHERE run_id=%s AND actor=%s AND request_id=%s
        """,
            (self.run_id, actor, request_id),
        ).fetchone()

    def lines(self):
        with self.db.transaction(), self.db.cursor(name="audit_export") as cursor:
            cursor.execute("SELECT body FROM nodera.events WHERE run_id=%s ORDER BY seq", (self.run_id,))
            for row in cursor:
                yield row[0]

    def close(self):
        self.db.close()
