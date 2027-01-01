"""Verify paired decision changes from aggregate cells and per-condition histograms."""

import csv
import io
from fractions import Fraction
from itertools import product
from math import comb
from pathlib import Path

from .academy import require
from .comparison import _published, _read

SOURCE = "c8bd988705389ca4c469d2ddaed101ce9316ec36f479a6202749b87802dcc305"
CONDITIONS = ("unlimited", "seven_seconds")
COLUMNS = ("condition", "initial", "advice", "final", "same", "different")
COMBINATIONS = tuple(product(range(2), repeat=3))


def sign_test(positive, negative):
    """One-sided exact binomial tail conditional on a nonzero change."""
    size = positive + negative
    return Fraction(sum(comb(size, k) for k in range(positive, size + 1)), 2**size)


def _condition(cells, changes):
    require(set(cells) == set(COMBINATIONS))
    initial = advice = final = 0
    groups = {k: dict(rows=0, recoveries=0, losses=0) for k in ("same", "different")}
    for (a, b, c), counts in cells.items():
        require(len(counts) == 2 and all(type(n) is int and 0 <= n <= 2400 for n in counts))
        require(a == b or not counts[0], "matching initial moves must have identical correctness")
        initial += a * sum(counts)
        advice += b * sum(counts)
        final += c * sum(counts)
        for g, count in zip(groups.values(), counts, strict=True):
            g["rows"] += count
            if a < c:
                g["recoveries"] += count
            elif a > c:
                g["losses"] += count
    require(sum(g["rows"] for g in groups.values()) == 2400)
    recoveries = sum(g["recoveries"] for g in groups.values())
    losses = sum(g["losses"] for g in groups.values())
    require(type(changes) is dict and changes.keys() <= {str(n) for n in range(-60, 61)})
    require(all(type(n) is int and n > 0 for n in changes.values()) and sum(changes.values()) == 40)
    require(sum(int(d) * n for d, n in changes.items()) == final - initial)
    require(sum(max(0, int(d)) * n for d, n in changes.items()) <= recoveries)
    positive = sum(n for d, n in changes.items() if int(d) > 0)
    tied = changes.get("0", 0)
    negative = 40 - positive - tied
    p = sign_test(positive, negative)
    gain = Fraction(final - initial, 2400)
    return dict(
        rows=2400,
        initial=initial,
        advice=advice,
        final=final,
        recoveries=recoveries,
        losses=losses,
        gain_exact=str(gain),
        gain=float(gain),
        positive=positive,
        tied=tied,
        negative=negative,
        p_exact=str(p),
        p=float(p),
        beat_advice=final > advice,
        criterion_met=gain >= Fraction(1, 20) and p <= Fraction(1, 40),
        by_initial_match=groups,
        changes=changes,
    )


def recount(raw, histograms):
    """Each time condition has eight correctness cells and 40 paired changes."""
    reader = csv.reader(io.StringIO(raw), strict=True)
    require(next(reader, None) == list(COLUMNS))
    require(set(histograms) == set(CONDITIONS))
    results = {}
    for name in CONDITIONS:
        cells = {}
        for key in COMBINATIONS:
            row = next(reader, [])
            require(len(row) == 6 and row[:4] == [name, *map(str, key)])
            require(all(s.isascii() and s.isdecimal() for s in row[4:]))
            cells[key] = tuple(map(int, row[4:]))
        results[name] = _condition(cells, histograms[name])
    require(next(reader, None) is None)
    return dict(
        criterion_met=all(v["criterion_met"] for v in results.values()),
        rows=4800,
        participants=40,
        conditions=results,
    )


def verify(root):
    root = Path(root)
    report = _published(root, "advice")
    require(report["source_sha256"] == SOURCE)
    trials = _read(root / "advice" / "trials.csv", report["trials_sha256"])
    result = recount(trials, {k: v["changes"] for k, v in report["conditions"].items()})
    require(all(report[k] == v for k, v in result.items()), "inconsistent advice report")
    return result
