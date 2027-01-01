"""Check NODERA experiments or civilization lineages using only offline exports."""

import argparse
import json
import math
import os
import re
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


def _lineage(directory):
    info = _read(directory / "lineage.json")
    if (
        not re.fullmatch(r"[0-9a-f]{32}", info["lineage_id"])
        or type(info["paired"]) is not bool
        or any(type(info[k]) is not int for k in ("generations", "seed", "completed", "total"))
        or info["generations"] < 1
        or info["status"] != "completed"
        or info["completed"] != info["total"]
        or info["total"] != info["generations"] * (2 if info["paired"] else 1)
    ):
        raise ValueError(f"{directory}: invalid or incomplete lineage")
    with os.scandir(directory) as entries:
        count = sum(
            entry.is_dir() and (entry.name.startswith("g") or (Path(entry.path) / "run.json").exists())
            for entry in entries
        )
    if count != info["total"]:
        raise ValueError(f"{directory}: missing or extra generation directories")
    return info


def _generation(directory, info, number, mode):
    path = directory / f"g{number:04}-{mode}-{info['lineage_id']}"
    run = _read(path / "run.json")
    record = _read(path / "generation.json")
    row = record["row"]
    seed = info["seed"] + number - 1
    if (
        run["run_id"] != path.name
        or run["status"] != "completed"
        or run["reason"] not in ("turn_limit", "budget_exhausted")
        or run["engine_version"] != info["engine_version"]
        or run["backend"] != info["backend"]
        or _canonical([row["generation"], row["condition"], row["seed"], row["last_turn"], row["agents"]])
        != _canonical([number, mode, seed, run["last_turn"], info["agents"]])
        or _canonical([run["seed"], run["config"]["seed"]]) != _canonical([seed, seed])
        or any(_canonical(run["config"][k]) != _canonical(info[k]) for k in ("agents", "turns"))
    ):
        raise ValueError(f"{path}: incomplete world or wrong generation, mode or plan")
    return (path, run), _canonical(record)


def verify_civilizations(reference, candidate):
    """Compare complete lineages in plan order, allowing distinct IDs and storage backends."""
    left, right = _lineage(reference), _lineage(candidate)
    for key in (left.keys() | right.keys()) - {"lineage_id", "backend"}:
        if _canonical(left[key]) != _canonical(right[key]):
            raise ValueError(f"lineage.json: plans differ on {key}")
    events = 0
    modes = ("inherit", "reset") if left["paired"] else ("inherit",)
    for number in range(1, left["generations"] + 1):
        for mode in modes:
            a, first = _generation(reference, left, number, mode)
            b, second = _generation(candidate, right, number, mode)
            if first != second:
                raise ValueError(f"generation {number}/{mode}: generation.json differs")
            events += _pair(a, b)
    for name in ("generations.csv", "civilization.json", "chronicle.md"):
        with (reference / name).open("rb") as a, (candidate / name).open("rb") as b:
            if not a.peek(1):
                raise ValueError(f"{name} is empty")
            while True:
                block = a.read(65536)
                if block != b.read(65536):
                    raise ValueError(f"{name} differs")
                if not block:
                    break
    return left["total"], events


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True, help="complete reference experiment")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seeds", type=int, help="check seeds 1 through N (default 20)")
    mode.add_argument("--civilization", action="store_true", help="compare two complete lineages")
    parser.add_argument("candidates", type=Path, nargs="+", help="combined candidate experiment folders")
    args = parser.parse_args(argv)
    try:
        if args.civilization:
            if len(args.candidates) != 1:
                parser.error("--civilization requires exactly one candidate lineage")
            runs, events = verify_civilizations(args.reference, args.candidates[0])
            scope = "two lineages and their reports"
        else:
            seeds = 20 if args.seeds is None else args.seeds
            runs, events = verify(args.reference, args.candidates, seeds)
            scope = f"{seeds:,} seeds"
    except (KeyError, OSError, ValueError, TypeError, OverflowError, sqlite3.Error) as error:
        print(f"Verification failed: {error}", file=sys.stderr)
        return 1
    print(f"Verified {runs:,} runs, {runs:,} summaries and {events:,} events ({scope}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
