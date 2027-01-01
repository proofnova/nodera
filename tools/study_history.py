"""Replay the preregistered GISTEMP annual forecasts, offline, in chronological order."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import deque
from fractions import Fraction
from pathlib import Path

PROTOCOL = "8413123f822b1e104c82d8d4abd8e19c3b1493d5"
NASA_SHA = "ce80db83cf8cb6ecd1c4eb64bade7d5c50f0e27436cba01f3c8cbce64fbbb342"
ANNUAL_SHA = "967742515b257dd96c22c94dc9ae59348347154c9d77884f611c208daec7b261"
ANNUAL = Path(__file__).resolve().parents[1] / "reports" / "history" / "annual.csv"
YEARS = range(1880, 2021)
BLOCKS = ((1921, 1970), (1971, 2020))
WINDOWS = (1, 5, 10, 30)
LOOKBACK = 10


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _parse(raw, original):
    """Extract the annual column, refusing missing, duplicated or out-of-order input years."""
    rows = csv.reader(io.StringIO(raw.decode("ascii"), newline=""), strict=True)
    if original:
        _require(next(rows, None) == ["Land-Ocean: Global Means"], "unexpected GISTEMP series")
        header = next(rows, [])
        _require(header[:1] == ["Year"] and header.count("J-D") == 1, "expected one J-D column")
        column = header.index("J-D")
    else:
        header = next(rows, [])
        _require(header == ["year", "anomaly_c"], "unexpected annual column")
        column = 1
    series = {}
    for row in rows:
        _require(len(row) == len(header) and re.fullmatch(r"[0-9]{4}", row[0]), "invalid annual row")
        year = int(row[0])
        if original and year > YEARS[-1]:
            continue
        _require(year in YEARS and year == YEARS.start + len(series), "missing, repeated or unordered year")
        _require(re.fullmatch(r"-?[0-9]*\.[0-9]{2}", row[column]), "invalid annual anomaly")
        series[year] = Fraction(row[column])
    _require(len(series) == len(YEARS), "incomplete annual series")
    return series


def _csv(header, rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return output.getvalue().encode("ascii")


def _annual(series):
    # All inputs are exact hundredths. Formatting is confined to the public files.
    return _csv(("year", "anomaly_c"), ((y, f"{float(x):.2f}") for y, x in series.items()))


def _load(source=None):
    path = ANNUAL if source is None else Path(source)
    with path.open("rb") as handle:
        raw = handle.read(65537)
    _require(len(raw) <= 65536, "unexpected input size")
    if source is None:
        raw = raw.replace(b"\r\n", b"\n")
    fingerprint = NASA_SHA if source is not None else ANNUAL_SHA
    _require(hashlib.sha256(raw).hexdigest() == fingerprint, "input does not match the pinned SHA-256")
    series = _parse(raw, source is not None)
    _require(hashlib.sha256(_annual(series)).hexdigest() == ANNUAL_SHA, "annual extraction changed")
    return series


def replay(series):
    """Forecast before appending the current observation. Never reset at the block boundary."""
    _require(list(series) == list(YEARS), "expected observations in chronological order")
    past = []
    errors = {n: deque(maxlen=LOOKBACK) for n in WINDOWS}
    forecasts = []
    for year in YEARS:
        if len(past) >= max(WINDOWS):
            predictions = {n: sum(past[-n:], Fraction()) / n for n in WINDOWS}
            if year >= BLOCKS[0][0]:
                _require(all(len(values) == LOOKBACK for values in errors.values()), "short scoring history")
                # Equal-length histories have the same denominator. Shorter windows win exact ties.
                choice = min(WINDOWS, key=lambda n: (sum(errors[n]), n))
                forecasts.append((year, predictions, choice, series[year]))
            for n in WINDOWS:
                errors[n].append(abs(predictions[n] - series[year]))
        past.append(series[year])
    return forecasts


def _block(rows, first, last):
    sample = [(pred, choice, value) for year, pred, choice, value in rows if first <= year <= last]
    count = last - first + 1
    _require(len(sample) == count, "incomplete evaluation block")
    chosen = [abs(pred[choice] - value) for pred, choice, value in sample]
    mean = sum(chosen) / count
    fixed = {}
    for n in WINDOWS:
        errors = [abs(pred[n] - value) for pred, _, value in sample]
        differences = [a - b for a, b in zip(chosen, errors, strict=True)]
        baseline = sum(errors) / count
        fixed[str(n)] = dict(
            mae_c=float(baseline),
            mae_c_exact=str(baseline),
            years_selected=sum(choice == n for _, choice, _ in sample),
            coordinator_smaller=sum(d < 0 for d in differences),
            equal=differences.count(0),
            coordinator_larger=sum(d > 0 for d in differences),
            coordinator_lower_mae=mean < baseline,
        )
    return dict(
        first_year=first,
        last_year=last,
        years=count,
        coordinator_mae_c=float(mean),
        coordinator_mae_c_exact=str(mean),
        fixed_windows=fixed,
        criterion_met=all(fixed[n]["coordinator_lower_mae"] for n in ("1", "30")),
    )


def _forecasts(rows):
    def printable(value):
        return f"{float(value):.12f}".rstrip("0").rstrip(".")

    return _csv(
        (
            "year",
            *(f"mean_{n}_c" for n in WINDOWS),
            "choice_years",
            "coordinator_c",
            "observed_c",
            "mean_30_exact",
            "coordinator_exact",
        ),
        (
            (
                year,
                *(printable(pred[n]) for n in WINDOWS),
                choice,
                printable(pred[choice]),
                printable(value),
                str(pred[30]),
                str(pred[choice]),
            )
            for year, pred, choice, value in rows
        ),
    )


def study(out, source=None):
    series = _load(source)
    forecasts = replay(series)
    blocks = [_block(forecasts, first, last) for first, last in BLOCKS]
    csv_data = _forecasts(forecasts)
    result = dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        protocol_url=f"https://github.com/proofnova/nodera/blob/{PROTOCOL}/docs/history-protocol.md",
        source=dict(
            name="NASA GISTEMP v4 global land-ocean temperature anomaly",
            url="https://data.giss.nasa.gov/gistemp/data_v4.html",
            download="https://data.giss.nasa.gov/gistemp/tabledata_v4/GLB.Ts%2BdSST.csv",
            sha256=NASA_SHA,
            column="J-D",
            unit="degrees Celsius",
            reference_period=[1951, 1980],
            first_year=YEARS.start,
            last_year=YEARS[-1],
            observations=len(series),
            annual_sha256=ANNUAL_SHA,
        ),
        forecasts_sha256=hashlib.sha256(csv_data).hexdigest(),
        selection=dict(
            windows_years=list(WINDOWS),
            previous_completed_years=LOOKBACK,
            score="mean absolute error",
            tie_break="shorter window",
            arithmetic="exact fractions; CSV decimal forecasts rounded to 12 places at most",
        ),
        criterion="Coordinator MAE strictly below both 1- and 30-year MAE in each block",
        criterion_met=all(b["criterion_met"] for b in blocks),
        blocks=blocks,
        scope="Retrospective replay of one revised series, not real-time forecast vintages. "
        "The consecutive blocks and annual observations are dependent. "
        "No inference about future forecast reliability or climate mechanisms.",
    )
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out / "annual.csv").write_bytes(_annual(series))
    (out / "forecasts.csv").write_bytes(csv_data)
    (out / "results.json").write_bytes((json.dumps(result, indent=2, allow_nan=False) + "\n").encode())
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, help="optional pinned NASA CSV instead of the bundled annual data"
    )
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    args = parser.parse_args(argv)
    try:
        result = study(args.out, args.source)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(dict(criterion_met=result["criterion_met"], blocks=result["blocks"]), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
