"""Compare the frozen planner with the best eligible order on each multi-identifier layout."""

import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from heapq import nsmallest
from itertools import islice
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import inspection
from tools import study_routes as routes

PROTOCOL = "746d93b5df5cdd8642ff63af9df188f146ca4338"
EXTRACTOR = "3dfb786104b0e71f3af8b93dfddac6ab2c6391ddb52b8553f1f47be88241de77"
PLANNER = "bf6c6eb9717406296731f7d9d876c72886e55ca0106bd929256ae018bcdabe25"
FREQUENCIES = {1: 13174, 2: 4, 3: 1, 12: 1}


@dataclass
class Attempts:
    identifiers: set[str] = field(default_factory=set)
    count: int = 0
    best: int | None = None

    def add(self, identifier, distance):
        self.identifiers.add(identifier)
        self.count += 1
        if self.best is None or distance < self.best:
            self.best = distance


@dataclass(frozen=True)
class Comparison:
    destinations: int
    identifiers: int
    attempts: int
    human: int
    planner: int
    bound: int


def check_code():
    for module, expected in ((routes, EXTRACTOR), (inspection, PLANNER)):
        raw = Path(module.__file__).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("the frozen route code has changed")


def collect(rows, excluded):
    # Store compact coordinate keys rather than millions of point tuples or the original paths.
    layouts = {}
    for row in rows:
        item = routes.extract(row, excluded)
        if item is not None:
            sites, distance = item
            key = json.dumps(sites, separators=(",", ":")).encode("ascii")
            if key not in layouts:
                layouts[key] = Attempts()
            layouts[key].add(row["userid"], distance)
    return layouts


def lower_bound(sites):
    vertices = (routes.DEPOT, *sites)
    total = 0
    for x, y in vertices:
        distances = (abs(x - a) + abs(y - b) for a, b in vertices if (x, y) != (a, b))
        total += sum(nsmallest(2, distances))
    # With one destination, the single edge must be traversed twice.
    return total if len(sites) == 1 else (total + 1) // 2


def compare(layouts):
    qualifying = []
    for key, attempts in layouts.items():
        if len(attempts.identifiers) >= 2:
            sites = tuple(map(tuple, json.loads(key)))
            qualifying.append((hashlib.sha256(key).hexdigest(), sites, attempts))

    observations = []
    for _, sites, attempts in sorted(qualifying, key=lambda entry: entry[:2]):
        planned, _ = routes.score(sites)
        bound = lower_bound(sites)
        if attempts.best is None or min(attempts.best, planned) < bound:
            raise ValueError("a distance violates the independent lower bound")
        observations.append(
            Comparison(len(sites), len(attempts.identifiers), attempts.count, attempts.best, planned, bound)
        )
    return observations


def counts(items):
    # Several descriptive bands contain just one layout. Keep their individual distances private.
    return dict(
        layouts=len(items),
        attempts=sum(o.attempts for o in items),
        shorter=sum(o.planner < o.human for o in items),
        tied=sum(o.planner == o.human for o in items),
        longer=sum(o.planner > o.human for o in items),
    )


def summary(items):
    stats = counts(items)
    mean = sum(Fraction(o.human - o.planner, o.human) for o in items) / len(items)
    return dict(
        **stats,
        human_distance=sum(o.human for o in items),
        planner_distance=sum(o.planner for o in items),
        mean_reduction_pct=float(round(100 * mean, 6)),
        human_at_bound=sum(o.human == o.bound for o in items),
        planner_at_bound=sum(o.planner == o.bound for o in items),
        criterion_met=2 * stats["shorter"] > len(items) and mean > 0,
    )


def aggregate(items):
    if len(items) != 6:
        raise ValueError("expected six shared layouts")
    overall = summary(items)
    halves = {"A": summary(items[:3]), "B": summary(items[3:])}
    return dict(
        overall=overall,
        halves=halves,
        criterion_met=overall["criterion_met"] and all(d["criterion_met"] for d in halves.values()),
        by_size={
            band: counts([o for o in items if min(o.destinations // 50, 3) == i])
            for i, band in enumerate(routes.BANDS)
        },
        by_identifiers={
            "2": counts([o for o in items if o.identifiers == 2]),
            "3-4": counts([o for o in items if 3 <= o.identifiers <= 4]),
            "5+": counts([o for o in items if o.identifiers >= 5]),
        },
    )


def study(path):
    check_code()
    with Path(path).open("rb") as source:
        raw = source.read(16 * 1024 * 1024 + 1)
    if hashlib.sha256(raw).hexdigest() != routes.ARCHIVE:
        raise ValueError("expected the pinned PathGame archive")

    excluded = Counter(skipped_prefix=64, open=0, invalid_destinations=0, incomplete=0)
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as archive,
        archive.open("game_16103.csv") as entry,
        io.TextIOWrapper(entry, encoding="utf-8", newline="") as stream,
    ):
        layouts = collect(islice(csv.DictReader(stream), 64, None), excluded)
    frequencies = Counter(len(a.identifiers) for a in layouts.values())
    eligible = sum(a.count for a in layouts.values())
    rows = eligible + sum(excluded.values())
    if rows != 16103 or eligible != 16013 or excluded["open"] != 26 or frequencies != FREQUENCIES:
        raise ValueError("archive census differs from the registered panel")

    return dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        source=routes.SOURCE,
        archive_sha256=routes.ARCHIVE,
        extractor_sha256=EXTRACTOR,
        planner_sha256=PLANNER,
        rows=rows,
        excluded=dict(excluded),
        eligible_attempts=eligible,
        eligible_layouts=len(layouts),
        layout_frequencies={str(n): count for n, count in frequencies.items()},
        **aggregate(compare(layouts)),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path, help="pinned PathGame game_data.zip")
    parser.add_argument("--out", type=Path, required=True, help="new aggregate JSON file")
    args = parser.parse_args(argv)
    try:
        if args.out.exists() or args.out.is_symlink():
            raise ValueError("choose a new output file")
        report = study(args.zip)
        output = json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as file:
            file.write(output)
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile) as error:
        parser.error(str(error))
    print(output, end="")


if __name__ == "__main__":
    main()
