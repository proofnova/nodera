"""Replay a preregistered forecasting rule on three historical series, entirely offline."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from datetime import date, time
from fractions import Fraction
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import study_history as history

PROTOCOL = "d3936b71b51efa1a061768ccf8e3f557ee44e49a"
ANNUAL_SHA = "1176cb79de781099c60cae058cd116ff81f9b2fabeafcdf63f38c61e307d6de9"
BUNDLED = Path(__file__).resolve().parents[1] / "reports" / "transfer" / "annual.csv"
SOURCES = {
    "north": dict(
        file="north.csv",
        url="https://data.giss.nasa.gov/gistemp/tabledata_v4/NH.Ts%2BdSST.csv",
        sha256="3a40a7a9b7088d29cb34363984210eb51a1ded8b8e18b34eb9e4c4e6a5a4f6d6",
        unit="degrees Celsius relative to 1951-1980",
        variable="NASA GISTEMP v4 Northern Hemisphere land-ocean J-D",
    ),
    "south": dict(
        file="south.csv",
        url="https://data.giss.nasa.gov/gistemp/tabledata_v4/SH.Ts%2BdSST.csv",
        sha256="3abc5f5f5626f49a83a31ffd24789cc18648e490c4958be6159d85a5d5476e6f",
        unit="degrees Celsius relative to 1951-1980",
        variable="NASA GISTEMP v4 Southern Hemisphere land-ocean J-D",
    ),
    "atlantic": dict(
        file="atlantic.txt",
        url="https://www.nhc.noaa.gov/data/hurdat/hurdat2-1851-2025-092326.txt",
        sha256="75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4",
        unit="hurricanes per season",
        variable="NOAA NHC Atlantic HURDAT2 distinct cyclone IDs with HU status, grouped by header year",
    ),
}
HEADER = ("year", "north_c", "south_c", "atlantic_hurricanes")


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _read(path, expected, *, bundled=False):
    limit = 65536 if bundled else 8 << 20
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    _check(len(data) <= limit, "unexpected input size")
    if bundled:
        data = data.replace(b"\r\n", b"\n")
    _check(_digest(data) == expected, f"{path.name} does not match the pinned SHA-256")
    return data


def _temperature(raw, hemisphere):
    rows = csv.reader(io.StringIO(raw.decode("ascii"), newline=""), strict=True)
    _check(next(rows, None) == [f"Land-Ocean: {hemisphere} Hemispheric Means"], "wrong hemisphere")
    header = next(rows, [])
    _check(header[:1] == ["Year"] and header.count("J-D") == 1, "missing or duplicate J-D column")
    column = header.index("J-D")
    series = {}
    for row in rows:
        _check(len(row) == len(header) and re.fullmatch("[0-9]{4}", row[0]), "invalid temperature row")
        year = int(row[0])
        if year > 2020:
            continue
        _check(year == 1880 + len(series), "unordered, missing or duplicate temperature year")
        _check(re.fullmatch(r"-?[0-9]*\.[0-9]{2}", row[column]), "invalid annual temperature")
        series[year] = Fraction(row[column])
    _check(len(series) == 141, "incomplete temperature series")
    return series


def _hurricanes(raw):
    """A header year with tracks but no hurricane is distinct from a missing season."""
    rows = csv.reader(io.StringIO(raw.decode("ascii"), newline=""), strict=True, skipinitialspace=True)
    seen, counts = set(), Counter()
    for header in rows:
        _check(
            len(header) == 4
            and re.fullmatch("AL[0-9]{6}", header[0])
            and header[0] not in seen
            and header[2].isdigit()
            and 1 <= int(header[2]) <= 10000
            and not header[3],
            "invalid or duplicate Atlantic storm header",
        )
        seen.add(header[0])
        season = int(header[0][4:])
        hurricane = False
        for _ in range(int(header[2])):
            fix = next(rows, None)
            _check(
                fix
                and len(fix) == 21
                and re.fullmatch("[0-9]{8}", fix[0])
                and re.fullmatch("[0-9]{4}", fix[1])
                and fix[3] in {"TD", "TS", "HU", "EX", "SD", "SS", "LO", "WV", "DB"},
                "invalid or truncated Atlantic track",
            )
            date.fromisoformat(fix[0])
            time(int(fix[1][:2]), int(fix[1][2:]))
            hurricane |= fix[3] == "HU"
        counts[season] += int(hurricane)
    _check(all(y in counts for y in history.YEARS), "missing Atlantic season")
    return {y: Fraction(counts[y]) for y in history.YEARS}


def _load(directory):
    if directory is None:
        data = _read(BUNDLED, ANNUAL_SHA, bundled=True)
        rows = csv.reader(io.StringIO(data.decode("ascii")), strict=True)
        _check(next(rows, []) == list(HEADER), "unexpected annual columns")
        series = {key: {} for key in SOURCES}
        for y, row in zip(history.YEARS, rows, strict=True):
            _check(len(row) == 4 and row[0] == str(y) and row[3].isdigit(), "invalid study year or count")
            for key, value in zip(SOURCES, row[1:], strict=True):
                series[key][y] = Fraction(value)
        return series, data

    series = {}
    for key, item in SOURCES.items():
        raw = _read(directory / item["file"], item["sha256"])
        if key == "atlantic":
            series[key] = _hurricanes(raw)
        else:
            series[key] = _temperature(raw, "Northern" if key == "north" else "Southern")
    data = history._csv(
        HEADER,
        (
            (
                y,
                f"{float(series['north'][y]):.2f}",
                f"{float(series['south'][y]):.2f}",
                int(series["atlantic"][y]),
            )
            for y in history.YEARS
        ),
    )
    _check(_digest(data) == ANNUAL_SHA, "annual extraction changed")
    return series, data


def _block(rows, first, last):
    # Preserve the original scoring and strict decision while labeling the units separately.
    block = history._block(rows, first, last)
    for target, prefix in [
        (block, "coordinator_"),
        *((entry, "") for entry in block["fixed_windows"].values()),
    ]:
        for suffix in ("", "_exact"):
            target[prefix + "mae" + suffix] = target.pop(prefix + "mae_c" + suffix)
    return block


def _forecasts(replays):
    def number(x):
        return f"{float(x):.12f}".rstrip("0").rstrip(".")

    return history._csv(
        (
            "series",
            "year",
            "mean_1",
            "mean_5",
            "mean_10",
            "mean_30",
            "choice_years",
            "coordinator",
            "observed",
            "mean_30_exact",
            "coordinator_exact",
        ),
        (
            (
                key,
                year,
                *(number(pred[n]) for n in history.WINDOWS),
                choice,
                number(pred[choice]),
                number(value),
                str(pred[30]),
                str(pred[choice]),
            )
            for key, rows in replays.items()
            for year, pred, choice, value in rows
        ),
    )


def generate(directory=None):
    _check(
        history.WINDOWS == (1, 5, 10, 30)
        and history.LOOKBACK == 10
        and history.YEARS == range(1880, 2021)
        and history.BLOCKS == ((1921, 1970), (1971, 2020)),
        "history settings differ from transfer protocol",
    )
    observations, annual = _load(directory)
    replays = {key: history.replay(values) for key, values in observations.items()}
    forecasts = _forecasts(replays)
    series = {}
    for key, rows in replays.items():
        blocks = [_block(rows, first, last) for first, last in history.BLOCKS]
        series[key] = dict(
            source=SOURCES[key], blocks=blocks, criterion_met=all(b["criterion_met"] for b in blocks)
        )
    result = dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        protocol_url=f"https://github.com/proofnova/nodera/blob/{PROTOCOL}/docs/transfer-protocol.md",
        retrieved="2027-01-01",
        annual_sha256=_digest(annual),
        forecasts_sha256=_digest(forecasts),
        input_years=[1880, 2020],
        observations_per_series=141,
        forecasts_per_series=100,
        windows_years=list(history.WINDOWS),
        preceding_errors_per_method=history.LOOKBACK,
        selection="Lowest mean absolute error, shorter window on exact ties. No reset between blocks.",
        arithmetic="Exact fractions for all comparisons. Forecast decimals show up to 12 places.",
        criterion="Coordinator MAE strictly below both 1- and 30-year MAE in every block of every series.",
        criterion_met=all(s["criterion_met"] for s in series.values()),
        series=series,
        scope="Dependent historical series and adjacent blocks. No prospective or independent replication claim.",
    )
    return {
        "annual.csv": annual,
        "forecasts.csv": forecasts,
        "summary.json": (json.dumps(result, indent=2, allow_nan=False) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir", type=Path, help="directory with pinned north.csv, south.csv and atlantic.txt"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new output directory")
    mode.add_argument("--check", type=Path, help="recompute and compare all three published files")
    args = parser.parse_args(argv)
    try:
        files = generate(args.source_dir)
        if args.check:
            for name, data in files.items():
                _read(args.check / name, _digest(data), bundled=True)
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, data in files.items():
                with (args.out / name).open("xb") as handle:
                    handle.write(data)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(
        json.dumps(
            {
                "mode": "verified" if args.check else "generated",
                "criterion_met": json.loads(files["summary.json"])["criterion_met"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
