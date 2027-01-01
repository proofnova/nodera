"""Verify the six closed tours and global length bounds with Python integers only."""

import hashlib
import json
import math
from fractions import Fraction
from itertools import combinations, pairwise
from pathlib import Path

from .academy import loads, require
from .comparison import _published, _read

DEPOT = (300, 260)
SCALE = 1_000_000
ARCHIVE = "90157e563115965647c0c2a83ef781c06c8ad17b635eae88eab34fdcc196e1e5"
PANEL = "f4155220ce0c0d8f54a282c510d7f1d091e6375999752a5ed3ba32288247a698"
REFINEMENT = "b74255e390721f3f23f37a0dd96063b917766072074b874e08922e3965287ee3"


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def cost(points, order):
    require(
        len(order) == len(points) + 1
        and all(type(i) is int for i in order)
        and order[0] == order[-1] == 0
        and sorted(order[1:-1]) == list(range(1, len(points))),
        "invalid closed tour",
    )
    return sum(distance(points[i], points[j]) for i, j in pairwise(order))


def lower_bound(points, certificate):
    """Dual of the complete undirected LP, including exact upper-bound corrections."""
    n = len(points)
    y, penalties = certificate["degrees"], certificate["subtours"]
    require(n >= 3 and len(set(points)) == n and len(y) == n and all(type(a) is int for a in y))
    dual = 2 * sum(y)
    correction = {}
    for side, z in penalties:
        require(type(z) is int and z > 0, "invalid subtour penalty")
        require(
            2 <= len(side) < n
            and all(type(i) is int and 0 <= i < n for i in side)
            and side == sorted(set(side)),
            "invalid subtour set",
        )
        dual -= (len(side) - 1) * z
        for edge in combinations(side, 2):
            correction[edge] = correction.get(edge, 0) + z
    incident = [[] for _ in points]
    for i, j in combinations(range(n), 2):
        d = distance(points[i], points[j])
        incident[i].append(d)
        incident[j].append(d)
        # For 0 <= x <= 1, a*x >= min(0, a), even with imprecise solver multipliers.
        dual += min(0, SCALE * d - y[i] - y[j] + correction.get((i, j), 0))
    base = (sum(sum(sorted(row)[:2]) for row in incident) + 1) // 2
    # Positive and negative travel cancel separately on both axes.
    step = 2 * math.gcd(*(p[k] - points[0][k] for p in points for k in (0, 1)))
    return max(base, -(-dual // (step * SCALE)) * step)


def fingerprint(sites):
    return hashlib.sha256(json.dumps(sites, separators=(",", ":")).encode("ascii")).hexdigest()


def check_route(row):
    sites = tuple(tuple(p) for p in row["sites"])
    require(
        150 <= len(sites) <= 256
        and all(len(p) == 2 and all(type(c) is int for c in p) for p in sites)
        and sites == tuple(sorted(set(sites)))
        and DEPOT not in sites
        and fingerprint(sites) == row["layout_sha256"],
        "invalid layout",
    )
    points = (DEPOT, *sites)
    length = cost(points, row["order"])
    bound = lower_bound(points, row["certificate"])
    require(length == row["length"] and bound == row["lower_bound"], "incorrect length or bound")
    require(0 <= length - bound == row["gap"] and length <= row["refined"], "wrong gap or regression")
    return row["layout_sha256"]


def counts(rows):
    return dict(
        layouts=len(rows),
        attempts=sum(r["attempts"] for r in rows),
        shorter=sum(r["length"] < r["best_recorded"] for r in rows),
        tied=sum(r["length"] == r["best_recorded"] for r in rows),
        longer=sum(r["length"] > r["best_recorded"] for r in rows),
    )


def group(rows):
    stats = counts(rows)
    mean = sum(Fraction(r["best_recorded"] - r["length"], r["best_recorded"]) for r in rows) / len(rows)
    return dict(
        **stats,
        human_distance=sum(r["best_recorded"] for r in rows),
        refined_distance=sum(r["refined"] for r in rows),
        tour_distance=sum(r["length"] for r in rows),
        lower_bound=sum(r["lower_bound"] for r in rows),
        certified_optimal=sum(r["gap"] == 0 for r in rows),
        mean_reduction_exact=str(mean),
        mean_reduction_pct=float(round(100 * mean, 6)),
        criterion_met=stats["shorter"] * 2 > len(rows) and mean > 0,
    )


def summarize(rows):
    require(len(rows) == 6, "expected the full panel")
    overall = group(rows)
    halves = {"A": group(rows[:3]), "B": group(rows[3:])}
    return dict(
        overall=overall,
        halves=halves,
        criterion_met=overall["criterion_met"] and all(part["criterion_met"] for part in halves.values()),
        by_size={
            band: counts([r for r in rows if min(3, len(r["sites"]) // 50) == i])
            for i, band in enumerate(("1-49", "50-99", "100-149", "150+"))
        },
        by_identifiers={
            "2": counts([r for r in rows if r["identifiers"] == 2]),
            "3-4": counts([r for r in rows if 3 <= r["identifiers"] <= 4]),
            "5+": counts([r for r in rows if r["identifiers"] >= 5]),
        },
    )


def check_summary(rows, report, panel, prior):
    """Check aggregate arithmetic without disclosing any recorded order or individual distance."""
    require(len(rows) == 6 and set(report["halves"]) == {"A", "B"})
    keys = [check_route(row) for row in rows]
    require(keys == sorted(set(keys)), "panel order changed")
    overall, halves = report["overall"], report["halves"]
    totals = ("layouts", "attempts", "shorter", "tied", "longer")
    for name, part in (("overall", rows), ("A", rows[:3]), ("B", rows[3:])):
        stats = overall if name == "overall" else halves[name]
        old = panel["overall"] if name == "overall" else panel["halves"][name]
        refined = prior["overall"] if name == "overall" else prior["halves"][name]
        require(all(type(stats[k]) is int and stats[k] >= 0 for k in totals))
        require(all(stats[k] == old[k] for k in ("human_distance", "attempts", "layouts")))
        require(stats["layouts"] == len(part) == sum(stats[k] for k in totals[2:]))
        require(stats["tour_distance"] == sum(r["length"] for r in part))
        require(stats["lower_bound"] == sum(r["lower_bound"] for r in part) <= stats["human_distance"])
        require(stats["refined_distance"] == sum(r["refined"] for r in part) == refined["refined_distance"])
        require(stats["certified_optimal"] == sum(r["gap"] == 0 for r in part))
        require(stats["longer"] <= len(part) - stats["certified_optimal"])
        mean = Fraction(stats["mean_reduction_exact"])
        require(stats["mean_reduction_pct"] == float(round(100 * mean, 6)))
        require(stats["criterion_met"] is (stats["shorter"] * 2 > len(part) and mean > 0))
    require(
        Fraction(overall["mean_reduction_exact"]) * 2
        == sum(Fraction(h["mean_reduction_exact"]) for h in halves.values())
    )
    for groups in ("halves", "by_size", "by_identifiers"):
        require(set(report[groups]) == set(panel[groups]))
        for label, stats in report[groups].items():
            require(all(type(stats[k]) is int and stats[k] >= 0 for k in totals))
            require(all(stats[k] == panel[groups][label][k] for k in ("layouts", "attempts")))
            require(stats["layouts"] == sum(stats[k] for k in totals[2:]))
        require(all(overall[k] == sum(x[k] for x in report[groups].values()) for k in totals))
    decision = overall["criterion_met"] and all(h["criterion_met"] for h in halves.values())
    require(report["criterion_met"] is decision, "incorrect decision")
    return {k: report[k] for k in ("overall", "halves", "criterion_met")}


def verify(root):
    """Verify public machine proofs and aggregates. Re-extraction requires the original archive."""
    root = Path(root)
    report = _published(root, "tours")
    require(report["archive_sha256"] == ARCHIVE and report["panel_sha256"] == PANEL)
    require(report["refinement_sha256"] == REFINEMENT and report["retrospective"] is True)
    panel = loads(_read(root / "panel" / "summary.json", PANEL))
    prior = loads(_read(root / "refinement" / "summary.json", REFINEMENT))["vs_human"]
    rows = loads(_read(root / "tours" / "routes.json", report["routes_sha256"]))
    return check_summary(rows, report, panel, prior)
