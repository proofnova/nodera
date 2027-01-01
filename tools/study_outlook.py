"""Replay the next-quarter comparison from the two pinned Philadelphia Fed workbooks."""

import argparse
import hashlib
import io
import json
import struct
import sys
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import outlook as study
from nodera.academy import require


def _read(path):
    require(path.is_file() and not path.is_symlink(), "expected regular outlook sources")
    with path.open("rb") as stream:
        raw = stream.read(1_048_577)
    require(hashlib.sha256(raw).hexdigest() == study.SOURCES[path.name], f"{path.name} SHA-256 mismatch")
    return raw


def _xls(raw):
    """Only BIFF numeric, label and error cells from this digest-pinned single sheet."""
    cells = {}
    offset = 0
    while offset < len(raw):
        tag, size = struct.unpack_from("<HH", raw, offset)
        offset += 4
        payload = raw[offset : offset + size]
        offset += size
        require(len(payload) == size, "truncated UNEMP source")
        if tag not in (0x203, 0x204, 0x205):
            continue
        key = struct.unpack_from("<HH", payload)
        require(key not in cells)
        if tag == 0x204:
            require(len(payload) == 8 + struct.unpack_from("<H", payload, 6)[0])
            value = payload[8:].decode("ascii")
        elif tag == 0x203:
            value = struct.unpack_from("<d", payload, 6)[0]
        else:
            require(payload[6:] == b"\x2a\x01", "invalid missing-data marker")
            value = None
        cells[key] = value
    require(len(cells) == 233 * 31)
    require(
        [cells[0, c] for c in (0, 2, 11, 12, 26)]
        == ["Date", "SPFfor_Step2", "NCfor_Step1", "NCfor_Step2", "Realiz1"]
    )
    return cells


def _median(raw):
    with ZipFile(io.BytesIO(raw)) as archive:
        strings = [
            "".join(s.itertext()) for s in ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        ]
        rows = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml")).find("{*}sheetData")
    series = {}
    for i, row in enumerate(rows):
        values = {c.get("r").rstrip("0123456789"): c.findtext("{*}v") for c in row}
        if not i:
            require([strings[int(values[k])] for k in "ABE"] == ["YEAR", "QUARTER", "UNEMP3"])
        elif values.get("A") and values.get("B"):
            year, q = (int(Decimal(values[k])) for k in "AB")
            key = f"{year}Q{q}"
            require(key not in series)
            if values.get("E"):
                series[key] = float(values["E"])
    return series


def _normalize(x):
    require(type(x) is float and 0 <= x <= 100)
    return int(Decimal(str(x)).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_EVEN) * study.SCALE)


def extract(cells, medians):
    errors = []
    for j in range(1, 233):
        i = j - 2
        require(cells[j, 0] == study.quarter(i).replace("Q", ":0"), "target date mismatch")
        forecast, hold, actual = (cells[j, k] for k in (2, 12, 26))
        eligible = all(x is not None for x in (forecast, hold, actual))
        require(eligible == (0 <= i < study.N), "target coverage changed")
        if not eligible:
            continue
        origin = study.quarter(i - 1)
        require(origin in medians and abs(forecast - medians[origin]) <= 1e-8, "median survey mismatch")
        require(abs(hold - cells[j - 1, 11]) <= 1e-8, "no-change survey mismatch")
        m, h, y = map(_normalize, (forecast, hold, actual))
        errors.append((abs(m - y), abs((m + h) // 2 - y), abs(h - y)))
    return errors


def generate(folder):
    cells = _xls(_read(folder / "outlook.xls"))
    medians = _median(_read(folder / "median.xlsx"))
    return study.evaluate(extract(cells, medians))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        trials, report = generate(args.raw)
        files = {"trials.csv": trials, "summary.json": json.dumps(report, indent=2, sort_keys=True) + "\n"}
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, text in files.items():
                with (args.out / name).open("x", encoding="utf8", newline="") as stream:
                    stream.write(text)
        else:
            for name, text in files.items():
                path = args.check / name
                require(
                    path.is_file() and not path.is_symlink() and path.read_text(encoding="utf8") == text,
                    f"{name} changed",
                )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("verified" if args.check else "generated", study.N, "quarters")
    return 0


if __name__ == "__main__":
    sys.exit(main())
