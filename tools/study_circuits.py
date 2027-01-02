"""Fetch pinned public files in memory and reproduce the 15-layout comparison."""

import argparse
import csv
import hashlib
import io
import sys
from pathlib import Path
from urllib.request import urlopen

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import circuits as c  # noqa: E402
from nodera.academy import read, require, save  # noqa: E402

BASE = f"https://raw.githubusercontent.com/markoskyritsis/ETSPPartData/{c.SOURCE}/"
HASHES = (
    "dd62461f88ce4d5caebfcd41e6cad40b411a1d2432a092a79d9eec0171308445",
    "6c10a40b31ba3fe6fc724099892e9fb797ec97da44e3e18b65a1a5ad2305f8a4",
    "79d00133a8dd3a032a918e341a30f540e1a28607056e1c075ba9074137f8e366",
    "31eb429c85d2149ef717a4480eb57ac21859126c4d444d352ca3697ee6dd6425",
    "9ac4fd507e65c6cdc3b94d21fa14fc09346317e64276b4d4c59acf90e92a4062",
    "630d3c88ed170addfabb4fd6d00cc21c7b39d1399da0085bd514c720d4d893db",
    "d613becf35f5fbb99991cbfb5a1fff512fede6a464cc7c21e5842ff073b648b6",
    "c63e9de9b7baef2e6aacfa586e01c7d85a615857ae4cc876dd18b0cc0a4710c0",
    "61e9770e984f2e0ed0ec8f967fb24baee9f68349a0f68142c46878b12bb9cb8a",
    "899f860769109ed8710c481e21d5cfd31fd2947b040be03ac9b5a64ec578d33a",
    "1adee005f4b76e243e56281b8e0f0184f05c2cc4032356dab57a777e291f6686",
    "24dc98b1912ef98508fc489d293f847024b1b32c0345010242d30b9a153f73d7",
    "ef9d83a6f54b98aeb135a96363d3a691e56fced605c16828e4253c3622faa32e",
    "130c5563c901b072198d24f238556b721c2bd2f1721e19bc015ba5a40112d097",
    "379b7a6564200e81e4661185b8ef624553f97461880293cd22fc942a76e83c66",
)


def source(name, digest, directory):
    if directory is None:
        with urlopen(BASE + name, timeout=30) as response:
            data = response.read(8 << 20)
    else:
        data = (directory / name).read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f"unexpected SHA-256 for {name}")
    return data.decode("utf-8-sig")


def layout(text, n):
    lines = text.split("NODE_COORD_SECTION", 1)[1].split("EOF", 1)[0].strip().splitlines()
    cities = [tuple(map(int, line.split())) for line in lines if line.strip()]
    require(len(cities) == n and len({r[0] for r in cities}) == n and all(len(r) == 3 for r in cities))
    return sorted((x, y) for _, x, y in cities)


def records(text, layouts, people):
    samples = [dict() for _ in layouts]
    starts = [set() for _ in layouts]
    for record in csv.DictReader(io.StringIO(text)):
        i, person = int(record["graphID"]), record["participantID"].strip()
        require(0 <= i < len(layouts) and person and person not in samples[i], "unknown or duplicate record")
        axes = [map(int, record[k].strip(",").split(",")) for k in ("xCoordTour", "yCoordTour")]
        route = list(zip(*axes, strict=True))
        samples[i][person] = c.distance(route, layouts[i])
        starts[i].add(route[0])
    require(all(len(s) == 1 for s in starts), "inconsistent starting points")
    require(len(samples[0]) == people and all(s.keys() == samples[0].keys() for s in samples), "missing IDs")
    return [min(s.values()) for s in samples]


def generate(commit, directory=None):
    layouts = [
        layout(source(f"Graph{i}.lib", digest, directory), n)
        for i, (digest, n) in enumerate(zip(HASHES, c.SIZES, strict=True))
    ]
    programs = [c.search(points) for points in layouts]
    human = records(source("TSPData_release.csv", c.CSV, directory), layouts, c.PEOPLE)
    rows = [
        dict(id=i, cities=len(points), order=order, human_best=h, program=d)
        for i, (points, (order, d), h) in enumerate(zip(layouts, programs, human, strict=True))
    ]
    return c.summarize(rows, commit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="local source folder, otherwise fetch the pinned files")
    parser.add_argument("--programs-commit", required=True)
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument("--out", type=Path, help="write a new summary.json here")
    dest.add_argument("--check", type=Path, help="reports root containing circuits/summary.json")
    args = parser.parse_args()
    report = generate(args.programs_commit, args.source)
    if args.check:
        published = read(args.check / "circuits" / "summary.json")
        c.check_summary(published)
        require(published == report, "replay differs from published comparison")
    else:
        save(args.out / "summary.json", report)
    print(report["groups"])


if __name__ == "__main__":
    main()
