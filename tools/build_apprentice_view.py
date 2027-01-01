"""Reproduce all 30 teaching cards from the pinned study, including failed predictions."""

import argparse
import csv
import io
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import apprentice, revision
from tools import study_apprentice as first
from tools import study_revision as second
from tools.apprentice_view import render
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

LICENSE = "8360699be7ffadd4b460e4287c1f7d0ada282518ee8e375fff603b1b3ecbb43f"
TRIALS = "391c78ec2f6a37e5783ed2fbbdd80a8cf1628618e9ac09b3fe2f5b4609782f05"


def build(training, evaluation, arc2, license_path):
    license_bytes = _read(license_path, 32768).replace(b"\r\n", b"\n")
    _require(_digest(license_bytes) == LICENSE, "expected original ARC-AGI-2 license")
    groups = first.src.sources(training, evaluation, arc2)
    first._verify(groups)
    raw = _read(ROOT / "reports/apprentice/trials.csv", 1 << 20).replace(b"\r\n", b"\n")
    _require(_digest(raw) == TRIALS, "teaching table changed")
    newer = _read(ROOT / "reports/revision/trials.csv", 1 << 20).replace(b"\r\n", b"\n")
    _require(
        _digest(newer) == "d647acff9c78eb4fc49a5b72c2348ef20fa494200886429ef0d82cf599385403",
        "revision table changed",
    )
    revisions = {
        r["lesson"]: r for r in csv.DictReader(io.StringIO(newer.decode("ascii")), strict=True) if r["lesson"]
    }
    texts = apprentice.lessons()
    cards = []
    for row in sorted(
        csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True), key=lambda r: r["lesson"]
    ):
        key, split, name = row["lesson"], row["split"], row["task"]
        if not key:
            continue
        task = groups[split][name]
        combined = revision.predict(
            [(p["input"], p["output"]) for p in task["train"]], [p["input"] for p in task["test"]]
        )
        record = {k: v for k, v in combined.items() if k in apprentice.RULES}
        _require(
            {k: str(v) for k, v in second._score(row, combined, task).items()} == revisions[key],
            "revision results changed",
        )
        targets = [tuple(map(tuple, p["output"])) for p in task["test"]]
        actual = first._score(split, name, key, record, targets)
        _require({k: str(v) for k, v in actual.items()} == row, "teaching results changed")
        answers = record[key]["answers"]
        cards.append(
            dict(
                label=key,
                **texts[key],
                split=split,
                name=name,
                status=row["assigned_status"],
                automatic=bool(actual["first"]),
                control=bool(actual["control"]),
                demo={k: task["train"][0][k] for k in ("input", "output")},
                tests=[
                    dict(
                        input=p["input"],
                        output=p["output"],
                        prediction=answers[i][1] if answers else None,
                        revised=next((grid for _, grid in apprentice.ranked(combined, i)), None),
                    )
                    for i, p in enumerate(task["test"])
                ],
            )
        )
    _require(len(cards) == 30, "missing cards")
    return render(cards, license_bytes.decode("utf-8"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("training", "evaluation", "arc2", "license"):
        p.add_argument("--" + name, required=True, type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path)
    mode.add_argument("--out", type=Path)
    args = p.parse_args()
    try:
        page = build(args.training, args.evaluation, args.arc2, args.license)
        if args.check:
            _require(_read(args.check, 1 << 20).replace(b"\r\n", b"\n") == page, "explorer changed")
        else:
            with args.out.open("xb") as fp:
                fp.write(page)
    except (OSError, ValueError, csv.Error) as err:
        p.error(str(err))
    print("verified" if args.check else "generated", _digest(page))


if __name__ == "__main__":
    main()
