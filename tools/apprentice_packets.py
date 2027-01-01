"""Build demonstration-only teaching packets, with no query or filename in a packet."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import study_repertoire as earlier
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PRIOR = "f26cc04a3f261384a9e43a0c2cbf28ef903d064ce7dd35cbdd9a34c5444ddf66"
PACKETS = ("a", "b", "c")


def sources(training, evaluation, arc2):
    earlier._prior()
    raw = _read(ROOT / "reports/repertoire/trials.csv", 1 << 20).replace(b"\r\n", b"\n")
    _require(_digest(raw) == PRIOR, "previous task table changed")
    rows = list(csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True))
    source = earlier.external
    old = source._training(training) | source.arc._tasks(evaluation)
    groups, _ = source._eligible(old, {s: source._load(arc2 / s, s) for s in source.EXPECTED})
    _require(
        list((s, n) for s, g in groups.items() for n in g) == [(r["split"], r["task"]) for r in rows],
        "eligible set changed",
    )
    selected = {s: {} for s in groups}
    for row in rows:
        if row["cohort"] == "remaining":
            _require(row["extended_first"] == row["extended_three"] == "0", "baseline changed")
            s, n = row["split"], row["task"]
            selected[s][n] = groups[s][n]
    _require([len(selected[k]) for k in ("training", "evaluation")] == [212, 102], "cohort changed")
    return selected


def assignment(groups):
    def cells(item):
        name, task = item
        return sum(len(row) for p in task["train"] for key in ("input", "output") for row in p[key]), name

    ranked = [sorted(groups[s].items(), key=cells)[:15] for s in ("training", "evaluation")]
    return {
        f"{2 * i + j + 1:02}": name
        for i, pair in enumerate(zip(*ranked, strict=True))
        for j, (name, _) in enumerate(pair)
    }


def packets(groups):
    mapping = assignment(groups)
    all_tasks = groups["training"] | groups["evaluation"]
    result = {k: {} for k in PACKETS}
    for i, (label, name) in enumerate(mapping.items()):
        result[PACKETS[i % 3]][label] = [
            {k: p[k] for k in ("input", "output")} for p in all_tasks[name]["train"]
        ]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("training", "evaluation", "arc2", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    parts = packets(sources(args.training, args.evaluation, args.arc2))
    args.out.mkdir(parents=True, exist_ok=False, mode=0o700)
    for name, items in parts.items():
        raw = (json.dumps(items, separators=(",", ":")) + "\n").encode("ascii")
        (args.out / (name + ".json")).write_bytes(raw)
        print(name, len(items), _digest(raw))


if __name__ == "__main__":
    main()
