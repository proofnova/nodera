"""Deterministically partition a batch of independent NODERA workshops across hosts."""

import argparse
import json
import platform
from time import perf_counter_ns, time_ns

from . import research, sprint
from .academy import require

PLAN = "4a5d8cc7718abf908cc4bd7cf80a052ae8c8077f"
SUSTAINED_PLAN = "b326b0ec034f3d92094cb752eb7a0e6ae7958076"
HOSTS = 8
PASSES = 3
WIDTH = 256
LONG_WIDTH = 3072
FIELDS = ("family", "seed", "attempts", "solved", "cross_society", "catalogue_sha256")
LABEL = "NODERA_RECEIPT "


def schedule(role):
    require(type(role) is int and -1 <= role < HOSTS, "expected -1 (serial) or a worker from 0 to 7")
    for repeat in range(PASSES):
        shards = range(HOSTS) if role == -1 else [(role + repeat) % HOSTS]
        for shard in shards:
            yield repeat, shard


def task(i, sustained=False):
    width = LONG_WIDTH if sustained else WIDTH
    require(type(i) is int and 0 <= i < width * HOSTS)
    layered, mixed = (610001, 630001) if sustained else (510001, 520001)
    return ("mixed", mixed + i // 2) if i % 2 else ("layered", layered + i // 2)


def solve(shard, *, reference=False, sustained=False):
    require(type(shard) is int and 0 <= shard < HOSTS)
    rows = []
    width = LONG_WIDTH if sustained else WIDTH
    for i in range(shard * width, (shard + 1) * width):
        record = sprint.build(*task(i, sustained), reference=reference)
        rows.append({key: record[key] for key in FIELDS})
    return dict(
        shard=shard,
        worlds=len(rows),
        attempts=sum(r["attempts"] for r in rows),
        solved=sum(r["solved"] for r in rows),
        cross_society=sum(r["cross_society"] for r in rows),
        reached=sum(r["solved"] >= 32 for r in rows),
        digest=research.digest(rows),
    )


def run(role, sustained=False):
    assignments = list(schedule(role))
    for family, seed in (("layered", 110001), ("mixed", 130001)):
        sprint.build(family, seed)
    for repeat, shard in assignments:
        start = time_ns()
        before = perf_counter_ns()
        result = solve(shard, sustained=sustained)
        elapsed = perf_counter_ns() - before
        finish = time_ns()
        receipt = dict(
            role=role,
            repeat=repeat,
            python=platform.python_version(),
            start_ns=start,
            finish_ns=finish,
            elapsed_ns=elapsed,
            **result,
        )
        print(LABEL + json.dumps(receipt, sort_keys=True, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", type=int, choices=range(-1, HOSTS), required=True)
    parser.add_argument("--sustained", action="store_true")
    args = parser.parse_args()
    run(args.role, args.sustained)
