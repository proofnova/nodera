"""Recompute a fixed Euclidean route search and audit the archived study's public arithmetic."""

import json
import math
import re
from collections import Counter
from itertools import pairwise
from pathlib import Path

from . import refinement
from .academy import require
from .comparison import _published

SOURCE = "9b4596c172ffb2c5646fd84e2e64e8cfb33241d8"
PLAN = "1aa06c35f14010fea5327898a206e7c4869e733d"
CSV = "90a19c6b7f25583c0c2f1f12da8bfe1d1d316de9de46e3ee5181d4d142079c25"
SIZES = (10, 10, 10, 20, 20, 20, 31, 31, 30, 40, 40, 40, 50, 50, 51)
PEOPLE = 188
TOLERANCE = 1e-8
SCALE = 10**9


def distance(route, points):
    """Close the cycle after matching all city occurrences, including co-located ones."""
    if len(route) == len(points) + 1 and route[0] == route[-1]:
        route = route[:-1]
    require(len(points) >= 3 and Counter(route) == Counter(points), "wrong city multiplicities")
    return math.fsum(math.dist(a, b) for a, b in pairwise([*route, route[0]]))


def search(points):
    """Only the layout enters this function. The prior six-wave solver uses integer edge costs."""
    points = sorted(points)
    n = len(points)
    require(3 <= n <= 51 and len(set(points)) >= 3, "invalid layout size")
    weights = [[math.isqrt(((x - u) ** 2 + (y - v) ** 2) * SCALE**2) for u, v in points] for x, y in points]
    initial = [0]
    remaining = list(range(1, n))
    while remaining:
        nxt = min(remaining, key=weights[initial[-1]].__getitem__)
        remaining.remove(nxt)
        initial.append(nxt)
    initial.append(0)
    best_cost, winner = math.inf, initial
    for wave in range(6):
        shared = winner
        for worker in range(4):
            slot = 4 * wave + worker + 1
            order = refinement._start(slot, points, weights, initial, shared)
            if slot > 1:
                refinement._improve(order, weights)
            require(order[-1] == order[0] == 0 and sorted(order[:-1]) == list(range(n)), "bad program route")
            cost = sum(weights[i][j] for i, j in pairwise(order))
            if cost < best_cost:
                best_cost, winner = cost, order
    length = distance([points[i] for i in winner], points)
    require(abs(length - best_cost / SCALE) < (n + 1) / SCALE, "inconsistent route distance")
    return winner, length


def aggregate(rows):
    changes = []
    for row in rows:
        h, d = row["human_best"], row["program"]
        require(all(type(v) is float and math.isfinite(v) and v > 0 for v in (h, d)), "invalid distance")
        changes.append(0.0 if abs(h - d) <= TOLERANCE else 100 * (h - d) / h)
    wins = sum(c > 0 for c in changes)
    mean = math.fsum(changes) / len(rows)
    return dict(
        layouts=len(rows),
        observations=PEOPLE * len(rows),
        wins=wins,
        ties=changes.count(0.0),
        losses=sum(c < 0 for c in changes),
        human_best_sum=math.fsum(r["human_best"] for r in rows),
        program_sum=math.fsum(r["program"] for r in rows),
        mean_saving_pct=mean,
        passed=2 * wins > len(rows) and mean > 0,
    )


def summarize(rows, commit):
    require(re.fullmatch("[0-9a-f]{40}", commit), "invalid frozen program commit")
    require(len(rows) == len(SIZES), "incomplete comparison")
    for i, (row, n) in enumerate(zip(rows, SIZES, strict=True)):
        require(set(row) == {"id", "cities", "order", "human_best", "program"})
        require(
            type(row["id"]) is int and row["id"] == i and type(row["cities"]) is int and row["cities"] == n
        )
        order = row["order"]
        require(
            len(order) == n + 1
            and all(type(j) is int for j in order)
            and order[0] == order[-1] == 0
            and sorted(order[:-1]) == list(range(n)),
            "invalid program order",
        )
    groups = {"all": aggregate(rows), "A": aggregate(rows[:9]), "B": aggregate(rows[9:])}
    return dict(
        source_commit=SOURCE,
        source_csv_sha256=CSV,
        original_protocol_commit=PLAN,
        protocol_commit=commit,
        programs_commit=commit,
        participants=PEOPLE,
        time_matched=False,
        groups=groups,
        criterion_met=all(group["passed"] for group in groups.values()),
        layouts=rows,
    )


def check_summary(report):
    expected = summarize(report["layouts"], report["protocol_commit"])
    require(json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True), "inconsistent report")
    return dict(criterion_met=report["criterion_met"], groups=report["groups"])


def verify(root):
    """Check registered evidence, permutations and decisions. Rebuilding lengths needs source data."""
    return check_summary(_published(Path(root), "circuits"))
