"""Rebuild the prior cohort and draw the two registered samples without reading pictures for selection."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import study_revision as prior
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PLAN = "ace82445aad5dbebdec9f6de62e46ff5f18f215a"
TRIALS = "d647acff9c78eb4fc49a5b72c2348ef20fa494200886429ef0d82cf599385403"


def table(name, digest):
    raw = _read(ROOT / "reports" / name / "trials.csv", 1 << 20).replace(b"\r\n", b"\n")
    _require(_digest(raw) == digest, "previous trial table changed")
    return list(csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True))


def cohort(training, evaluation, arc2):
    rows = table("revision", TRIALS)
    earlier = table("apprentice", prior.PRIOR)
    groups = prior.first.src.sources(training, evaluation, arc2)
    prior.first._verify(groups)
    for name, sha in prior.PINS.items():
        _require(_digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == sha, "revision code changed")
    _require(_digest(prior.packet(groups, earlier)) == prior.PACKET, "prior packet changed")
    _require(
        [(s, n) for s, group in groups.items() for n in group] == [(r["split"], r["task"]) for r in rows],
        "changed population",
    )
    return rows, earlier, groups


def assignment(rows):
    ranked = []
    for split, count in (("training", 197), ("evaluation", 87)):
        names = [r["task"] for r in rows if r["split"] == split and r["cohort"] == "other"]
        _require(len(set(names)) == len(names) == count, "wrong other cohort")

        def key(name, split=split):
            return _digest(f"{PLAN}/{split}/{name}".encode("ascii")), name

        ranked.append(sorted(names, key=key)[:9])
    return {
        f"{i * 2 + j + 1:02}": n
        for i, pair in enumerate(zip(*ranked, strict=True))
        for j, n in enumerate(pair)
    }


def packets(rows, groups):
    chosen = assignment(rows)
    data = {k: {} for k in "abc"}
    for i, (label, name) in enumerate(chosen.items()):
        t = groups[("training", "evaluation")[i % 2]][name]
        data["abc"[i % 3]][label] = dict(
            train=[{k: p[k] for k in ("input", "output")} for p in t["train"]],
            queries=[q["input"] for q in t["test"]],
        )
    return {k: (json.dumps(block, separators=(",", ":")) + "\n").encode("ascii") for k, block in data.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("training", "evaluation", "arc2", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    a = p.parse_args()
    rows, _, groups = cohort(a.training, a.evaluation, a.arc2)
    a.out.mkdir(parents=True, mode=0o700, exist_ok=False)
    for k, raw in packets(rows, groups).items():
        with (a.out / (k + ".json")).open("xb") as fp:
            fp.write(raw)
        print(k, len(raw), _digest(raw))


if __name__ == "__main__":
    main()
