"""Local or shared public inbox and atomic, independent destination claims."""

import hashlib
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import uuid4

from . import postgres

SOURCE = "urn:nodera:simulation"
LEASE_SECONDS = 120
ATTEMPT_LIMIT = 5
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
ID = re.compile(r"[0-9a-f]{64}")
_LOCAL = """
CREATE TABLE IF NOT EXISTS briefs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, namespace TEXT NOT NULL, id TEXT NOT NULL,
    body TEXT NOT NULL, UNIQUE (namespace,id)
);
CREATE INDEX IF NOT EXISTS inbox_order ON briefs(namespace,seq);
CREATE TABLE IF NOT EXISTS deliveries (
    namespace TEXT NOT NULL, id TEXT NOT NULL, channel TEXT NOT NULL, binding TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued','sending','retry','sent','failed','unknown')),
    attempts INTEGER NOT NULL DEFAULT 0, code TEXT NOT NULL DEFAULT 'queued',
    due INTEGER NOT NULL DEFAULT 0, lease TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (namespace,id,channel), FOREIGN KEY (namespace,id) REFERENCES briefs(namespace,id)
);
CREATE INDEX IF NOT EXISTS delivery_queue ON deliveries(namespace,status,due,channel);
"""


def _pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(_pack(value).encode()).hexdigest()


def envelope(data):
    """Same public content in the same language has one stable identity."""
    if not isinstance(data, dict) or not re.fullmatch(r"[a-z][a-z_]{0,39}", data.get("kind", "")):
        raise ValueError("invalid public brief kind")
    return dict(
        specversion="1.0",
        source=SOURCE,
        id=digest(data),
        type=f"org.nodera.{data['kind']}.brief",
        datacontenttype="application/json",
        time=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        data=data,
    )


def _event(row):
    if row is None:
        return None
    event = json.loads(row[0])
    if event["id"] != digest(event["data"]) or event["id"] != row[1]:
        raise ValueError("inbox entry does not match its content")
    return event


class Inbox:
    """Serialize single-connection access, with DB claims across processes and hosts."""

    def __init__(self, directory, *, backend="sqlite", namespace="default"):
        if backend not in ("postgres", "sqlite") or not NAME.fullmatch(namespace):
            raise ValueError("invalid inbox store or namespace")
        self.namespace = namespace
        self.directory = Path(directory)
        if namespace != "default":
            self.directory /= namespace
        self.backend = backend
        self.lock = RLock()
        if self.directory.is_symlink():
            raise ValueError("refusing linked inbox")
        self.directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        if backend == "postgres":
            self.db = postgres.connect()
            try:
                self.db.execute("SELECT 1 FROM nodera.briefs LIMIT 0")
            except Exception:
                self.db.close()
                raise ValueError("inbox unavailable. Run init-db as owner and check permissions") from None
        else:
            path = self.directory / "inbox.sqlite"
            if any(Path(str(path) + suffix).is_symlink() for suffix in ("", "-wal", "-shm", "-journal")):
                raise ValueError("refusing linked inbox files")
            path.touch(mode=0o600, exist_ok=True)
            self.db = sqlite3.connect(path, timeout=15, check_same_thread=False, isolation_level=None)
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript(_LOCAL)

    @contextmanager
    def _access(self):
        with self.lock:
            if self.backend != "postgres":
                yield
                return
            import psycopg

            try:
                yield
            except psycopg.Error:
                raise RuntimeError("inbox database operation failed. Check access and schema") from None

    @contextmanager
    def _transaction(self):
        with self._access():
            if self.backend == "postgres":
                with self.db.transaction():
                    yield
            else:
                self.db.execute("BEGIN IMMEDIATE")
                with self.db:
                    yield

    def _sql(self, query, *params):
        return self._execute(query, self.namespace, *params)

    def _execute(self, query, *params):
        if self.backend == "postgres":
            query = query.replace("@", "nodera.").replace("?", "%s")
        else:
            query = query.replace("@", "")
        return self.db.execute(query, params)

    def publish(self, data, destinations=()):
        """Insert the event and all requested delivery rows, or none of them."""
        event = envelope(data)
        key = event["id"]
        with self._transaction():
            self._sql(
                "INSERT INTO @briefs(namespace,id,body) VALUES (?,?,?) ON CONFLICT(namespace,id) DO NOTHING",
                key,
                _pack(event),
            )
            for name, binding in destinations:
                if not NAME.fullmatch(name) or not ID.fullmatch(binding):
                    raise ValueError("invalid delivery identity")
                self._sql(
                    """INSERT INTO @deliveries(namespace,id,channel,binding,status)
                          VALUES (?,?,?,?,'queued') ON CONFLICT(namespace,id,channel) DO NOTHING""",
                    key,
                    name,
                    binding,
                )
            return self.get_event(key)

    def get_event(self, event_id):
        with self._access():
            return _event(
                self._sql("SELECT body,id FROM @briefs WHERE namespace=? AND id=?", event_id).fetchone()
            )

    def list_events(self, limit=20, before=None):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with self._access():
            sql = "SELECT body,id FROM @briefs WHERE namespace=?"
            params = []
            if before is not None:
                marker = self._sql("SELECT seq FROM @briefs WHERE namespace=? AND id=?", before).fetchone()
                if not marker:
                    raise ValueError("unknown cursor")
                sql += " AND seq<?"
                params.append(marker[0])
            rows = self._sql(sql + " ORDER BY seq DESC LIMIT ?", *params, limit)
            return [_event(row) for row in rows]

    def _expire(self, now):
        # We cannot know whether the remote service committed a request before a crash.
        self._sql(
            """UPDATE @deliveries SET status='unknown',code='lease_expired',lease=''
                     WHERE namespace=? AND status='sending' AND due<=?""",
            now,
        )

    def due(self, names, limit=100, *, after=None):
        if not names:
            return []
        with self._transaction():
            now = int(time.time())
            self._expire(now)
            placeholders = ",".join("?" for _ in names)
            cursor = "" if after is None else " AND (id,channel) > (?,?)"
            return self._sql(
                f"""SELECT id,channel FROM @deliveries WHERE namespace=?
                AND status IN ('queued','retry') AND due<=? AND channel IN ({placeholders})
                {cursor} ORDER BY id,channel LIMIT ?""",
                now,
                *names,
                *(after or ()),
                limit,
            ).fetchall()

    def receipts(self, event_id=None, limit=100):
        with self._transaction():
            self._expire(int(time.time()))
            where = "" if event_id is None else " AND id=?"
            params = () if event_id is None else (event_id,)
            rows = self._sql(
                """SELECT id,channel,status,attempts,code,due FROM @deliveries
                    WHERE namespace=?"""
                + where
                + " ORDER BY due DESC,id,channel LIMIT ?",
                *params,
                limit,
            )
            return [
                dict(zip(("id", "channel", "status", "attempts", "code", "due"), row, strict=True))
                for row in rows
            ]

    def delivery_states(self, key, destinations):
        """Inspect each requested binding without exposing it in a receipt."""
        with self._transaction():
            self._expire(int(time.time()))
            rows = self._sql("SELECT channel,binding,status FROM @deliveries WHERE namespace=? AND id=?", key)
            return {
                name: status if destinations[name] == binding else "destination_changed"
                for name, binding, status in rows
                if name in destinations
            }

    def claim(self, key, name, binding, *, manual=False, allow_duplicate=False):
        token = uuid4().hex
        now = int(time.time())
        with self._transaction():
            self._expire(now)
            row = self._sql(
                """SELECT binding,status,attempts,due FROM @deliveries
                WHERE namespace=? AND id=? AND channel=?""",
                key,
                name,
            ).fetchone()
            if not row:
                raise ValueError("delivery not queued")
            target, status, attempts, due = row
            if target != binding:
                return None, "destination_changed"
            if status in ("sent", "sending"):
                return None, status
            if status == "unknown" and not (manual and allow_duplicate):
                return None, "unknown"
            if status == "failed" and not manual:
                return None, "failed"
            if status == "retry" and due > now:
                return None, "retry"
            changed = self._execute(
                """UPDATE @deliveries SET lease=?,status='sending',due=?,attempts=attempts+1,
                    code='sending' WHERE namespace=? AND id=? AND channel=? AND status=? AND attempts=?""",
                token,
                now + LEASE_SECONDS,
                self.namespace,
                key,
                name,
                status,
                attempts,
            )
            return (token, "sending") if changed.rowcount == 1 else (None, "busy")

    def finish(self, key, name, lease, status, code, retry_after=0):
        if status not in ("sent", "failed", "retry", "unknown") or not re.fullmatch(
            r"[A-Za-z0-9_.-]{1,64}", code
        ):
            raise ValueError("invalid delivery result")
        with self._transaction():
            row = self._sql(
                """SELECT attempts FROM @deliveries
                WHERE namespace=? AND id=? AND channel=? AND status='sending' AND lease=?""",
                key,
                name,
                lease,
            ).fetchone()
            if not row:
                raise ValueError("lost delivery claim")
            attempts = row[0]
            if status == "retry" and attempts >= ATTEMPT_LIMIT:
                status, code = "failed", "retry_limit"
            now = int(time.time())
            delay = max(5 * 2 ** min(attempts, 7), min(int(retry_after), 604800)) if status == "retry" else 0
            changed = self._execute(
                """UPDATE @deliveries SET status=?,code=?,due=?,lease=''
               WHERE namespace=? AND id=? AND channel=? AND status='sending' AND lease=?""",
                status,
                code,
                now + delay,
                self.namespace,
                key,
                name,
                lease,
            )
            if changed.rowcount != 1:
                raise ValueError("lost delivery claim")
            return status

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()
