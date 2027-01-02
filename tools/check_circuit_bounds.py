"""Rebuild the separate integer bounds without changing the preregistered scores."""

import argparse
import csv
import io
import sys
from collections import Counter
from itertools import pairwise
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import circuit_bounds as bounds  # noqa: E402
from nodera import circuits  # noqa: E402
from nodera.academy import read, require, save  # noqa: E402
from tools import study_circuits as study  # noqa: E402


def generate(root, directory=None):
    original = read(root / "circuits" / "summary.json")
    circuits.check_summary(original)
    text = study.source("TSPData_release.csv", circuits.CSV, directory)
    records = list(csv.DictReader(io.StringIO(text)))
    rows, extra = [], []
    for row, digest in zip(original["layouts"], study.HASHES, strict=True):
        i, n = row["id"], row["cities"]
        points = study.layout(study.source(f"Graph{i}.lib", digest, directory), n)
        matrix = bounds.weights(points)
        # Co-located cities have identical edge weights. Validate their counts separately.
        index = {point: j for j, point in enumerate(points)}
        costs = {}
        for record in records:
            if int(record["graphID"]) != i:
                continue
            axes = [map(int, record[k].strip(",").split(",")) for k in ("xCoordTour", "yCoordTour")]
            route = list(zip(*axes, strict=True))
            require(Counter(route) == Counter(points))
            person = record["participantID"]
            require(person and person not in costs)
            costs[person] = sum(matrix[index[a]][index[b]] for a, b in pairwise([*route, route[0]]))
        require(len(costs) == circuits.PEOPLE)
        rows.append(
            dict(
                id=i,
                cities=n,
                human_units=min(costs.values()),
                program_units=bounds.cost(matrix, row["order"]),
                **bounds.bracket(matrix, row["order"]),
            )
        )
        if not rows[-1]["complete"]:
            proof = bounds.bracket(matrix, rows[-1]["candidate_order"], limit=bounds.EXTENDED_LIMIT)
            extra.append(dict(id=i, **proof))
    result = bounds.summary(rows)
    bounds.check(result, original)
    completion = dict(post_hoc=True, visit_limit=bounds.EXTENDED_LIMIT, layouts=extra)
    bounds.check_completion(result, completion)
    return result, completion


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="directory with archived CSV and graphs")
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument("--write", type=Path, help="reports root, requires the original circuits/summary.json")
    dest.add_argument("--check", type=Path, help="reports root containing circuits/bounds.json")
    args = parser.parse_args()
    root = args.check or args.write
    result, completion = generate(root, args.source)
    extra_path = root / "circuits" / "completion.json"
    path = root / "circuits" / "bounds.json"
    if args.check:
        require(result == read(path), "independent bounds differ from the published artifact")
        require(completion == read(extra_path), "extended search differs from the published artifact")
        bounds.verify(root)
    else:
        save(path, result)
        save(extra_path, completion)
    print(result["groups"])


if __name__ == "__main__":
    main()
