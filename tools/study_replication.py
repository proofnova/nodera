"""Rebuild the first-release manufacturing study from two Philadelphia Fed workbooks."""

import argparse
import hashlib
import io
import json
import re
import sys
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import replication as study
from nodera.academy import require
from tools.study_vintages import _xml

PROTOCOL = "45f6f33740d7b1ab0696f800700fb39f59f9ff72"
SOURCE = "https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/cum"


def _rows(path, digest, sheet, allow_updated):
    require(path.is_file() and not path.is_symlink(), "expected regular workbook")
    with path.open("rb") as stream:
        archive = stream.read((4 << 20) + 1)
    require(len(archive) <= 4 << 20, "workbook too large")
    require(allow_updated or hashlib.sha256(archive).hexdigest() == digest, "workbook SHA-256 mismatch")
    try:
        with ZipFile(io.BytesIO(archive)) as book:
            strings = ["".join(c.itertext()) for c in _xml(book, "xl/sharedStrings.xml")]
            name = f"xl/worksheets/sheet{sheet}.xml"
            require(book.namelist().count(name) == 1 and book.getinfo(name).file_size <= 32 << 20)
            raw = book.read(name)
    except (BadZipFile, KeyError, RuntimeError, ElementTree.ParseError) as exc:
        raise ValueError("invalid workbook") from exc
    require(b"<!" not in raw and b"\x00" not in raw, "unexpected worksheet XML")

    # Only one row of the monthly sheet (over half a million cells) must be live at once.
    try:
        for _, row in ElementTree.iterparse(io.BytesIO(raw)):
            if not row.tag.endswith("}row") and row.tag != "row":
                continue
            cells = {}
            for cell in row:
                ref = cell.get("r", "")
                col = ref.rstrip("0123456789")
                require(ref == col + row.get("r", "") and col not in cells and col.isalpha())
                require(cell.find("{*}f") is None, "formula cell")
                value = cell.findtext("{*}v", "")
                if cell.get("t") == "s":
                    require(value.isdecimal() and int(value) < len(strings))
                    value = strings[int(value)]
                else:
                    require(cell.get("t", "n") == "n")
                if value not in ("", "#N/A"):
                    cells[col] = value
            if cells:
                yield int(row.get("r")), cells
            row.clear()
    except ElementTree.ParseError as exc:
        raise ValueError("invalid worksheet") from exc


def _rate(text):
    require(re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,16})?", text), "invalid rate")
    rate = 10 * Fraction(text)
    require(rate.denominator == 1 and 0 <= rate <= 1000, "invalid tenths")
    return int(rate)


def _observations(rows):
    seen = set()
    for _, cells in rows:
        date = cells.get("A", "")
        require(re.fullmatch(r"[0-9]{4}:(?:0[1-9]|1[0-2])", date) and date not in seen, "invalid date")
        seen.add(date)
        yield date, cells


def read_panel(archive, releases, allow_updated=False):
    rows = _rows(archive, study.ARCHIVE, 1, allow_updated)
    _, header = next(rows, (None, {}))
    require(header.get("A") == "DATE" and len(set(header.values())) == len(header), "invalid header")
    columns = {v: k for k, v in header.items()}
    selected = {}
    for y in study.VINTAGES:
        jan, feb = f"CUM{y % 100:02}M1", f"CUM{y % 100:02}M2"
        require(jan in columns and feb in columns, "missing vintage")
        selected[y] = columns[jan], columns[feb]
    panel = {y: {} for y in study.VINTAGES}
    prior = set()
    for date, cells in _observations(rows):
        for y, (jan, feb) in selected.items():
            if jan in cells:
                require(date < f"{y}:01", "premature January release")
                if date == f"{y - 1}:12":
                    _rate(cells[jan])
                    prior.add(y)
            if feb in cells:
                require(date <= f"{y}:01", "future observation in origin")
                if date.endswith(":01") and int(date[:4]) >= y - 29:
                    panel[y][int(date[:4])] = _rate(cells[feb])
    require(prior == set(study.VINTAGES), "missing preceding December")
    for y, past in panel.items():
        require(set(past) == set(study.years(y)), "unexpected January coverage")

    rows = _rows(releases, study.RELEASES, 2, allow_updated)
    header = next((row for i, row in rows if i >= 5), {})
    require(header.get("A") == "Date" and header.get("B") == "First", "missing first release column")
    checked = set()
    for date, cells in _observations(rows):
        y = int(date[:4])
        if date.endswith(":01") and y in panel:
            require("B" in cells and panel[y][y] == _rate(cells["B"]), "first release mismatch")
            checked.add(y)
    require(checked == set(study.VINTAGES), "missing first release")
    lines = "".join(f"{y},{j},{panel[y][j]}\n" for y in study.VINTAGES for j in study.years(y))
    require(hashlib.sha256(lines.encode("ascii")).hexdigest() == study.PANEL, "selected panel changed")
    return {y: tuple(past[j] for j in study.years(y)) for y, past in panel.items()}


def generate(archive, releases, allow_updated=False):
    raw = study.trials(read_panel(archive, releases, allow_updated))
    report = study.recount(raw)
    report.update(
        protocol_commit=PROTOCOL,
        schema_version=1,
        source=SOURCE,
        source_sha256=study.ARCHIVE,
        releases_sha256=study.RELEASES,
        panel_sha256=study.PANEL,
        trials_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        credit="Federal Reserve Bank of Philadelphia, Real-Time Data Set for Macroeconomists, CUM. Federal Reserve Board. Reaggregated by NODERA.",
        units="Percentage points. Columns ending in _tenths contain integer tenths of a point.",
        scope="Retrospective. February 1997 lacks January 1968, so there is no 1998 forecast. The primary 5% rule was chosen after examining unemployment. Shared macroeconomic shocks are possible.",
    )
    return {
        "trials.csv": raw.encode(),
        "summary.json": (json.dumps(report, sort_keys=True, indent=2) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="cumMvMd.xlsx")
    parser.add_argument("--releases", type=Path, required=True, help="cum_first_second_third.xlsx")
    parser.add_argument("--allow-updated", action="store_true", help="still require all frozen observations")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path)
    mode.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(args.archive, args.releases, args.allow_updated)
        if args.check:
            for name, data in files.items():
                path = args.check / name
                require(path.is_file() and not path.is_symlink(), "expected a published file")
                with path.open("rb") as stream:
                    require(stream.read(1 << 20).replace(b"\r\n", b"\n") == data, f"{name} changed")
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, data in files.items():
                with (args.out / name).open("xb") as stream:
                    stream.write(data)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                criterion_met=json.loads(files["summary.json"])["criterion_met"],
            )
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
