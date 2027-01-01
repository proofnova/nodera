"""One atomic checkpoint and one report row per completed generation.

The coordinator owns the directory lease and the lifecycle manifest. The underlying
store stays "running" so a completed experiment can be extended. Its checkpoint is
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

from . import COMMONS_VERSION, FRONTIER_VERSION
from .batch import _read
from .store import encode, open_store

PROTOCOL = "frontier-v1"
COMMONS_PROTOCOL = "commons-v1"
_PROTOCOLS = {PROTOCOL: ("frontier", FRONTIER_VERSION), COMMONS_PROTOCOL: ("commons", COMMONS_VERSION)}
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


def _identity(directory, resume, backend, protocol, kind):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("expected an existing, unlinked journal directory")
    names = (MARKER, *BACKENDS.values(), "world.sqlite-wal", "world.sqlite-shm", "world.sqlite-journal")
    for name in names:
        path = directory / name
        if path.is_symlink():
            raise ValueError(f"refusing linked {kind} journal data")
        if not resume and path.exists():
            raise FileExistsError(path)
    if not resume:
        if backend not in BACKENDS:
            raise ValueError("unknown journal backend")
        return dict(format=protocol, backend=backend, run_id=kind + "-" + uuid4().hex)

    marker = _read(directory / MARKER)
    backend, run_id = marker.get("backend"), marker.get("run_id")
    if (
        set(marker) != {"format", "backend", "run_id"}
        or marker["format"] != protocol
        or backend not in ("sqlite", "postgres")
        or not isinstance(run_id, str)
        or not re.fullmatch(kind + r"-[0-9a-f]{32}", run_id)
        or not (directory / BACKENDS[backend]).is_file()
        or any((directory / file).exists() for name, file in BACKENDS.items() if name != backend)
    ):
        raise ValueError(f"invalid {kind} journal marker or backend")
    if backend == "postgres" and _read(directory / "postgres.json") != {"run_id": run_id}:
        raise ValueError(f"{kind} PostgreSQL run ID mismatch")
    return marker


class Journal:
    """Create with a JSON config or resume with just the directory. Call under the coordinator lock."""

    def __init__(self, directory, *, config=None, backend="sqlite", protocol=PROTOCOL, plan=None):
        if (
            protocol not in _PROTOCOLS
            or plan is not None
            and (protocol != COMMONS_PROTOCOL or config is None)
        ):
            raise ValueError("invalid journal protocol or plan")
        self.protocol = protocol
        self.kind, self.version = _PROTOCOLS[protocol]
        directory = Path(directory)
        resume = config is None
        marker = _identity(directory, resume, backend, protocol, self.kind)
        self.backend = marker["backend"]
        self.run_id = marker["run_id"]
        if not resume:
            self._config = _object(config)
            plan = {} if plan is None else _object(plan)
        self.store = open_store(directory, backend=self.backend, run_id=self.run_id, resume=resume)
        try:
            if resume:
                self._restore()
            else:
                self._current = self._checkpoint(0, {}, self._anchor(), plan)
                self.store.commit(self._current, [], [])
                with (directory / MARKER).open("x", encoding="utf-8") as output:
                    output.write(encode(marker))
                    output.flush()
                    os.fsync(output.fileno())
        except BaseException:
            self.close()
            raise

    def _anchor(self):
        return _digest([self.protocol, self.run_id, self._config])

    def _checkpoint(self, generation, state, head, plan):
        record = dict(
            kind=self.kind,
            protocol=self.protocol,
            version=self.version,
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
        if self.protocol == COMMONS_PROTOCOL:
            if not isinstance(plan, dict):
                raise ValueError("invalid commons journal plan")
            record["plan"] = plan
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
                or encode(saved)
                != encode(self._checkpoint(n, saved["state"], saved["head"], saved.get("plan")))
            ):
                raise ValueError(f"{self.kind} checkpoint or run ID mismatch")
            self._current = saved
        except (KeyError, TypeError, AttributeError, zlib.error, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid {self.kind} checkpoint") from exc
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

    @property
    def plan(self):
        return deepcopy(self._current.get("plan"))

    def revise_plan(self, plan):
        """Commit an approved extension without rewriting a generation or changing its immutable config."""
        if self.protocol != COMMONS_PROTOCOL:
            raise ValueError("this journal does not support plan amendments")
        checkpoint = self._checkpoint(
            self.generation, self._current["state"], self._current["head"], _object(plan)
        )
        self.store.commit(checkpoint, [], [])
        self._current = checkpoint

    def _event(self, generation, row, previous):
        if (
            not isinstance(row, dict)
            or type(row.get("generation")) is not int
            or row["generation"] != generation
        ):
            raise ValueError(f"{self.kind} row generation mismatch")
        event = dict(
            event_id=f"g{generation:08}",
            run_id=self.run_id,
            turn=generation,
            kind="generation",
            service_id=self.kind,
            data=row,
        )
        event["checksum"] = _digest([previous, event])
        return event

    def append(self, generation, state, row):
        """Advance the in-memory cursor only after the backend commits both records."""
        if type(generation) is not int or generation != self.generation + 1:
            raise ValueError(f"expected the next {self.kind} generation")
        event = self._event(generation, _object(row), self._current["head"])
        checkpoint = self._checkpoint(
            generation, _object(state), event["checksum"], self._current.get("plan")
        )
        self.store.commit(checkpoint, [event], [])
        self._current = checkpoint

    def rows(self):
        """Stream verified rows. Exhaust the iterator before publishing a report."""
        head, count = self._anchor(), 0
        for count, line in enumerate(self.store.lines(), 1):
            if not isinstance(line, str):
                raise ValueError(f"invalid {self.kind} event body")
            event = json.loads(line)
            if not isinstance(event, dict) or count > self.generation:
                raise ValueError(f"unexpected {self.kind} event")
            expected = self._event(count, event.get("data"), head)
            # Both ledgers store the same JSON text. Check the entire envelope, including identity.
            if encode(expected) != line:
                raise ValueError(f"{self.kind} event or checksum mismatch at generation {count}")
            head = expected["checksum"]
            yield expected["data"]
        if count != self.generation or head != self._current["head"]:
            raise ValueError(f"{self.kind} ledger does not match checkpoint")

    def close(self):
        self.store.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
