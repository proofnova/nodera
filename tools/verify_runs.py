"""Check NODERA event and summary parity across experiment directories, offline."""

import argparse
import json
import math
import os
import sqlite3
import sys
from contextlib import closing
from itertools import zip_longest
from pathlib import Path

CONDITIONS = ("base", "shuffle", "solo")
RUN_FIELDS = ("seed", "condition", "policy", "last_turn", "reason", "balances")
WORLD_FIELDS = (*RUN_FIELDS, "config", "policy_version", "session_id", "roots")


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate JSON key")
    return data


def _object(text, where):
    try:
        value = json.loads(text, object_pairs_hook=_unique)
    except (ValueError, UnicodeError) as error:
        raise ValueError(f"{where}: invalid JSON") from error
    if not isinstance(value, dict):
        raise ValueError(f"{where}: expected a JSON object")
    return value


def _canonical(value):
    # JSON type equality matters here. Python alone considers True equal to 1.
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False)


def _read(path):
    return _object(path.read_bytes(), path)


def _index(db, side, folders, seeds):
    for folder in folders:
        found = False
        with os.scandir(folder) as entries:
            for entry in entries:
                if not entry.is_dir():
                    continue
                path = Path(entry.path)
                if not any((path / name).exists() for name in ("run.json", "events.jsonl", "summary.json")):
                    continue
                found = True
                run = _read(path / "run.json")
                seed, condition, key = run.get("seed"), run.get("condition"), run.get("run_id")
                if type(seed) is not int or not 1 <= seed <= seeds or condition not in CONDITIONS:
                    raise ValueError(f"{path}: unexpected seed or condition")
                if not isinstance(key, str) or not key or run.get("status") != "completed":
                    raise ValueError(f"{path}: invalid or incomplete run")
                if run.get("reason") not in ("budget_exhausted", "turn_limit"):
                    raise ValueError(f"{path}: abnormal termination")
                try:
                    db.execute("INSERT INTO runs VALUES (?,?,?,?,?)", (side, seed, condition, key, str(path)))
                except sqlite3.IntegrityError as error:
                    raise ValueError(f"{side}: duplicate run ID or seed/condition at {path}") from error
        if not found:
            raise ValueError(f"{folder}: no exported runs found")


def _ordered(db, side, seeds):
    rows = db.execute(
        "SELECT seed, condition, id, path FROM runs WHERE side=? ORDER BY seed, condition", (side,)
    )
    for seed in range(1, seeds + 1):
        for condition in CONDITIONS:
            item = next(rows, None)
            if item is None or item[:2] != (seed, condition):
                raise ValueError(f"{side}: missing run for seed {seed}/{condition}")
            path = Path(item[3])
            run = _read(path / "run.json")
            if (run["seed"], run["condition"], run["run_id"]) != item[:3]:
                raise ValueError(f"{path}: run metadata changed while checking")
            yield path, run


def _summary(path, run):
    record = _read(path / "summary.json")
    if record.pop("run_id", None) != run["run_id"]:
        raise ValueError(f"{path}: foreign summary run ID")
    elapsed = record.pop("elapsed_seconds", None)
    if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
        raise ValueError(f"{path}: invalid summary timing")
    for field in RUN_FIELDS:
        if _canonical(record[field]) != _canonical(run[field]):
            raise ValueError(f"{path}: summary disagrees with run.json on {field}")
    return _canonical(record)


def _ledger(path, run):
    count = turn = 0
    finished = False
    ledger = path / "events.jsonl"
    prefix = run["run_id"] + "-"
    with ledger.open("rb") as source:
        for count, line in enumerate(source, 1):
            where = f"{ledger}:{count}"
            event = _object(line, where)
            if event.pop("run_id", None) != run["run_id"]:
                raise ValueError(f"{where}: foreign event run ID")
            if event.get("event_id") != f"e{count:07}":
                raise ValueError(f"{where}: missing, duplicate or out-of-order event ID")
            if (
                finished
                or type(event.get("turn")) is not int
                or not max(1, turn) <= event["turn"] <= turn + 1
            ):
                raise ValueError(f"{where}: invalid turn or event after end")
            turn = event["turn"]
            data = event.get("data")
            if not isinstance(data, dict):
                raise ValueError(f"{where}: invalid event data")
            if event["kind"] == "action":
                request = data.get("request_id")
                if not isinstance(request, str) or not request:
                    raise ValueError(f"{where}: invalid request ID")
                # Keep a literal request ID distinct from a generated ID with the same suffix.
                if request.startswith(prefix):
                    data["request_id"] = {"generated_suffix": request[len(prefix) :]}
            if event["kind"] == "end":
                finished = True
                if turn != run["last_turn"] or data.get("reason") != run["reason"]:
                    raise ValueError(f"{where}: final event disagrees with run.json")
            yield _canonical(event)
    if not finished:
        raise ValueError(f"{ledger}: missing final event")
    if "event_count" in run and (type(run["event_count"]) is not int or run["event_count"] != count):
        raise ValueError(f"{ledger}: incorrect event_count in run.json")


def _pair(reference, candidate):
    left, right = reference[1], candidate[1]
    label = f"seed {left['seed']}/{left['condition']}"
    for field in WORLD_FIELDS:
        if _canonical(left[field]) != _canonical(right[field]):
            raise ValueError(f"{label}: run.json differs on {field}")
    if _summary(*reference) != _summary(*candidate):
        raise ValueError(f"{label}: summary.json differs")
    count = 0
    with closing(_ledger(*reference)) as a, closing(_ledger(*candidate)) as b:
        for count, (first, second) in enumerate(zip_longest(a, b), 1):
            if first != second:
                raise ValueError(f"{label}: events.jsonl:{count}: missing, extra or different event")
    return count


def verify(reference, candidates, seeds):
    """Compare one full reference set to the union of candidate partitions."""
    if type(seeds) is not int or seeds <= 0:
        raise ValueError("--seeds must be a positive integer")
    runs = events = 0
    # An unnamed temporary database indexes paths only. Closing it removes the index.
    with closing(sqlite3.connect("")) as db:
        db.executescript("""
            PRAGMA cache_size = -2048;
            PRAGMA temp_store = FILE;
            CREATE TABLE runs (
                side TEXT, seed INTEGER, condition TEXT, id TEXT, path TEXT,
                PRIMARY KEY(side, seed, condition), UNIQUE(side, id)
            );
        """)
        with db:
            _index(db, "reference", (reference,), seeds)
            _index(db, "candidate", candidates, seeds)
        for pair in zip(_ordered(db, "reference", seeds), _ordered(db, "candidate", seeds), strict=True):
            events += _pair(*pair)
            runs += 1
    return runs, events


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True, help="complete reference experiment")
    parser.add_argument("--seeds", type=int, default=20, help="check seeds 1 through N (default 20)")
    parser.add_argument("candidates", type=Path, nargs="+", help="combined candidate experiment folders")
    args = parser.parse_args(argv)
    try:
        runs, events = verify(args.reference, args.candidates, args.seeds)
    except (KeyError, OSError, ValueError, TypeError, OverflowError, sqlite3.Error) as error:
        print(f"Verification failed: {error}", file=sys.stderr)
        return 1
    print(f"Verified {runs:,} runs, {runs:,} summaries and {events:,} events ({args.seeds:,} seeds).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
