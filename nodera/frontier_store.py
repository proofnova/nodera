"""One atomic checkpoint and one report row per completed frontier generation.

The coordinator owns the directory lease and the lifecycle manifest. The underlying
store stays "running" so a completed frontier can be extended. Its checkpoint is
the authority for the cursor, public simulation state and report checksum chain.
"""

import hashlib
import json
import os
import re
import zlib
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from . import FRONTIER_VERSION
from .batch import _read
from .store import encode, open_store

PROTOCOL = "frontier-v1"
MARKER = "journal.json"
BACKENDS = {"sqlite": "world.sqlite", "postgres": "postgres.json"}


def _digest(value):
    return hashlib.sha256(encode(value).encode("utf-8")).hexdigest()


def _object(value):
    """Detach caller-owned containers and reject lossy JSON conversions."""
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    saved = json.loads(encode(value))
    if saved != value:
        raise ValueError("expected JSON values with string keys")
    return saved


def _identity(directory, resume, backend):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("expected an existing, unlinked journal directory")
    names = (MARKER, *BACKENDS.values(), "world.sqlite-wal", "world.sqlite-shm", "world.sqlite-journal")
    for name in names:
        path = directory / name
        if path.is_symlink():
            raise ValueError("refusing linked frontier journal data")
        if not resume and path.exists():
            raise FileExistsError(path)
    if not resume:
        if backend not in BACKENDS:
            raise ValueError("unknown journal backend")
        return dict(format=PROTOCOL, backend=backend, run_id="frontier-" + uuid4().hex)

    marker = _read(directory / MARKER)
    backend, run_id = marker.get("backend"), marker.get("run_id")
    if (
        set(marker) != {"format", "backend", "run_id"}
        or marker["format"] != PROTOCOL
        or backend not in ("sqlite", "postgres")
        or not isinstance(run_id, str)
        or not re.fullmatch(r"frontier-[0-9a-f]{32}", run_id)
        or not (directory / BACKENDS[backend]).is_file()
        or any((directory / file).exists() for name, file in BACKENDS.items() if name != backend)
    ):
        raise ValueError("invalid frontier journal marker or backend")
    if backend == "postgres" and _read(directory / "postgres.json") != {"run_id": run_id}:
        raise ValueError("frontier PostgreSQL run ID mismatch")
    return marker


class Journal:
    """Create with a JSON config or resume with just the directory. Call under the coordinator lock."""

    def __init__(self, directory, *, config=None, backend="sqlite"):
        directory = Path(directory)
        resume = config is None
        marker = _identity(directory, resume, backend)
        self.backend = marker["backend"]
        self.run_id = marker["run_id"]
        if not resume:
            self._config = _object(config)
        self.store = open_store(directory, backend=self.backend, run_id=self.run_id, resume=resume)
        try:
            if resume:
                self._restore()
            else:
                self._current = self._checkpoint(0, {}, self._anchor())
                self.store.commit(self._current, [], [])
                with (directory / MARKER).open("x", encoding="utf-8") as output:
                    output.write(encode(marker))
                    output.flush()
                    os.fsync(output.fileno())
        except BaseException:
            self.close()
            raise

    def _anchor(self):
        return _digest([PROTOCOL, self.run_id, self._config])

    def _checkpoint(self, generation, state, head):
        record = dict(
            kind="frontier",
            protocol=PROTOCOL,
            version=FRONTIER_VERSION,
            run_id=self.run_id,
            backend=self.backend,
            config=self._config,
            agents={},
            status="running",
            reason=None,
            turn=generation,
            serial=generation,
            state=state,
            head=head,
        )
        record["checksum"] = _digest(record)
        return record

    def _restore(self):
        try:
            saved = self.store.load()
            self._config = saved["config"]
            n = saved["turn"]
            if (
                type(n) is not int
                or n < 0
                or not isinstance(self._config, dict)
                or not isinstance(saved["state"], dict)
                or encode(saved) != encode(self._checkpoint(n, saved["state"], saved["head"]))
            ):
                raise ValueError("frontier checkpoint or run ID mismatch")
            self._current = saved
        except (KeyError, TypeError, AttributeError, zlib.error, json.JSONDecodeError) as exc:
            raise ValueError("invalid frontier checkpoint") from exc
        # Do not expose a resumable state until every preceding report row is accounted for.
        for _ in self.rows():
            pass

    @property
    def generation(self):
        return self._current["turn"]

    @property
    def config(self):
        return deepcopy(self._config)

    @property
    def state(self):
        return deepcopy(self._current["state"])

    def _event(self, generation, row, previous):
        if (
            not isinstance(row, dict)
            or type(row.get("generation")) is not int
            or row["generation"] != generation
        ):
            raise ValueError("frontier row generation mismatch")
        event = dict(
            event_id=f"g{generation:08}",
            run_id=self.run_id,
            turn=generation,
            kind="generation",
            service_id="frontier",
            data=row,
        )
        event["checksum"] = _digest([previous, event])
        return event

    def append(self, generation, state, row):
        """Advance the in-memory cursor only after the backend commits both records."""
        if type(generation) is not int or generation != self.generation + 1:
            raise ValueError("expected the next frontier generation")
        event = self._event(generation, _object(row), self._current["head"])
        checkpoint = self._checkpoint(generation, _object(state), event["checksum"])
        self.store.commit(checkpoint, [event], [])
        self._current = checkpoint

    def rows(self):
        """Stream verified rows. Exhaust the iterator before publishing a report."""
        head, count = self._anchor(), 0
        for count, line in enumerate(self.store.lines(), 1):
            if not isinstance(line, str):
                raise ValueError("invalid frontier event body")
            event = json.loads(line)
            if not isinstance(event, dict) or count > self.generation:
                raise ValueError("unexpected frontier event")
            expected = self._event(count, event.get("data"), head)
            # Both ledgers store the same JSON text. Check the entire envelope, including identity.
            if encode(expected) != line:
                raise ValueError(f"frontier event or checksum mismatch at generation {count}")
            head = expected["checksum"]
            yield expected["data"]
        if count != self.generation or head != self._current["head"]:
            raise ValueError("frontier ledger does not match checkpoint")

    def close(self):
        self.store.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
