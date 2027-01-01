"""Align the original ARC-AGI-2 human session counts with both frozen prediction tables."""

import argparse
import csv
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import attempt_bounds
from tools import study_generalization as fixed
from tools import workshop_packets as src
from tools.study_induction import _digest, _read, _require

PLAN = "5137f3d2dba64cc7dc1d1990585b907da3a5a629"
SOURCE = "83ef59f157465abdc6f858233ec796bdc485f676"
SHA = "d13f1a05580285a04f6bba4dafefdc4fd81a45014c134f6625d1ab625d7deea5"
FIXED = "e53e9424ab4de2570db4d76e883936c462399c76a1fc32adb09acce822907480"
WORKSHOP = "09366b6bc8adb3fbf0517a8744a0583afed5b50ec78816a982a0e16380470805"


def _counts(raw):
    observed = defaultdict(lambda: dict(visits=0, empty=0, lower=0, upper=0))
    seen = set()
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True):
        split = {"Public Train": "training", "Public Eval": "evaluation"}[row["task_set"]]
        i = int(row["test_index"])
        key = (split, row["task_ID"] + ".json", i)
        identity = (*key, row["session_ID"])
        _require(i >= 0 and row["session_ID"] and identity not in seen, "missing or repeated key")
        seen.add(identity)
        n, c = int(row["submissions"]), int(row["correct_submissions"])
        _require(0 <= c <= n, "inconsistent submission counts")
        stats = observed[key]
        stats["visits"] += 1
        stats["empty"] += int(n == 0)
        stats["lower"] += int(n > 0 and n == c)
        stats["upper"] += int(c > 0)
    return observed, len(seen)


def generate(path):
    raw = _read(path, 1 << 20)
    _require(_digest(raw) == SHA, "attempt file changed")
    counts, n = _counts(raw)
    _require(n == 4681, "archive size changed")
    adaptive = {r["task"]: r["hits"].split("|") for r in src.table("workshop", WORKSHOP)}
    rows = []
    for item in src.table("generalization", FIXED):
        if item["cohort"] != "other":
            continue
        s, name = item["split"], item["task"]
        for idx, k in enumerate(item["ranks"].split("|")):
            rows.append(
                dict(
                    split=s,
                    task=name,
                    index=idx,
                    fixed=str(int(k == "1")),
                    adaptive=adaptive[name][idx] if name in adaptive else "",
                    **counts[s, name, idx],
                )
            )
    summary = attempt_bounds.summarize(rows)
    primary = summary["all_visits"]
    _require(
        len(rows) == 350
        and [primary[p][s]["matched"] for p in ("fixed", "adaptive") for s in ("training", "evaluation")]
        == [72, 83, 0, 9],
        "matched sample changed",
    )
    return fixed.publish(
        rows,
        dict(
            protocol_commit=PLAN,
            source_commit=SOURCE,
            source_sha256=SHA,
            generalization_sha256=FIXED,
            workshop_sha256=WORKSHOP,
            source_rows=n,
            **summary,
            scope="Equal-weight query means within tasks, then equal-weight complete tasks. Bounds from unknown submission order. No live NODERA observations.",
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempts", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--check", type=Path)
    args = parser.parse_args()
    try:
        files = generate(args.attempts)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                _require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (args.out / name).open("xb") as fp:
                    fp.write(raw)
    except (OSError, ValueError, KeyError, csv.Error):
        parser.error("could not verify the pinned archive and reports")
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                criterion_met=json.loads(files["summary.json"])["criterion_met"],
            )
        )
    )


if __name__ == "__main__":
    main()
