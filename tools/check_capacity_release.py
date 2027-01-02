"""Check the separately recorded January 2027 CUM forecast against two local Fed workbooks."""

import argparse
import hashlib
import json
import sys
from fractions import Fraction
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import replication
from nodera.academy import require
from tools.study_replication import _observations, _rate, _rows

RECORD = "d7b6d9f2bc8e65f425f30a43565953589d9daec3"
ORIGIN = "c5c2114a170b7d53e951ae17602a6b9a5382a8bb7aa8861380dd4fdefb30ce63"
TARGET = "2027:01"


def _history(path):
    # These workbooks grow monthly. Pin the 30 input cells, not the entire new file.
    rows = _rows(path, replication.ARCHIVE, 1, allow_updated=True)
    _, header = next(rows, (None, {}))
    require(header.get("A") == "DATE" and len(set(header.values())) == len(header), "invalid header")
    columns = {name: col for col, name in header.items()}
    require("CUM26M1" in columns and "CUM26M2" in columns, "missing forecast vintage")
    previous, origin = columns["CUM26M1"], columns["CUM26M2"]
    jan, feb = columns.get("CUM27M1"), columns.get("CUM27M2")
    require(feb is None or jan is not None, "missing January 2027 vintage")
    prior, past = set(), {}
    outcome = None
    for date, cells in _observations(rows):
        for col, december in ((previous, "2025:12"), (jan, "2026:12")):
            if col in cells:
                require(date <= december, "premature January release")
                if date == december:
                    _rate(cells[col])
                    prior.add(col)
        if origin in cells:
            require(date <= "2026:01", "future observation in forecast vintage")
            if date.endswith(":01") and date >= "1997:01":
                past[int(date[:4])] = _rate(cells[origin])
        if feb in cells:
            require(date <= TARGET, "future observation in verification vintage")
            if date == TARGET:
                outcome = _rate(cells[feb])
    require(previous in prior and (jan is None or jan in prior), "missing preceding December")
    require(set(past) == set(replication.years(2026)), "incomplete forecast window")
    lines = "".join(f"2026,{year},{past[year]}\n" for year in replication.years(2026))
    require(hashlib.sha256(lines.encode("ascii")).hexdigest() == ORIGIN, "forecast history changed")
    forecasts = replication.forecast(past[2026], sum(past.values()))
    require(
        forecasts == (Fraction(453841, 6000), Fraction(378, 5), Fraction(22921, 300), Fraction(90961, 1200)),
        "predictions differ from the public record",
    )
    return forecasts, outcome


def _first(path):
    rows = _rows(path, replication.RELEASES, 2, allow_updated=True)
    _, title = next(rows, (None, {}))
    require(title.get("A") == "Capacity Utilization Rate: Manufacturing (CUM)", "wrong series")
    header = next((row for i, row in rows if i >= 5), {})
    require(header.get("A") == "Date" and header.get("B") == "First", "missing First column")
    confirmed = False
    outcome = None
    for date, cells in _observations(rows):
        if date == "2026:01":
            confirmed = "B" in cells and _rate(cells["B"]) == 756
        if date == TARGET and "B" in cells:
            outcome = _rate(cells["B"])
    require(confirmed, "January 2026 first release missing or changed")
    return outcome


def check(archive, releases):
    require(not archive.samefile(releases), "expected separate workbooks")
    forecasts, outcome = _history(archive)
    first = _first(releases)
    require((first is None) == (outcome is None), "only one workbook has the January 2027 release")
    require(first == outcome, "January 2027 releases disagree")
    report = dict(
        target=TARGET,
        forecast_vintage="2026M2",
        record_commit=RECORD,
        units="percentage points",
        forecast_exact=dict(zip(replication.METHODS, map(str, forecasts), strict=True)),
    )
    if first is None:
        return dict(report, status="pending")
    actual = Fraction(first, 10)
    return dict(
        report,
        status="scored",
        verification_vintage="2027M2",
        first_release_exact=str(actual),
        absolute_error_exact={
            k: str(abs(v - actual)) for k, v in zip(replication.METHODS, forecasts, strict=True)
        },
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path, help="cumMvMd.xlsx")
    parser.add_argument("--releases", required=True, type=Path, help="cum_first_second_third.xlsx")
    args = parser.parse_args(argv)
    try:
        report = check(args.archive, args.releases)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
