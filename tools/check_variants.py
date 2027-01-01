"""Post-hoc symmetry and color checks on the four known repairs. No new test tasks."""

import argparse
import csv
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import study_induction as arc
from tools import study_synthesis as study

POSES = ("r0", "r90", "r180", "r270", "mirror_r0", "mirror_r90", "mirror_r180", "mirror_r270")
CODES = {
    "F": "first prediction correct",
    "L": "correct only in second or third position",
    "A": "no prediction",
    "S": "no candidate has the target dimensions",
    "C": "matching dimensions but no candidate matches every cell",
}


def transform(grid, pose, shift):
    """Reflect left to right if requested, then rotate clockwise and relabel digits."""
    arc._require(pose in POSES and type(shift) is int and 0 <= shift < 10, "invalid transform")
    result = [row[::-1] if pose.startswith("mirror_") else row for row in grid]
    for _ in range(POSES.index(pose) % 4):
        result = list(zip(*result[::-1], strict=True))
    return [[(value + shift) % 10 for value in row] for row in result]


def _request(task, pose, shift):
    examples = [
        (transform(p["input"], pose, shift), transform(p["output"], pose, shift)) for p in task["train"]
    ]
    return examples, transform(task["test"][0]["input"], pose, shift)


def _outcome(grids, target):
    if not grids:
        return "A"
    if grids[0] == target:
        return "F"
    if target in grids[1:]:
        return "L"
    if any((len(g), len(g[0])) == (len(target), len(target[0])) for g in grids):
        return "C"
    return "S"


def _counts(codes):
    counts = Counter(codes)
    return dict(
        variants=counts.total(),
        first=counts["F"],
        three=counts["F"] + counts["L"],
        abstained=counts["A"],
        later_only=counts["L"],
        wrong_dimensions=counts["S"],
        wrong_cells=counts["C"],
    )


def _report(results):
    expected = set(product(study.REPAIRS, POSES, range(10)))
    arc._require(results.keys() == expected, "incomplete variant coverage")
    outcomes = {k: code for k, (code, rule) in results.items()}
    arc._require(all(code in CODES for code in outcomes.values()), "unknown result code")
    tasks = {}
    for name in study.REPAIRS:
        rules = Counter(rule for (n, _, _), (_, rule) in results.items() if n == name and rule)
        tasks[name] = dict(
            **_counts(c for (n, _, _), c in outcomes.items() if n == name),
            first_rule_counts=dict(sorted(rules.items())),
            outcomes={pose: "".join(outcomes[name, pose, k] for k in range(10)) for pose in POSES},
        )
    return dict(
        schema_version=1,
        diagnostic="post_hoc",
        synthesis_commit=study.PLAN,
        arc_commit=arc.ARC_COMMIT,
        evaluation_manifest_sha256=arc.ARC_MANIFEST_SHA,
        source_sha256={module.__name__: digest for module, digest in study.HASHES.items()},
        scope="Four known repairs, 80 indexed presentations each. Not independent tasks. No change to the primary decision.",
        transforms="Optional left-right reflection, clockwise rotation, then add k modulo 10 to every color on both sides of each example, query and target.",
        columns="Each outcome string runs from k=0 to k=9. r0 with k=0 is the original.",
        codes=CODES,
        overall=_counts(outcomes.values()),
        originals=_counts(outcomes[name, "r0", 0] for name in study.REPAIRS),
        non_identity=_counts(c for (_, pose, k), c in outcomes.items() if pose != "r0" or k != 0),
        by_pose={pose: _counts(c for (_, p, _), c in outcomes.items() if p == pose) for pose in POSES},
        by_shift={
            str(k): _counts(c for (_, _, shift), c in outcomes.items() if k == shift) for k in range(10)
        },
        tasks=tasks,
    )


def generate(evaluation, jobs=4):
    arc._require(type(jobs) is int and 1 <= jobs <= 16, "expected 1..16 workers")
    study._check_sources()
    tasks = arc._tasks(evaluation)
    arc._require(all(len(tasks[n]["test"]) == 1 for n in study.REPAIRS), "unexpected repair inputs")
    keys = list(product(study.REPAIRS, POSES, range(10)))
    requests = (_request(tasks[n], p, k) for n, p, k in keys)
    # The workers receive only examples and a query. Freeze all predictions before grading.
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        answers = list(pool.map(study._predict, requests, chunksize=2))
    results = {}
    for (n, p, k), (_, grids, rule) in zip(keys, answers, strict=True):
        target = arc._grid(transform(tasks[n]["test"][0]["output"], p, k))
        results[n, p, k] = _outcome(grids, target), rule
    return _report(results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new JSON file")
    mode.add_argument("--check", type=Path, help="recompute and verify an existing report")
    args = parser.parse_args(argv)
    try:
        report = generate(args.evaluation, args.jobs)
        raw = (json.dumps(report, indent=2, allow_nan=False) + "\n").encode("ascii")
        if args.check:
            arc._require(
                arc._read(args.check, 1 << 20).replace(b"\r\n", b"\n") == raw, "variant report changed"
            )
        else:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("xb") as f:
                f.write(raw)
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(dict(mode="verified" if args.check else "generated", **report["overall"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
