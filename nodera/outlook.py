"""Audit a fixed blend and a separately evaluated, delayed feedback rule."""

import csv
import hashlib
import io
import json
import math
import re
from fractions import Fraction
from pathlib import Path

from .academy import require
from .comparison import _published, _read

PROTOCOL = "77ff3a67efc3b0e18cd1aa0ca56e07f3c2b533f7"
SOURCES = {
    "outlook.xls": "0e16e4d691daf62c1c3c3b64e3d23a957be7f5c5bbf60874dd64efb5961c822b",
    "median.xlsx": "4fa6ba3189d87015e16c7062b36d9a846881515c16d608a0877385adecbbc5e3",
}
N = 226
SCALE = 10**9
RULES = ("median", "half", "hold")
METHODS = (*RULES, "feedback")
COLUMNS = (
    "target",
    "survey",
    "window_first",
    "window_last",
    "window_n",
    "choice",
    *(f"past_{k}" for k in RULES),
    *(f"error_{k}" for k in METHODS),
    *(f"cumulative_{k}" for k in METHODS),
)


def quarter(i):
    """Index zero is the first eligible target. The survey precedes it by one quarter."""
    return f"{1969 + i // 4}Q{i % 4 + 1}"


def _decimal(n):
    return f"{n // SCALE}.{n % SCALE:09d}"


def select(history):
    """Only previously observed errors through target t-3 may influence the choice."""
    end = max(0, len(history) - 2)
    start = max(0, end - 20)
    past = history[start:end]
    sums = tuple(sum(row[j] for row in past) for j in range(3))
    return start, end, sums, sums.index(min(sums))


def _period(rows, start, end):
    sample = rows[start:end]
    n = len(sample)
    by_method = {}
    for i, name in enumerate(METHODS):
        errors = [row[i] for row in sample]
        wins = sum(row[i] < row[0] for row in sample)
        ties = sum(row[i] == row[0] for row in sample)
        by_method[name] = dict(
            sum_absolute_pp=_decimal(sum(errors)),
            mae_pp=sum(errors) / (SCALE * n),
            rmse_pp=round(math.sqrt(sum(e * e for e in errors) / n) / SCALE, 12),
            wins=wins,
            ties=ties,
            losses=n - wins - ties,
        )
    return dict(
        first=quarter(start),
        last=quarter(end - 1),
        quarters=n,
        methods=by_method,
        primary_better=sum(r[1] for r in sample) < sum(r[0] for r in sample),
        feedback_better=sum(r[3] for r in sample) < sum(r[0] for r in sample),
    )


def evaluate(errors):
    """Each input triple is in billionths of a percentage point, preserving exact ties."""
    require(len(errors) == N, "incomplete outlook coverage")
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(COLUMNS)
    rows, cumulative = [], [0] * 4
    choices = dict.fromkeys(RULES, 0)
    for i, triple in enumerate(errors):
        start, end, prior, chosen = select(rows)
        require(len(triple) == 3 and all(type(x) is int and 0 <= x <= 100 * SCALE for x in triple))
        median, half, hold = triple
        require(
            not (median % 10 or hold % 10) and 2 * half in (median + hold, abs(median - hold)),
            "impossible absolute error for a half blend",
        )
        current = (*triple, triple[chosen])
        choices[RULES[chosen]] += 1
        cumulative = [old + x for old, x in zip(cumulative, current, strict=True)]
        writer.writerow(
            [
                quarter(i),
                quarter(i - 1),
                quarter(start) if end else "",
                quarter(end - 1) if end else "",
                end - start,
                RULES[chosen],
                *map(_decimal, (*prior, *current, *cumulative)),
            ]
        )
        rows.append(current)
    text = stream.getvalue()
    periods = {
        "full": _period(rows, 0, N),
        "early": _period(rows, 0, N // 2),
        "late": _period(rows, N // 2, N),
    }
    return text, dict(
        protocol_commit=PROTOCOL,
        sources_sha256=SOURCES,
        trials_sha256=hashlib.sha256(text.encode()).hexdigest(),
        periods=periods,
        choices=choices,
        criterion_met=all(p["primary_better"] for p in periods.values()),
        feedback_met=all(p["feedback_better"] for p in periods.values()),
    )


def _errors(text):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS, "unexpected outlook columns")
    errors = []
    for row in reader:
        require(len(errors) < N and None not in row and None not in row.values())
        cells = [row["error_" + key] for key in RULES]
        require(all(re.fullmatch(r"[0-9]{1,3}\.[0-9]{9}", x) for x in cells))
        errors.append(tuple(int(x.replace(".", "")) for x in cells))
    return errors


def recount(text):
    rebuilt, result = evaluate(_errors(text))
    require(rebuilt == text, "inconsistent dates, prior window, decision or cumulative error")
    return result


def right_slope(errors):
    """Exact derivative in percentage points at zero weight on the hold forecast."""
    require(errors, "expected nonempty error triples")
    total = 0
    for median, half, hold in errors:
        require(min(median, half, hold) >= 0)
        # Equality in the triangle inequality includes either endpoint being zero.
        if 2 * half == median + hold:
            total += hold - median
        else:
            require(2 * half == abs(median - hold), "inconsistent half blend")
            total -= median + hold
    return Fraction(total, SCALE * len(errors))


def diagnostic(errors):
    """Post-hoc convexity check, outside the registered comparison."""
    require(len(errors) == N)
    slopes = {
        "full": right_slope(errors),
        "early": right_slope(errors[: N // 2]),
        "late": right_slope(errors[N // 2 :]),
    }
    # Each strict reduction, if possible at all, holds in a neighborhood to the right of zero.
    return dict(
        post_hoc=True,
        changes_registered_decision=False,
        scope="Fixed convex weights on these historical median and no-change forecasts only.",
        periods={
            key: dict(
                right_derivative_pp_exact=str(slope), can_improve=slope < 0, unique_median_minimum=slope > 0
            )
            for key, slope in slopes.items()
        },
        common_weight_exists=all(slope < 0 for slope in slopes.values()),
    )


def verify(root):
    root = Path(root)
    published = _published(root, "outlook")
    text = _read(root / "outlook/trials.csv", published["trials_sha256"])
    expected = recount(text)
    require(
        json.dumps(expected, sort_keys=True) == json.dumps(published, sort_keys=True),
        "changed outlook report",
    )
    return dict(expected, fixed_weight_diagnostic=diagnostic(_errors(text)))
