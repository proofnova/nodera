"""Audit paired wall-clock observations without assuming another clock reproduces them."""

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from .academy import require
from .comparison import _published, _read

PROTOCOL = "63bb59e2bacc26dfbe007dde3676b0f9f029f157"
SOURCES = {
    "relay.py": "47fdee278d11d60a8dc542e385849cb56c4fbc0de42cf5fd896abdec615bd877",
    "ledger.py": "f6e4fdcfbfe5c1534239d31723b0d9561540593731944248c3746a9889fc3953",
    "loom.py": "0fe0983c199f3aad025fb13a2289392662f6397c7c8d2d3c37c1b67f53557fe7",
    "core.py": "fbf981756d4e51f7892c170fa570972603b15f85281a9b8f5eb95a1476a09b8c",
}
FAMILIES = {"layered": 210001, "mixed": 220001}
ARMS = ("ledger", "relay")
SIZE = 64
LIMIT_NS = 250_000_000
COLUMNS = (
    "run",
    "family",
    "seed",
    "pair",
    "position",
    "arm",
    "elapsed_ns",
    "scored_ns",
    "miss",
    "reached",
    "wait",
    "proposals",
    "cumulative",
    "catalogue_sha256",
)


def schedule():
    """Each arm goes first and second once per seed. Reverse order on the next seed."""
    for offset in range(SIZE):
        for family, start in FAMILIES.items():
            for pair in range(2):
                order = ARMS if (offset + pair) % 2 == 0 else ARMS[::-1]
                for position, arm in enumerate(order, 1):
                    yield family, start + offset, pair + 1, position, arm


def score(ns, counts):
    """Only a completed generation can meet the goal. A late hit is a time miss."""
    require(type(ns) is int and ns > 0, "invalid elapsed time")
    require(1 <= len(counts) <= 12 and sorted(counts) == counts and 0 <= counts[0] <= counts[-1] <= 64)
    reached = counts[-1] >= 32
    require((reached or len(counts) == 12) and all(n < 32 for n in counts[:-1]), "wrong stop generation")
    miss = not reached or ns > LIMIT_NS
    return dict(
        scored_ns=LIMIT_NS if miss else ns,
        miss=int(miss),
        reached=int(reached),
        wait=len(counts) - int(reached),
        proposals=len(counts) * 384,
    )


def parse(text):
    """Check all 512 records, including timing-independent agreement across repetitions."""
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS, "wrong elapsed columns")
    rows, starts, paths = [], {}, {}
    for index, item in enumerate(schedule(), 1):
        row = next(reader, None)
        require(row and tuple(row) == COLUMNS and all(row.values()), "incomplete timing row")
        family, seed, pair, position, arm = item
        require(
            tuple(row[k] for k in COLUMNS[:6]) == tuple(map(str, (index, *item))), "wrong execution order"
        )
        counts = [int(x) for x in row["cumulative"].split("|")]
        require(row["cumulative"] == "|".join(map(str, counts)))
        digest = row["catalogue_sha256"]
        require(re.fullmatch("[0-9a-f]{64}", digest))
        require(starts.setdefault(seed, counts[0]) == counts[0], "different initial state")
        state = (counts, digest)
        require(paths.setdefault((seed, arm), state) == state, "different repeated outcome")
        ns = int(row["elapsed_ns"])
        require(str(ns) == row["elapsed_ns"])
        derived = score(ns, counts)
        require(all(str(v) == row[k] for k, v in derived.items()), "inconsistent timing or outcome")
        rows.append(dict(row, seed=seed, pair=pair, position=position, elapsed_ns=ns, **derived))
    require(next(reader, None) is None, "extra timing row")
    return rows


def _arm(records):
    n = len(records)
    charged = sum(r["scored_ns"] for r in records)
    return dict(
        runs=n,
        scored_ns=charged,
        mean_ms=charged / (n * 1_000_000),
        raw_mean_ms=sum(r["elapsed_ns"] for r in records) / (n * 1_000_000),
        mean_wait=sum(r["wait"] for r in records) / n,
        by_position_ms=[
            sum(r["scored_ns"] for r in records if r["position"] == pos) / (n // 2 * 1_000_000)
            for pos in (1, 2)
        ],
        misses=sum(r["miss"] for r in records),
        over_deadline=sum(r["elapsed_ns"] > LIMIT_NS for r in records),
        unreached=sum(1 - r["reached"] for r in records),
    )


def _cohort(rows):
    arms = {arm: _arm([r for r in rows if r["arm"] == arm]) for arm in ARMS}
    gains = {}
    for r in rows:
        seed = r["seed"]
        gains[seed] = gains.get(seed, 0) + (1 if r["arm"] == "ledger" else -1) * r["scored_ns"]
    saving = sum(gains.values())
    misses_ok = arms["relay"]["misses"] <= arms["ledger"]["misses"]
    return dict(
        seeds=len(gains),
        arms=arms,
        wins=sum(d > 0 for d in gains.values()),
        ties=sum(d == 0 for d in gains.values()),
        losses=sum(d < 0 for d in gains.values()),
        mean_saved_ms=saving / (len(rows) // 2 * 1_000_000),
        misses_not_increased=misses_ok,
        criterion_met=saving > 0 and misses_ok,
    )


def report(text, environment):
    rows = parse(text)
    groups = {family: _cohort([r for r in rows if r["family"] == family]) for family in FAMILIES}
    return dict(
        protocol_commit=PROTOCOL,
        sources_sha256=SOURCES,
        trials_sha256=hashlib.sha256(text.encode()).hexdigest(),
        environment=environment,
        deadline_ns=LIMIT_NS,
        runs=len(rows),
        families=groups,
        criterion_met=all(group["criterion_met"] for group in groups.values()),
    )


def verify(root):
    """Authenticate the published files and recompute all scores from recorded clocks."""
    root = Path(root)
    published = _published(root, "elapsed")
    text = _read(root / "elapsed" / "trials.csv", published["trials_sha256"])
    expected = report(text, published["environment"])
    require(
        json.dumps(expected, sort_keys=True) == json.dumps(published, sort_keys=True),
        "changed timing summary",
    )
    return expected
