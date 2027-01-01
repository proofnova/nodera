"""Compare assigned programs with upper bounds on the very same task inputs."""

import hashlib
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb
from pathlib import Path

from .academy import require
from .attempt_bounds import _rows, compare
from .comparison import _published

PLAN = "686270030858be227465cbb8041e14318464a8ee"


def floor_count(wins, population=74, sample=24):
    """Invert the exact hypergeometric tail at 0.05 with no floating-point decisions."""
    require(0 <= wins <= sample <= population)
    denominator = comb(population, sample)
    for k in range(wins, population + 1):
        tail = sum(comb(k, i) * comb(population - k, sample - i) for i in range(wins, sample + 1))
        if tail * 20 >= denominator:
            return k
    raise ValueError("invalid population")


def _condition(rows, submitted):
    block = compare(rows, "program", submitted)
    groups = defaultdict(list)
    for r in rows:
        groups[r["task"]].append(r)
    counts = Counter()
    for group in groups.values():
        item = compare(group, "program", submitted)
        if item["matched"]:
            gap = Fraction(item["first"]) - Fraction(item["upper"])
            counts["above" if gap > 0 else "below" if gap < 0 else "tied"] += 1
    block["gap"] = None
    if block["matched"]:
        block["gap"] = str(Fraction(block["first"]) - Fraction(block["upper"]))
    block.update(above=counts["above"], tied=counts["tied"], below=counts["below"])
    return block


def _sample(bounds):
    tasks = defaultdict(list)
    for r in bounds:
        if r["split"] == "evaluation" and not r["adaptive"]:
            tasks[r["task"]].append(r)
    eligible = [n for n, g in tasks.items() if min(int(r["visits"]) for r in g) > 0]
    require(len(eligible) == 74)

    def priority(n):
        return hashlib.sha256(f"{PLAN}/{n}".encode("ascii")).digest(), n

    return sorted(eligible, key=priority)[:24]


def summarize(rows, bounds):
    tasks = defaultdict(list)
    for r in bounds:
        if r["split"] == "evaluation":
            tasks[r["task"]].append(r)
    expanded = []
    require(len(rows) == 24)
    for i, (row, name) in enumerate(zip(rows, _sample(bounds), strict=True)):
        require(row["task"] == name and row["label"] == f"{i + 1:02}" and row["author"] == "abc"[i % 3])
        ordered = sorted(tasks[name], key=lambda r: int(r["index"]))
        hits = row["hits"].split("|")
        require(len(hits) == len(ordered) == int(row["inputs"]) and set(hits) <= {"0", "1"})
        require(int(row["first"]) == int(all(x == "1" for x in hits)))
        require(int(row["fit"]) == 1 or "1" not in hits)
        for j, (entry, hit) in enumerate(zip(ordered, hits, strict=True)):
            require(int(entry["index"]) == j)
            expanded.append(
                dict(
                    task=name,
                    program=hit,
                    **{k: int(entry[k]) for k in ("visits", "empty", "lower", "upper")},
                )
            )
    primary = _condition(expanded, False)
    sensitivity = _condition(expanded, True)
    require(primary["matched"] == 24)
    solved = sum(int(r["first"]) for r in rows)
    passed = (
        solved >= 12
        and primary["comparison"] == "above"
        and sensitivity["matched"] >= 20
        and sensitivity["comparison"] == "above"
    )
    return dict(
        criterion_met=passed,
        tasks=24,
        inputs=len(expanded),
        solved=solved,
        demo_fit=sum(int(r["fit"]) for r in rows),
        covered=sum(int(r["covered"]) for r in rows),
        all_visits=primary,
        submitted=sensitivity,
        above_floor_95_of_74=floor_count(primary["above"]),
    )


def verify(root):
    root = Path(root)
    published = _published(root, "blindfold")
    counts = _published(root, "bounds")
    require(published["protocol_commit"] == PLAN and published["bounds_sha256"] == counts["trials_sha256"])
    rows = _rows(root, "blindfold", published)
    for r in rows:
        responses = r["responses"].split("|")
        require(int(r["fit"]) == int(responses != ["-"]))
        require(int(r["covered"]) == int(all(s == "grid" for s in responses)))
        if r["fit"] == "1":
            require(
                all(h == "0" or s == "grid" for h, s in zip(r["hits"].split("|"), responses, strict=True))
            )
    result = summarize(rows, _rows(root, "bounds", counts))
    require(all(published[k] == value for k, value in result.items()), "changed comparison")
    return result
