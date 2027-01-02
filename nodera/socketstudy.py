"""Recount the registered TCP study from immutable clock observations and job identities."""

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from . import elapsed, frontierclock, research
from .academy import require
from .comparison import _published, _read

PROTOCOL = "4a5d8cc7718abf908cc4bd7cf80a052ae8c8077f"
SOURCES = {
    **elapsed.SOURCES,
    "quick_relay.py": frontierclock.POLICY,
    "sprint.py": "202316d81e9cc5aa5acb93c2d9df17a59e2aca7ff01cc2e7343429c7aaa6f3ed",
    "research.py": "cfd951483446fbabf6b50666e1cccec98a798cf3536a1f59491a53f86998dc78",
    "socketpool.py": "47d1a8e2b3c62493621e2b68bff8bf2fafcefa3c59f4334ed2b2ee9e2e7c770c",
}
ORDERS = (("1", "2", "4", "8", "F"), ("F", "8", "4", "2", "1"), ("4", "F", "1", "8", "2"))
TASKS = tuple(
    (family, start + i) for i in range(64) for family, start in (("layered", 410001), ("mixed", 420001))
)
COLUMNS = (
    "round",
    "position",
    "condition",
    "elapsed_ns",
    "unique",
    "executions",
    "dropped",
    "restarts",
    "duplicates",
    "result_sha256",
    "trace_sha256",
)
REFERENCE = ("id", "family", "seed", "solved", "attempts", "record_sha256")


def schedule():
    for block, order in enumerate(ORDERS, 1):
        for position, condition in enumerate(order, 1):
            yield block, position, condition


def identities(text):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == REFERENCE)
    hashes = []
    for i, (family, seed) in enumerate(TASKS):
        row = next(reader, None)
        require(row and tuple(row) == REFERENCE and all(row.values()), "missing reference")
        require((row["id"], row["family"], row["seed"]) == (str(i), family, str(seed)), "wrong job")
        require(0 <= int(row["solved"]) <= 64 and 384 <= int(row["attempts"]) <= 4608)
        require(re.fullmatch("[0-9a-f]{64}", row["record_sha256"]), "bad reference digest")
        hashes.append(row["record_sha256"])
    require(next(reader, None) is None, "extra reference")
    normal = [[i, "run", h] for i, h in enumerate(hashes)]
    dropped = [[i, "exit" if i in (3, 67) else "disconnect", hashes[i]] for i in range(3, 128, 16)]
    duplicated = [normal[i] for i in range(7, 128, 16)]
    return (
        research.digest(hashes),
        research.digest(normal),
        research.digest(sorted(normal + dropped + duplicated)),
    )


def report(trials, reference, environment):
    result, normal, faults = identities(reference)
    reader = csv.DictReader(io.StringIO(trials), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS)
    times = {k: [] for k in ORDERS[0]}
    for block, position, condition in schedule():
        row = next(reader, None)
        require(row and tuple(row) == COLUMNS and all(row.values()), "missing run")
        injected = condition == "F"
        expected = (128, 144, 8, 2, 8) if injected else (128, 128, 0, 0, 0)
        require(
            tuple(row[k] for k in COLUMNS[:3]) == (str(block), str(position), condition), "wrong schedule"
        )
        require(tuple(row[k] for k in COLUMNS[4:9]) == tuple(map(str, expected)), "incorrect recovery counts")
        require(
            row["result_sha256"] == result and row["trace_sha256"] == (faults if injected else normal),
            "unverified worker results",
        )
        ns = int(row["elapsed_ns"])
        require(str(ns) == row["elapsed_ns"] and ns > 0)
        times[condition].append(ns)
    require(next(reader, None) is None, "extra run")
    baseline = sum(times["1"])
    conditions = {}
    for name, durations in times.items():
        total = sum(durations)
        conditions[name] = dict(
            workers=8 if name == "F" else int(name),
            faults=name == "F",
            times_ns=durations,
            logical_jobs=384,
            jobs_per_second=384 * 10**9 / total,
            speedup=baseline / total,
            faster_rounds=sum(t < base for t, base in zip(durations, times["1"], strict=True)),
        )
    return dict(
        protocol_commit=PROTOCOL,
        sources_sha256=SOURCES,
        environment=environment,
        trials_sha256=hashlib.sha256(trials.encode()).hexdigest(),
        reference_sha256=hashlib.sha256(reference.encode()).hexdigest(),
        distinct_jobs=len(TASKS),
        runs=15,
        logical_jobs=1920,
        executions=1968,
        lost_replies=24,
        replacements=6,
        duplicate_replies=24,
        result_sha256=result,
        conditions=conditions,
        criterion_met=all(sum(times[key]) < baseline for key in ("8", "F")),
    )


def verify(root):
    root = Path(root)
    saved = _published(root, "socketpool")
    trials = _read(root / "socketpool" / "trials.csv", saved["trials_sha256"])
    reference = _read(root / "socketpool" / "reference.csv", saved["reference_sha256"])
    expected = report(trials, reference, saved["environment"])
    require(json.dumps(expected, sort_keys=True) == json.dumps(saved, sort_keys=True), "changed TCP summary")
    return expected
