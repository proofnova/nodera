"""Replay an equal blend of persistence and a damped trend on four pinned annual series."""

import csv
import hashlib
import io
import json
import re
from collections import deque
from fractions import Fraction
from pathlib import Path

from .academy import require
from .comparison import _published, _read

INPUTS = {
    "history": "967742515b257dd96c22c94dc9ae59348347154c9d77884f611c208daec7b261",
    "transfer": "1176cb79de781099c60cae058cd116ff81f9b2fabeafcdf63f38c61e307d6de9",
}
YEARS = range(1880, 2021)
STARTS = (1921, 1946, 1971, 1996)
SERIES = ("global", "north", "south", "atlantic")
WINDOWS = (1, 5, 10, 30)
COMPARATORS = tuple(f"mean_{n}" for n in WINDOWS) + ("coordinator",)
SCOPE = (
    "Retrospective follow-up with earlier results known. Revised observations, related temperature "
    "series and dependent periods. No independent replication or prospective or general superiority claim."
)


def _load(root):
    series = {key: {} for key in SERIES}
    for name, header, keys in (
        ("history", ["year", "anomaly_c"], SERIES[:1]),
        ("transfer", ["year", "north_c", "south_c", "atlantic_hurricanes"], SERIES[1:]),
    ):
        annual = _read(root / name / "annual.csv", INPUTS[name])
        rows = csv.reader(io.StringIO(annual, newline=""), strict=True)
        require(next(rows, None) == header, "unexpected annual columns")
        for year, row in zip(YEARS, rows, strict=True):
            require(len(row) == len(header) and row[0] == str(year), "missing, duplicate or unordered year")
            for key, value in zip(keys, row[1:], strict=True):
                pattern = r"[0-9]+" if key == "atlantic" else r"-?[0-9]+\.[0-9]{2}"
                require(re.fullmatch(pattern, value), "invalid annual observation")
                series[key][year] = Fraction(value)
    return series


def replay(series):
    """Forecast before reading the target. Keep all four rolling error histories across periods."""
    require(list(series) == list(YEARS), "expected all annual observations in order")
    history, rows = [], []
    errors = {n: deque(maxlen=10) for n in WINDOWS}
    for year in YEARS:
        if len(history) >= max(WINDOWS):
            means = {n: sum(history[-n:], Fraction()) / n for n in WINDOWS}
            if year >= STARTS[0]:
                require(all(len(q) == 10 for q in errors.values()), "incomplete error history")
                choice = min(WINDOWS, key=lambda n: (sum(errors[n]), n))
                recent, earlier = means[5], sum(history[-10:-5]) / 5
                damped = recent + 3 * (recent - earlier) / 10
                predictions = {f"mean_{n}": means[n] for n in WINDOWS}
                predictions.update(coordinator=means[choice], damped=damped, ensemble=(means[1] + damped) / 2)
                rows.append((year, predictions, choice, series[year]))
            for n in WINDOWS:
                errors[n].append(abs(means[n] - series[year]))
        history.append(Fraction(series[year]))
    return rows


def _block(rows, first):
    sample = [row for row in rows if first <= row[0] < first + 25]
    require([r[0] for r in sample] == list(range(first, first + 25)), "incomplete 25-year period")

    def errors(method):
        return [abs(pred[method] - value) for _, pred, _, value in sample]

    ensemble = errors("ensemble")
    mae = sum(ensemble, Fraction()) / 25
    comparisons = {}
    for method in COMPARATORS:
        other = errors(method)
        baseline = sum(other, Fraction()) / 25
        gaps = [x - y for x, y in zip(ensemble, other, strict=True)]
        comparisons[method] = dict(
            mae=float(baseline),
            mae_exact=str(baseline),
            difference=float(mae - baseline),
            difference_exact=str(mae - baseline),
            ensemble_smaller=sum(x < 0 for x in gaps),
            equal=gaps.count(0),
            ensemble_larger=sum(x > 0 for x in gaps),
            ensemble_lower_mae=mae < baseline,
        )
    return dict(
        first_year=first,
        last_year=first + 24,
        primary=first >= 1971,
        ensemble_mae=float(mae),
        ensemble_mae_exact=str(mae),
        comparisons=comparisons,
        beats_both=all(comparisons[k]["ensemble_lower_mae"] for k in ("mean_1", "mean_30")),
    )


def _summarize(replays):
    results = {}
    for key in SERIES:
        blocks = [_block(replays[key], first) for first in STARTS]
        results[key] = dict(
            unit="hurricanes per season" if key == "atlantic" else "degrees Celsius relative to 1951-1980",
            blocks=blocks,
            criterion_met=all(b["beats_both"] for b in blocks if b["primary"]),
        )
    primary = [b for s in results.values() for b in s["blocks"] if b["primary"]]
    require(len(primary) == 8, "expected eight primary periods")
    return dict(
        primary_cells=len(primary),
        passed_cells=sum(b["beats_both"] for b in primary),
        criterion_met=all(s["criterion_met"] for s in results.values()),
        series=results,
    )


def _predictions(replays):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    columns = ("observed", *COMPARATORS, "damped", "ensemble")
    writer.writerow(["series", "year", "choice_years", *columns, *(f"{name}_exact" for name in columns)])
    for key in SERIES:
        for year, predictions, choice, observed in replays[key]:
            values = [observed, *(predictions[name] for name in columns[1:])]
            display = [f"{float(v):.12f}".rstrip("0").rstrip(".") for v in values]
            writer.writerow([key, year, choice, *display, *values])
    return output.getvalue().encode("ascii")


def generate(root, protocol_commit, programs_commit):
    """Produce the complete report from the two annual tables under the reports root."""
    for commit in (protocol_commit, programs_commit):
        require(re.fullmatch("[0-9a-f]{40}", commit), "expected frozen protocol and programs commits")
    replays = {key: replay(series) for key, series in _load(Path(root)).items()}
    predictions = _predictions(replays)
    summary = dict(
        schema_version=1,
        protocol_commit=protocol_commit,
        programs_commit=programs_commit,
        annual_sha256=INPUTS,
        predictions_sha256=hashlib.sha256(predictions).hexdigest(),
        input_years=[1880, 2020],
        target_years=[1921, 2020],
        horizon_years=1,
        period_years=25,
        rows=sum(map(len, replays.values())),
        forecast="(L + A + 3*(A-B)/10)/2 with L last year, A last five years' mean, B preceding five years' mean",
        arithmetic="Exact fractions. CSV decimal columns show up to 12 places.",
        criterion="Strictly lower MAE than mean_1 and mean_30 in both periods from 1971 for every series.",
        scope=SCOPE,
        **_summarize(replays),
    )
    return {
        "summary.json": (json.dumps(summary, indent=2, allow_nan=False) + "\n").encode(),
        "predictions.csv": predictions,
    }


def check(directory, files):
    """Compare both complete files including provenance, predictions, comparisons and decisions."""
    for name, raw in files.items():
        _read(Path(directory) / name, hashlib.sha256(raw).hexdigest())
    return json.loads(files["summary.json"])


def verify(root):
    """Recalculate from the pinned observations and require the catalogued report."""
    root = Path(root)
    report = _published(root, "ensemble")
    files = generate(root, report["protocol_commit"], report["programs_commit"])
    return check(root / "ensemble", files)
