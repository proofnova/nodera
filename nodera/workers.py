"""Offline audit for four-process message-passing measurements."""

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from . import elapsed, frontierclock, ledger
from .academy import require
from .comparison import _published, _read

PROTOCOL = "78429184114295f543ed56eece8087f04d058348"
POOL_SHA256 = "19cc692600ae253521ddc491794e521a56595e69bd0e4461f967c300af54a232"
FAMILIES = {"layered": 250001, "mixed": 260001}
ARMS = frontierclock.ARMS
TRAFFIC = ("requests", "request_bytes", "reply_bytes")
COLUMNS = (*frontierclock.COLUMNS, *TRAFFIC)


def schedule(families=FAMILIES, arms=ARMS):
    for offset in range(32):
        for family, start in families.items():
            for pair in range(2):
                order = arms if (offset + pair) % 2 == 0 else arms[::-1]
                for position, arm in enumerate(order, 1):
                    yield family, start + offset, pair + 1, position, arm


def parse(text, *, schedule=schedule, score=frontierclock.score):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS, "wrong worker columns")
    starts, states, rows = {}, {}, []
    for i, item in enumerate(schedule(), 1):
        row = next(reader, None)
        require(row and tuple(row) == COLUMNS and all(row.values()), "missing worker run")
        require(tuple(row[k] for k in COLUMNS[:6]) == tuple(map(str, (i, *item))), "incorrect order")
        family, seed, pair, position, arm = item
        counts = [int(v) for v in row["cumulative"].split("|")]
        sizes = [int(v) for v in row["batch_sizes"].split("|")]
        digest = row["catalogue_sha256"]
        require(re.fullmatch("[0-9a-f]{64}", digest))
        ns = int(row["elapsed_ns"])
        derived = score(arm, ns, counts, sizes)
        require(all(str(v) == row[k] for k, v in derived.items()), "inconsistent score")
        require(starts.setdefault(seed, counts[0]) == counts[0], "different initial results")
        traffic = {k: int(row[k]) for k in TRAFFIC}
        requests = traffic["requests"]
        require(requests == ledger.CITIES * (len(sizes) - 1), "missing worker request")
        for name in ("request_bytes", "reply_bytes"):
            require(traffic[name] >= 2 * requests if requests else traffic[name] == 0, "invalid byte count")
        state = (counts, sizes, digest, traffic)
        require(states.setdefault((seed, arm), state) == state, "non-reproducible path or traffic")
        rows.append(dict(row, seed=seed, pair=pair, position=position, elapsed_ns=ns, **derived, **traffic))
    require(next(reader, None) is None, "extra worker run")
    return rows


def report(text, environment, *, parse=parse, alternative="frontier", protocol=PROTOCOL, sources=None):
    require(environment["workers"] == ledger.CITIES and environment["coordinators"] == 1)
    rows = parse(text)
    groups = {}
    for family in FAMILIES:
        records = [r for r in rows if r["family"] == family]
        # Reuse the same paired endpoint and name the treatment as registered.
        normalized = [dict(r, arm="frontier") if r["arm"] == alternative else r for r in records]
        group = frontierclock.cohort(normalized)
        group["arms"][alternative] = group["arms"].pop("frontier")
        for arm, stats in group["arms"].items():
            for k in TRAFFIC:
                stats["total_" + k] = sum(r[k] for r in records if r["arm"] == arm)
        groups[family] = group
    return dict(
        protocol_commit=protocol,
        sources_sha256={
            **elapsed.SOURCES,
            "quick_relay.py": frontierclock.POLICY,
            "worker_pool.py": POOL_SHA256,
            **(sources or {}),
        },
        deadline_ns=elapsed.LIMIT_NS,
        trials_sha256=hashlib.sha256(text.encode()).hexdigest(),
        environment=environment,
        families=groups,
        runs=len(rows),
        criterion_met=all(g["criterion_met"] for g in groups.values()),
    )


def verify(root, *, study="workers", report=report):
    root = Path(root)
    saved = _published(root, study)
    text = _read(root / study / "trials.csv", saved["trials_sha256"])
    expected = report(text, saved["environment"])
    require(json.dumps(expected, sort_keys=True) == json.dumps(saved, sort_keys=True), "changed summary")
    return expected
