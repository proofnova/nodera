"""Replay a fixed 5% return to the mean on first-release manufacturing capacity data."""

import csv
import io
from fractions import Fraction
from pathlib import Path

from .academy import require
from .comparison import _published, _read

ARCHIVE = "517b5ee9b55f9475ca82a51ad27663d284f2339c48cc5fe423b3cd221e09edc7"
RELEASES = "45c2eaa2a14f5f140da5b5c6010506884314e5845ce1b08a126e328a96c3d20b"
PANEL = "acb9cc923ee38b4e78aff18b097a9dddc3ecdfadc21d1567e5ec382af453649d"
VINTAGES = range(1986, 2027)
TARGETS = tuple(y for y in VINTAGES[1:] if y != 1998)
METHODS = ("blend5", "prior", "mean30", "blend25")
COLUMNS = (
    "target_january",
    "forecast_vintage",
    "verification_vintage",
    "latest_tenths",
    "total30_sum_tenths",
    *METHODS,
    "first_release_tenths",
)


def years(vintage):
    """The February 1997 column starts one January too late for a 1998 prediction."""
    return range(vintage - (28 if vintage == 1997 else 29), vintage + 1)


def forecast(latest, total):
    require(0 <= latest <= 1000 and 0 <= total - latest <= 29000, "invalid window")
    last, mean = Fraction(latest, 10), Fraction(total, 300)
    return (19 * last + mean) / 20, last, mean, (3 * last + mean) / 4


def _dates(t):
    return [str(t), f"{t - 1}M2", f"{t}M2"]


def trials(panel):
    require(set(panel) == set(VINTAGES), "missing vintage")
    for vintage, values in panel.items():
        require(len(values) == len(years(vintage)), "unexpected January coverage")
        require(all(type(v) is int and 0 <= v <= 1000 for v in values))
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(COLUMNS)
    for t in TARGETS:
        past = panel[t - 1]
        latest, total = past[-1], sum(past)
        prediction = forecast(latest, total)
        writer.writerow([*_dates(t), latest, total, *prediction, panel[t][-1]])
    return stream.getvalue()


def _period(rows):
    n = len(rows)
    mae = {key: sum(row[key] for row in rows) / n for key in METHODS}
    comparisons = {}
    for key in METHODS[1:]:
        wins = sum(r["blend5"] < r[key] for r in rows)
        ties = sum(r["blend5"] == r[key] for r in rows)
        delta = mae["blend5"] - mae[key]
        comparisons[key] = dict(
            wins=wins, ties=ties, losses=n - wins - ties, difference_exact=str(delta), difference=float(delta)
        )
    return dict(
        targets=n,
        criterion_met=mae["blend5"] < min(mae["prior"], mae["mean30"]),
        mae_exact={k: str(v) for k, v in mae.items()},
        mae={k: float(v) for k, v in mae.items()},
        comparisons=comparisons,
    )


def _integer(s):
    require(s.isascii() and s.isdecimal() and len(s) <= 5 and str(int(s)) == s, "invalid tenths")
    return int(s)


def recount(raw):
    reader = csv.reader(io.StringIO(raw), strict=True)
    require(next(reader, None) == list(COLUMNS), "unexpected trial header")
    errors, releases = {}, {}
    for t, row in zip(TARGETS, reader, strict=True):
        require(len(row) == len(COLUMNS) and row[:3] == _dates(t), "unexpected target or vintage")
        latest, total, first = map(_integer, (row[3], row[4], row[-1]))
        require(first <= 1000)
        require(t - 1 not in releases or releases[t - 1] == latest, "inconsistent first release")
        predictions = forecast(latest, total)
        require(row[5:-1] == list(map(str, predictions)), "prediction changed")
        releases[t] = first
        errors[t] = {k: abs(x - Fraction(first, 10)) for k, x in zip(METHODS, predictions, strict=True)}
    periods = {
        "1987-2006": _period([row for t, row in errors.items() if t <= 2006]),
        "2007-2026": _period([row for t, row in errors.items() if t >= 2007]),
    }
    return dict(
        criterion_met=all(p["criterion_met"] for p in periods.values()),
        targets=len(errors),
        periods=periods,
    )


def verify(root):
    root = Path(root)
    report = _published(root, "replication")
    require(report["source_sha256"] == ARCHIVE and report["releases_sha256"] == RELEASES)
    require(report["panel_sha256"] == PANEL)
    result = recount(_read(root / "replication" / "trials.csv", report["trials_sha256"]))
    require(all(report[k] == v for k, v in result.items()), "inconsistent replication")
    return result
