"""Recount the two generations of programs and a separate human study without original decisions."""

import csv
import io
from collections import Counter
from pathlib import Path

from . import teaming_audit
from .academy import require
from .comparison import _published, _read

SPLITS = ("training", "evaluation")


def _load(root, name):
    report = _published(root, name)
    raw = _read(root / name / "trials.csv", report["trials_sha256"])
    rows = list(csv.DictReader(io.StringIO(raw), strict=True))
    require(len(rows) == len({r["task"] for r in rows}) == 314, "expected 314 unique tasks")
    require(sum(int(r["inputs"]) for r in rows) == 387)
    require([r["split"] for r in rows] == ["training"] * 212 + ["evaluation"] * 102)
    for row in rows:
        ranks = list(map(int, row["ranks"].split("|")))
        chosen = row["first_rules"].split("|")
        require(len(ranks) == len(chosen) == int(row["inputs"]) > 0)
        require(all(0 <= v <= 3 and (not v or key != "-") for v, key in zip(ranks, chosen, strict=True)))
        require(int(row["covered"]) == int("-" not in chosen))
        require(int(row["first"]) == int(all(v == 1 for v in ranks)))
        require(int(row["three"]) == int(all(ranks)))
    return report, rows


def _block(rows, published):
    require(published["tasks"] == len(rows) > 0)
    for key, value in published.items():
        if key != "tasks":
            require(sum(int(r[key]) for r in rows) == value, "inconsistent " + key)
    return published


def _first(rows, report):
    selected = [r for r in rows if r["lesson"]]
    require(sorted(r["lesson"] for r in selected) == [f"{i:02}" for i in range(1, 31)])
    for r in selected:
        n = int(r["lesson"])
        require(r["teacher"] == "abc"[(n - 1) % 3] and r["split"] == SPLITS[(n - 1) % 2])
        require(r["rotated_lesson"] == f"{(n + 1) % 30 + 1:02}")
        require(int(r["demo_fit"]) == int(not r["assigned_status"].startswith("demo_")))
        for status, key in (("assigned_status", "taught"), ("rotated_status", "control")):
            require(int(r[key]) == int(r[status] == "solved"))
    require(Counter(r["assigned_status"] for r in selected) == report["assigned_outcomes"])
    for group in "abc":
        _block([r for r in selected if r["teacher"] == group], report["teachers"][group])
    for split in SPLITS:
        for cohort in ("selected", "other"):
            group = [r for r in rows if r["split"] == split and bool(r["lesson"]) == (cohort == "selected")]
            _block(group, report[split][cohort])
    passed = all(report[s]["selected"]["taught"] >= 3 for s in SPLITS)
    transfer = all(report[s]["other"]["first"] >= 1 for s in SPLITS)
    require(passed is report["criterion_met"] and transfer is report["transfer_met"])
    return dict(
        criterion_met=passed,
        transfer_met=transfer,
        rows=len(rows),
        taught=sum(int(r["taught"]) for r in selected),
        control=sum(int(r["control"]) for r in selected),
        other=sum(report[s]["other"]["first"] for s in SPLITS),
    )


def _second(rows, report, earlier):
    for r, before in zip(rows, earlier, strict=True):
        require(all(r[k] == before[k] for k in ("task", "lesson", "inputs", "split")))
        require(r["previous"] == before["first"])
        require(
            r["cohort"] == ("retained" if int(before["first"]) else "missed" if before["lesson"] else "other")
        )
    for key, delta in (("gained", 1), ("lost", -1)):
        require(report[key] == [r["task"] for r in rows if int(r["first"]) - int(r["previous"]) == delta])
    for s in SPLITS:
        _block([r for r in rows if r["split"] == s and r["cohort"] == "other"], report["other"][s])
    for key in ("retained", "missed"):
        _block([r for r in rows if r["cohort"] == key], report[key])
    passed = report["retained"]["first"] == 25 and report["missed"]["first"] >= 3
    transfer = all(report["other"][s]["first"] >= 1 for s in SPLITS)
    require(passed is report["criterion_met"] and transfer is report["transfer_met"])
    return dict(
        criterion_met=passed,
        transfer_met=transfer,
        rows=len(rows),
        repaired=report["missed"]["first"],
        retained=report["retained"]["first"],
        other=sum(report["other"][s]["first"] for s in SPLITS),
    )


def verify(root):
    root = Path(root)
    original, rows = _load(root, "apprentice")
    followup, revisions = _load(root, "revision")
    require(followup["prior_trials_sha256"] == original["trials_sha256"])
    return dict(
        apprentice=_first(rows, original),
        revision=_second(revisions, followup, rows),
        teaming=teaming_audit.verify(root),
        scope="Published tables only. No solver or participant replay.",
    )
