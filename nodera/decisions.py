"""Check the six-item allocation study from public item counts and score histograms."""

import csv
import hashlib
import io
import json
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path

from . import allocation_choice
from .academy import require
from .comparison import _published, _read

PROTOCOL = "1c75cb886a3a179515c31822bb6eefd71653b03d"
PROGRAM = "77ffa7878e878f17f3197ead86843a1f29017f7f"
WORKER = "5666ddde37c1fbef9e8c1c015f5e85a1c0680f4eda830607bf93c9d2be74ba56"
EVENTS = "ab0923b05dfabad586be568dc4886a3d001d29bb608aca985125581c643e9296"
INPUTS = "92c1d5c71b9cb9361787962b81e8c87db4bd653ca1d3781da18f1549193750b2"
PEOPLE = 20
DEADLINE = 22_000_000_000
GROUPS = ("low", "high", "all")
FIELDS = ("weights", "values", "capacity", "target")
COLUMNS = ("item", "complexity", *FIELDS, "key", "answer", "elapsed_ns", "yes", "no", "missing")


def key(weights, values, capacity, target):
    """Independent check of the answer key by inspecting all 64 subsets."""
    feasible = []
    for flags in product((0, 1), repeat=6):
        cost = sum(v * t for v, t in zip(weights, flags, strict=True))
        value = sum(v * t for v, t in zip(values, flags, strict=True))
        feasible.append(cost <= capacity and value >= target)
    return "yes" if any(feasible) else "no"


def parse(text):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS, "wrong columns")
    rows = []
    for item, row in enumerate(reader, 1):
        require(
            tuple(row) == COLUMNS and all(row.values()) and row["item"] == str(item),
            "missing or repeated problem",
        )
        require(row["complexity"] in ("low", "high"))
        for field in ("weights", "values"):
            row[field] = [int(t) for t in row[field].split("|")]
        for field in ("capacity", "target", "elapsed_ns", "yes", "no", "missing"):
            require(row[field].isascii() and row[field].isdecimal())
            row[field] = int(row[field])
        require(row["elapsed_ns"] > 0 and row["yes"] + row["no"] + row["missing"] == PEOPLE)
        task = {k: row[k] for k in FIELDS}
        prediction = allocation_choice.choose(**task)
        require(row["key"] == key(**task), "inconsistent reference key")
        require(row["answer"] in (prediction, "invalid", "timeout"), "inconsistent recorded choice")
        require(row["answer"] != "timeout" or row["elapsed_ns"] > DEADLINE)
        rows.append(row)
    require(len(rows) == 56 and Counter(r["complexity"] for r in rows) == {"low": 28, "high": 28})
    return rows


def compare(rows, histogram):
    n = len(rows)
    require(type(histogram) is list and len(histogram) == n + 1)
    require(all(type(count) is int and count >= 0 for count in histogram) and sum(histogram) == PEOPLE)
    human = sum(r[r["key"]] for r in rows)
    require(sum(i * count for i, count in enumerate(histogram)) == human, "inconsistent aggregate scores")
    strongest = max(i for i, count in enumerate(histogram) if count)
    program = sum(r["answer"] == r["key"] and r["elapsed_ns"] <= DEADLINE for r in rows)
    # Treat equal yes/no counts as a correct answer for the human panel.
    ties = sum(r["yes"] == r["no"] for r in rows)
    panel = sum(2 * r[r["key"]] >= r["yes"] + r["no"] for r in rows)
    advantage = Fraction(PEOPLE * program - human, PEOPLE * n)
    return dict(
        items=n,
        program_hits=program,
        human_hits=human,
        human_trials=n * PEOPLE,
        human_missing=sum(r["missing"] for r in rows),
        advantage_exact=str(advantage),
        advantage_pp=float(100 * advantage),
        best_hits=strongest,
        best_count=histogram[strongest],
        majority_hits=panel,
        vote_ties=ties,
        histogram=histogram,
        late=sum(r["elapsed_ns"] > DEADLINE for r in rows),
        invalid=sum(r["answer"] in ("invalid", "timeout") for r in rows),
        max_elapsed_ns=max(r["elapsed_ns"] for r in rows),
        criterion_met=program == n and advantage >= Fraction(1, 20),
        beats_best=program > strongest,
        beats_majority=program > panel,
    )


def summarize(text, histograms, environment):
    rows = parse(text)
    groups = {
        name: compare([r for r in rows if name == "all" or r["complexity"] == name], histograms[name])
        for name in GROUPS
    }
    require(groups["all"]["human_hits"] == groups["low"]["human_hits"] + groups["high"]["human_hits"])
    return dict(
        protocol_commit=PROTOCOL,
        program_commit=PROGRAM,
        worker_sha256=WORKER,
        events_sha256=EVENTS,
        inputs_sha256=INPUTS,
        trials_sha256=hashlib.sha256(text.encode("ascii")).hexdigest(),
        participants=PEOPLE,
        deadline_ns=DEADLINE,
        environment=environment,
        groups=groups,
        **{
            metric: all(g[metric] for g in groups.values())
            for metric in ("criterion_met", "beats_best", "beats_majority")
        },
    )


def verify(root):
    root = Path(root)
    report = _published(root, "decisions")
    text = _read(root / "decisions" / "trials.csv", report["trials_sha256"])
    _read(Path(allocation_choice.__file__), WORKER)
    histograms = {name: report["groups"][name]["histogram"] for name in GROUPS}
    actual = summarize(text, histograms, report["environment"])
    require(
        json.dumps(report, sort_keys=True) == json.dumps(actual, sort_keys=True),
        "inconsistent decision report",
    )
    return actual
