"""Check the Philadelphia Fed's real-time workbook and replay 40 January forecasts."""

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

from nodera import vintages
from nodera.academy import require

PROTOCOL = "63bb59e2bacc26dfbe007dde3676b0f9f029f157"
SOURCE = "https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/ruc"


def _xml(book, name):
    require(book.namelist().count(name) == 1 and book.getinfo(name).file_size <= 20 << 20)
    raw = book.read(name)
    require(b"<!" not in raw and b"\x00" not in raw, "unexpected workbook XML")
    return ElementTree.fromstring(raw)


def _extract(book):
    strings = ["".join(c.itertext()) for c in _xml(book, "xl/sharedStrings.xml")]
    sheet = _xml(book, "xl/worksheets/sheet1.xml").find("{*}sheetData")
    require(sheet is not None and len(sheet) > 1, "missing worksheet")

    def label(cell):
        value = cell.findtext("{*}v", "")
        require(cell.get("t") == "s" and value.isdecimal() and int(value) < len(strings))
        return strings[int(value)]

    def column(cell):
        ref = cell.get("r", "")
        require(re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*", ref))
        return ref.rstrip("0123456789")

    require(label(sheet[0][0]) == "DATE")
    headers = {}
    for cell in sheet[0][1:]:
        if cell.findtext("{*}v") is not None:
            name = label(cell)
            require(name not in headers, "duplicate vintage")
            headers[name] = column(cell)
    q1, prior = {}, {}
    for y in vintages.VINTAGES:
        first, before = f"RUC{y % 100:02}Q1", f"RUC{(y - 1) % 100:02}Q4"
        require(first in headers and before in headers, "missing release column")
        q1[headers[first]] = y
        prior[headers[before]] = y
    require(len(q1) == len(prior) == len(vintages.VINTAGES) and q1.keys().isdisjoint(prior))
    rows = {}
    preceding = set()
    for row in sheet[1:]:
        if not len(row) or row[0].findtext("{*}v") is None:
            continue
        date = label(row[0])
        require(re.fullmatch(r"[0-9]{4}:(?:0[1-9]|1[0-2])", date) and date not in rows)
        rows[date] = {}
        for c in row[1:]:
            value = c.findtext("{*}v")
            if not value or (c.get("t") == "s" and label(c) == "#N/A"):
                continue
            col = column(c)
            if col in prior:
                require(date < f"{prior[col]}:01", "January already available in prior Q4")
                if date.startswith(str(prior[col] - 1)) and c.get("t", "n") == "n":
                    preceding.add(prior[col])
            if col in q1:
                y = q1[col]
                require(date <= f"{y}:01", "data after January in February vintage")
                if date.endswith(":01") and int(date[:4]) >= y - 29:
                    require(y not in rows[date] and c.find("{*}f") is None and c.get("t", "n") == "n")
                    require(re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,16})?", value))
                    rate = 10 * Fraction(value)
                    require(rate.denominator == 1 and 0 <= rate <= 1000, "invalid tenths")
                    rows[date][y] = int(rate)
    require(preceding == set(vintages.VINTAGES), "empty preceding Q4 vintage")
    panel = {}
    for y in vintages.VINTAGES:
        dates = [f"{j}:01" for j in range(y - 29, y + 1)]
        require(all(y in rows.get(d, {}) for d in dates), "missing January observation")
        panel[y] = tuple(rows[d][y] for d in dates)
    return panel


def read_panel(archive, allow_updated=False):
    """Later files must reproduce the precise 1,230-cell panel, including deep revisions."""
    require(archive.is_file() and not archive.is_symlink(), "expected a regular workbook")
    with archive.open("rb") as stream:
        raw = stream.read((4 << 20) + 1)
    require(len(raw) <= 4 << 20)
    require(allow_updated or hashlib.sha256(raw).hexdigest() == vintages.SOURCE, "workbook SHA-256 mismatch")
    try:
        with ZipFile(io.BytesIO(raw)) as book:
            panel = _extract(book)
    except (BadZipFile, ElementTree.ParseError, KeyError, IndexError, RuntimeError) as exc:
        raise ValueError("invalid real-time workbook") from exc
    lines = "".join(
        f"{year},{year - 29 + i},{rate}\n" for year in vintages.VINTAGES for i, rate in enumerate(panel[year])
    )
    require(hashlib.sha256(lines.encode("ascii")).hexdigest() == vintages.PANEL, "selected panel changed")
    return panel


def generate(archive, allow_updated=False):
    panel = read_panel(archive, allow_updated)
    raw = vintages.trials(panel)
    data = raw.encode()
    summary = vintages.recount(raw)
    summary.update(
        protocol_commit=PROTOCOL,
        schema_version=1,
        source=SOURCE,
        source_sha256=vintages.SOURCE,
        panel_sha256=vintages.PANEL,
        trials_sha256=hashlib.sha256(data).hexdigest(),
        credit="Federal Reserve Bank of Philadelphia, Real-Time Data Set for Macroeconomists, RUC. U.S. Bureau of Labor Statistics. Reaggregated by NODERA.",
        units="Percentage points. Window sums and latest_tenths are integer tenths. Predictions and first releases are exact fractions of a percentage point.",
        scope="Retrospective January forecasts at February 15 of the preceding year, verified using the first quarterly vintage. Dependent years. No prospective claim.",
    )
    return {
        "trials.csv": data,
        "summary.json": (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="Philadelphia Fed rucQvMd.xlsx")
    parser.add_argument(
        "--allow-updated", action="store_true", help="require identical frozen cells in a later workbook"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, help="directory containing the published outputs")
    mode.add_argument("--out", type=Path, help="new output directory")
    args = parser.parse_args(argv)
    try:
        files = generate(args.archive, args.allow_updated)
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
