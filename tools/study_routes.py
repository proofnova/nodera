"""Score the prespecified closed-tour comparison. No participant rows leave this process."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from itertools import islice, pairwise
from pathlib import Path
from statistics import fmean

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera.inspection import plan

ARCHIVE = "90157e563115965647c0c2a83ef781c06c8ad17b635eae88eab34fdcc196e1e5"
SOURCE = "https://github.com/dculibrk/pathgame/blob/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/game_data.zip"
PROTOCOL = "ec10756ae5ee22aa94da79b1f29c3ec19bdc67f0"
DEPOT = (300, 260)
POINT = re.compile(r"\{'x': (\d+), 'y': (\d+)\}")
BANDS = ("1-49", "50-99", "100-149", "150+")


def points(s):
    # The archived lists are single-quoted. Only parse literal coordinate pairs.
    if not s.startswith("[") or not s.endswith("]"):
        raise ValueError("invalid point list")
    result = []
    pos = 1
    for m in POINT.finditer(s):
        if s[pos : m.start()] != (", " if result else ""):
            raise ValueError("unexpected point data")
        result.append((int(m[1]), int(m[2])))
        pos = m.end()
    if pos != len(s) - 1:
        raise ValueError("unparsed point data")
    return result


def cost(route):
    return sum(abs(x - a) + abs(y - b) for (x, y), (a, b) in pairwise(route))


def extract(row, excluded):
    sites, trace = points(row["destinationpoints"]), points(row["pathpoints"])
    valid = set(sites)
    if not trace or trace[0] != DEPOT or trace[-1] != DEPOT:
        excluded["open"] += 1
        return None
    if (
        not 1 <= len(sites) <= 256
        or len(valid) != len(sites)
        or len(sites) != int(row["numdestpoints"])
        or DEPOT in valid
    ):
        excluded["invalid_destinations"] += 1
        return None
    first = list(dict.fromkeys(p for p in trace if p in valid))
    if len(first) != len(valid):
        excluded["incomplete"] += 1
        return None
    return tuple(sorted(valid)), cost([DEPOT, *first, DEPOT])


def score(sites):
    result = plan(DEPOT, sites)
    path = result["route"]
    if (
        not path
        or len(path) != len(sites) + 2
        or path[0] != DEPOT
        or path[-1] != DEPOT
        or tuple(sorted(path[1:-1])) != sites
        or cost(path) != result["length"]
        or result["length"] > result["nearest"]
    ):
        raise ValueError("invalid planner output")
    return result["length"], result["nearest"]


def summarize(pairs):
    pairs = list(pairs)
    if not pairs:
        return {"tours": 0}
    improved = sum(a > b for a, b in pairs)
    tied = sum(a == b for a, b in pairs)
    return dict(
        tours=len(pairs),
        shorter=improved,
        tied=tied,
        longer=len(pairs) - improved - tied,
        human_distance=sum(a for a, b in pairs),
        planner_distance=sum(b for a, b in pairs),
        mean_reduction_pct=round(fmean(100 * (a - b) / a for a, b in pairs), 6),
    )


def aggregate(records, scores):
    all_pairs, baseline, best = [], [], {}
    people = defaultdict(list)
    bands = {key: [] for key in BANDS}
    for uid, sites, human in records:
        machine, greedy = scores[sites]
        all_pairs.append((human, machine))
        baseline.append((human, greedy))
        bands[BANDS[min(3, len(sites) // 50)]].append((human, machine))
        people[uid].append(100 * (human - machine) / human)
        best[sites] = min(best.get(sites, human), human)
    primary = summarize(all_pairs)
    return dict(
        primary=primary,
        criterion_met=2 * primary["shorter"] > primary["tours"]
        and sum(Fraction(a - b, a) for a, b in all_pairs) > 0,
        nearest_only=summarize(baseline),
        per_identifier=dict(
            identifiers=len(people),
            mean_reduction_pct=round(fmean(fmean(rows) for rows in people.values()), 6),
        ),
        best_per_layout=summarize((h, scores[s][0]) for s, h in best.items()),
        by_size={k: summarize(v) for k, v in bands.items()},
    )


def study(path, jobs):
    excluded = Counter(skipped_prefix=64, open=0, invalid_destinations=0, incomplete=0)
    records = []
    layouts = {}
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("expected the pinned research archive")
        f.seek(0)
        with (
            zipfile.ZipFile(f) as z,
            z.open("game_16103.csv") as entry,
            io.TextIOWrapper(entry, encoding="utf-8", newline="") as stream,
        ):
            for row in islice(csv.DictReader(stream), 64, None):
                item = extract(row, excluded)
                if item:
                    sites, human = item
                    records.append((row["userid"], layouts.setdefault(sites, sites), human))
    if len(records) + sum(excluded.values()) != 16103:
        raise ValueError("unexpected row count")
    # Workers see only the unordered problems in canonical order. Re-score each
    # distinct layout once, then give every eligible record its full weight.
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        scores = dict(zip(layouts, pool.map(score, layouts, chunksize=32), strict=True))
    return dict(
        protocol_commit=PROTOCOL,
        source=SOURCE,
        archive_sha256=ARCHIVE,
        rows=16103,
        excluded=dict(excluded),
        **aggregate(records, scores),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip", type=Path)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if not 1 <= args.jobs <= 32:
        p.error("expected 1..32 workers")
    result = study(args.zip, args.jobs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as file:
        file.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
