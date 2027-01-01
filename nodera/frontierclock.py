"""Audit a wave-stopping work queue against the generation-stopping ledger."""

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from . import elapsed
from .academy import require
from .comparison import _published, _read

PROTOCOL = "d0bd074c163ddbd69c781461d6c98aac8984be98"
POLICY = "9c6ab51864298740b6835e1f18136803ea9deea5d613ba190b3608623a85e6c5"
FAMILIES = {"layered": 230001, "mixed": 240001}
ARMS = ("ledger", "frontier")
COLUMNS = (*elapsed.COLUMNS, "batch_sizes")


def schedule():
    for i in range(64):
        for family, start in FAMILIES.items():
            for pair in range(2):
                order = ARMS if (i + pair) % 2 == 0 else ARMS[::-1]
                for position, arm in enumerate(order, 1):
                    yield family, start + i, pair + 1, position, arm


def score(arm, ns, counts, sizes):
    require(arm in ARMS and type(ns) is int and ns > 0)
    require(len(sizes) == len(counts) and 1 <= len(sizes) <= 45 and sizes[0] == 384)
    require(all(0 <= n <= 64 for n in counts))
    require(all(0 <= n - m <= b for m, n, b in zip(counts[:-1], counts[1:], sizes[1:], strict=True)))
    if arm == "ledger":
        require(all(b == 384 for b in sizes))
        return elapsed.score(ns, counts)
    require(all(1 <= n <= 96 for n in sizes[1:]) and all(n < 32 for n in counts[:-1]))
    # If no candidate remains after a short wave with no discovery, the queue is exhausted.
    for i in range(1, len(counts) - 1):
        require(sizes[i] == 96 or counts[i] > counts[i - 1], "continued after exhausting queue")
    reached = counts[-1] >= 32
    miss = not reached or ns > elapsed.LIMIT_NS
    return dict(
        scored_ns=elapsed.LIMIT_NS if miss else ns,
        miss=int(miss),
        reached=int(reached),
        wait=(len(counts) + 2) // 4 if reached else 12,
        proposals=sum(sizes),
    )


def parse(text):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS)
    starts, states, rows = {}, {}, []
    for i, item in enumerate(schedule(), 1):
        row = next(reader, None)
        require(row and tuple(row) == COLUMNS and all(row.values()), "missing run")
        require(tuple(row[k] for k in COLUMNS[:6]) == tuple(map(str, (i, *item))), "incorrect order")
        family, seed, pair, position, arm = item
        counts = [int(v) for v in row["cumulative"].split("|")]
        sizes = [int(v) for v in row["batch_sizes"].split("|")]
        digest = row["catalogue_sha256"]
        require(re.fullmatch("[0-9a-f]{64}", digest))
        ns = int(row["elapsed_ns"])
        derived = score(arm, ns, counts, sizes)
        require(all(str(v) == row[k] for k, v in derived.items()), "inconsistent score")
        require(starts.setdefault(seed, counts[0]) == counts[0], "different initial scores")
        path = (counts, sizes, digest)
        require(states.setdefault((seed, arm), path) == path, "repetition changed policy outcome")
        rows.append(dict(row, seed=seed, pair=pair, position=position, elapsed_ns=ns, **derived))
    require(next(reader, None) is None, "extra run")
    return rows


def cohort(rows):
    arms = {}
    savings = {}
    for name in ARMS:
        records = [r for r in rows if r["arm"] == name]
        arms[name] = dict(
            **elapsed._arm(records), mean_proposals=sum(r["proposals"] for r in records) / len(records)
        )
        for r in records:
            seed = r["seed"]
            savings[seed] = savings.get(seed, 0) + (1 if name == "ledger" else -1) * r["scored_ns"]
    ok = arms["frontier"]["misses"] <= arms["ledger"]["misses"]
    saved = sum(savings.values())
    return dict(
        seeds=len(savings),
        arms=arms,
        wins=sum(d > 0 for d in savings.values()),
        ties=sum(d == 0 for d in savings.values()),
        losses=sum(d < 0 for d in savings.values()),
        mean_saved_ms=saved / (len(rows) // 2 * 1_000_000),
        misses_not_increased=ok,
        criterion_met=saved > 0 and ok,
    )


def report(text, environment):
    rows = parse(text)
    groups = {name: cohort([r for r in rows if r["family"] == name]) for name in FAMILIES}
    return dict(
        protocol_commit=PROTOCOL,
        sources_sha256={**elapsed.SOURCES, "quick_relay.py": POLICY},
        deadline_ns=elapsed.LIMIT_NS,
        trials_sha256=hashlib.sha256(text.encode()).hexdigest(),
        environment=environment,
        families=groups,
        runs=len(rows),
        criterion_met=all(g["criterion_met"] for g in groups.values()),
    )


def verify(root):
    root = Path(root)
    saved = _published(root, "frontierclock")
    text = _read(root / "frontierclock" / "trials.csv", saved["trials_sha256"])
    expected = report(text, saved["environment"])
    require(
        json.dumps(expected, sort_keys=True) == json.dumps(saved, sort_keys=True), "changed timing summary"
    )
    return expected
