"""Give each author its own 18 anonymous problems, demonstrations and unanswered inputs only."""

import json
from pathlib import Path

from tools import workshop_packets as src
from tools.study_induction import _require

PRIOR = "55641becc68a52ec2dca2d4c9b254efb8a680c32e2380b80c1ef9bf116dc4857"


def names():
    selected = [
        r["task"]
        for r in src.table("inheritance", PRIOR)
        if r["split"] == "evaluation" and r["group"] == "other"
    ]
    _require(len(set(selected)) == len(selected) == 54, "changed selection")
    return {f"{i:02}": n for i, n in enumerate(selected, 1)}


def packets(tasks):
    parts = {a: {} for a in "abc"}
    for i, (label, name) in enumerate(names().items()):
        t = tasks[name]
        parts["abc"[i % 3]][label] = dict(
            train=[{k: p[k] for k in ("input", "output")} for p in t["train"]],
            queries=[q["input"] for q in t["test"]],
        )
    return {k: (json.dumps(v, separators=(",", ":")) + "\n").encode("ascii") for k, v in parts.items()}


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    for name in ("training", "evaluation", "arc2", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    tasks = src.cohort(args.training, args.evaluation, args.arc2)[2]["evaluation"]
    data = packets(tasks)
    args.out.mkdir(mode=0o700, exist_ok=False)
    for author, raw in data.items():
        (args.out / (author + ".json")).write_bytes(raw)
