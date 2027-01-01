"""Post-hoc feasible weights, separate from the registered real-time forecast decision."""

import csv
import io
from fractions import Fraction
from pathlib import Path

from . import vintages
from .academy import require
from .comparison import _published, _read


def period(triples):
    """Return all strict improvements, using exact knots of mean absolute error."""
    terms = [(Fraction(last) - truth, Fraction(mean) - last) for last, mean, truth in triples]
    require(terms, "expected at least one forecast")
    knots = {Fraction(0), Fraction(1)}
    for intercept, slope in terms:
        if slope and 0 < -intercept / slope < 1:
            knots.add(-intercept / slope)
    points = sorted(knots)
    errors = [sum(abs(a + b * w) for a, b in terms) / len(terms) for w in points]
    best = min(errors)
    target = min(errors[0], errors[-1])
    minimizers = [w for w, value in zip(points, errors, strict=True) if value == best]
    # Convexity makes the strict sublevel set a single open interval or empty.
    # Neither endpoint can qualify since both belong to the comparator set.
    boundaries = []
    for i in range(len(points) - 1):
        a, b = errors[i : i + 2]
        if (a < target) != (b < target):
            left, right = points[i : i + 2]
            boundaries.append(left + (right - left) * (target - a) / (b - a))
    require(len(boundaries) == (2 if best < target else 0))
    return dict(
        targets=len(terms),
        interior_breakpoints=len(points) - 2,
        best_reference_mae_exact=str(target),
        minimum_mae_exact=str(best),
        minimizing_weights_closed=[str(minimizers[0]), str(minimizers[-1])],
        feasible=best < target,
        weight_interval_open=list(map(str, boundaries)) or None,
    )


def intersection(periods):
    intervals = [stats["weight_interval_open"] for stats in periods.values()]
    if not intervals or not all(intervals):
        return None
    low = max(Fraction(bounds[0]) for bounds in intervals)
    high = min(Fraction(bounds[1]) for bounds in intervals)
    return [str(low), str(high)] if low < high else None


def verify(root):
    root = Path(root)
    vintages.verify(root)
    report = _published(root, "vintages")
    text = _read(root / "vintages" / "trials.csv", report["trials_sha256"])
    rows = [
        tuple(Fraction(row[k]) for k in ("prior", "mean30", "first_release"))
        for row in csv.DictReader(io.StringIO(text), strict=True)
    ]
    periods = {"1986-2005": period(rows[:20]), "2006-2025": period(rows[20:])}
    common = intersection(periods)
    return dict(
        post_hoc=True,
        changes_registered_decision=False,
        periods=periods,
        common_weight_exists=common is not None,
        common_weight_interval_open=common,
    )
