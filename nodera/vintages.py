"""Replay frozen first-vintage forecasts from public January window totals."""

import csv
import io
from fractions import Fraction
from pathlib import Path

from .academy import require
from .comparison import _published, _read

SOURCE = "6d71ed02af7c0615104702115554c99f52e470a022c461b6acb56d5c8c5c4072"
PANEL = "bc66dd6a802199ee1b80b9c585486bafa59f5de1d4806f3631af49443c6d625f"
VINTAGES = range(1985, 2026)
TARGETS = range(1986, 2026)
METHODS = ("blend", "prior", "mean30", "ensemble")
COLUMNS = (
    "target_january",
    "forecast_vintage",
    "verification_vintage",
    "latest_tenths",
    "recent5_sum_tenths",
    "previous5_sum_tenths",
    "total30_sum_tenths",
    *METHODS,
    "first_release",
)


def forecast(latest, recent, previous, total):
    """Inputs are integer tenths of a percentage point from a single forecast vintage."""
    require(0 <= latest <= 1000 and 0 <= recent - latest <= 4000 and 0 <= previous <= 5000)
    require(0 <= total - recent - previous <= 20000)
    last = Fraction(latest, 10)
    mean = Fraction(total, 300)
    a, b = Fraction(recent, 50), Fraction(previous, 50)
    return (3 * last + mean) / 4, last, mean, (last + a + 3 * (a - b) / 10) / 2


def trials(panel):
    """Compute the predictions from the origin column before consulting the release column."""
    require(set(panel) == set(VINTAGES))
    for values in panel.values():
        require(len(values) == 30 and all(type(x) is int and 0 <= x <= 1000 for x in values))
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(COLUMNS)
    for t in TARGETS:
        past = panel[t - 1]
        inputs = past[-1], sum(past[-5:]), sum(past[-10:-5]), sum(past)
        predictions = forecast(*inputs)
        released = Fraction(panel[t][-1], 10)
        writer.writerow([t, f"{t - 1}Q1", f"{t}Q1", *inputs, *predictions, released])
    return stream.getvalue()


def _period(rows):
    require(len(rows) == 20)
    mae = {name: sum(row[name] for row in rows) / len(rows) for name in METHODS}
    comparisons = {}
    for name in METHODS[1:]:
        wins = sum(r["blend"] < r[name] for r in rows)
        ties = sum(r["blend"] == r[name] for r in rows)
        comparisons[name] = dict(
            wins=wins,
            ties=ties,
            losses=len(rows) - wins - ties,
            difference_exact=str(mae["blend"] - mae[name]),
            difference=float(mae["blend"] - mae[name]),
        )
    return dict(
        targets=len(rows),
        criterion_met=mae["blend"] < min(mae["prior"], mae["mean30"]),
        mae_exact={name: str(x) for name, x in mae.items()},
        mae={name: float(x) for name, x in mae.items()},
        comparisons=comparisons,
    )


def recount(raw):
    """Check all annual forecasts and cross-vintage continuity, then score both fixed blocks."""
    reader = csv.reader(io.StringIO(raw), strict=True)
    require(next(reader, None) == list(COLUMNS), "unexpected trial columns")
    errors = []
    last_release = None
    for year, row in zip(TARGETS, reader, strict=True):
        require(len(row) == len(COLUMNS) and row[:3] == [str(year), f"{year - 1}Q1", f"{year}Q1"])
        require(all(v.isascii() and v.isdecimal() and len(v) <= 5 and str(int(v)) == v for v in row[3:7]))
        predictions = forecast(*map(int, row[3:7]))
        require(row[7:-1] == list(map(str, predictions)), "prediction does not follow the frozen rule")
        require(last_release is None or last_release == predictions[1], "wrong previous January vintage")
        require(1 <= len(row[-1]) <= 7 and all(c in "0123456789/" for c in row[-1]))
        try:
            actual = Fraction(row[-1])
        except (ValueError, ZeroDivisionError):
            raise ValueError("invalid first release") from None
        require(0 <= actual <= 100 and (10 * actual).denominator == 1 and str(actual) == row[-1])
        errors.append({k: abs(x - actual) for k, x in zip(METHODS, predictions, strict=True)})
        last_release = actual
    periods = {"1986-2005": _period(errors[:20]), "2006-2025": _period(errors[20:])}
    return dict(
        criterion_met=all(p["criterion_met"] for p in periods.values()),
        targets=len(errors),
        periods=periods,
    )


def verify(root):
    root = Path(root)
    report = _published(root, "vintages")
    require(report["source_sha256"] == SOURCE and report["panel_sha256"] == PANEL)
    raw = _read(root / "vintages" / "trials.csv", report["trials_sha256"])
    result = recount(raw)
    require(all(report[k] == v for k, v in result.items()), "inconsistent vintage replay")
    return result
