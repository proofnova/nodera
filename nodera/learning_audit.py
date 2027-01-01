"""Recount the published learning trials without running solvers or loading puzzles."""

import csv
import hashlib
import io
import re
from pathlib import Path

from .academy import require
from .comparison import _published, _read

PLAN = "ace82445aad5dbebdec9f6de62e46ff5f18f215a"
SPLITS = {"training": 197, "evaluation": 87}
LEARNERS = ("panels", "motifs", "objects", "cells")
TEXT = {
    "split",
    "task",
    "lesson",
    "cohort",
    "first_rules",
    "ranks",
    "predictions_sha256",
    "author",
    "label",
    "status",
    "hits",
    "responses",
}


def _rows(root, name, report):
    raw = _read(root / name / "trials.csv", report["trials_sha256"])
    rows = []
    for row in csv.DictReader(io.StringIO(raw), strict=True):
        require(re.fullmatch(r"[0-9a-f]{64}", row["predictions_sha256"]))
        if name in {"blindfold", "paired"}:
            row["split"] = "evaluation"
        require(row["split"] in SPLITS and re.fullmatch(r"[0-9a-f]{8}\.json", row["task"]))
        rows.append({k: v if k in TEXT else int(v) for k, v in row.items()})
    require(len({r["task"] for r in rows}) == len(rows))
    return rows


def _counts(rows, expected):
    require(rows)
    counts = {"tasks": len(rows)}
    for key in rows[0]:
        if key not in TEXT:
            counts[key] = sum(r[key] for r in rows)
    require(counts == expected, "published group totals disagree with trials")
    return counts


def _ranks(row):
    ranks = row["ranks"].split("|")
    rules = row["first_rules"].split("|")
    require(len(rules) == len(ranks) == row["inputs"] > 0)
    for rank, rule in zip(ranks, rules, strict=True):
        require(rank in {"0", "1", "2", "3"} and rule and (rank == "0" or rule != "-"))
    require(row["covered"] == ("-" not in rules))
    require(row["first"] == all(rank == "1" for rank in ranks))
    require(row["three"] == ("0" not in ranks))
    return rules


def _generalization(previous, rows, report):
    require(len(previous) == len(rows) == 314 and sum(r["inputs"] for r in rows) == 387)
    for old, row in zip(previous, rows, strict=True):
        require(all(row[k] == old[k] for k in ("split", "task", "inputs")))
        classroom = old["cohort"] != "other"
        require(row["cohort"] == ("classroom" if classroom else "other"))
        prior_rules, rules = _ranks(old), _ranks(row)
        require(row["previous_first"] == old["first"] == classroom)
        require(row["previous_three"] == old["three"])
        for prior, rule in zip(prior_rules, rules, strict=True):
            if prior != "-":
                require(rule == (prior if "/" in prior else "lesson/" + prior))
        require(0 <= row["consensus"] <= row["answered"] == len(rules) - rules.count("-"))
        require(row["errors"] == sum(row[k + "_errors"] for k in LEARNERS))
        for name in LEARNERS:
            covered = row[name + "_covered"]
            require(0 <= row[name + "_first"] <= row[name + "_three"] <= covered <= row["covered"])
            require(0 <= row[name + "_errors"] <= row["inputs"] * (1 - covered))
            require(not classroom or not (covered or row[name + "_errors"]))

    retained = _counts([r for r in rows if r["cohort"] == "classroom"], report["classroom"])
    require(retained["tasks"] == 30)
    other = {}
    require(report["other"].keys() == SPLITS.keys())
    for split, size in SPLITS.items():
        group = [r for r in rows if r["split"] == split and r["cohort"] == "other"]
        require(len(group) == size)
        other[split] = _counts(group, report["other"][split])
    gained = [r["task"] for r in rows if r["first"] > r["previous_first"]]
    lost = [r["task"] for r in rows if r["first"] < r["previous_first"]]
    require(gained == report["gained"] and lost == report["lost"])
    passed = retained["first"] == 30 and all(group["first"] >= 1 for group in other.values())
    require(report["criterion_met"] is passed)
    return dict(
        rows=len(rows),
        inputs=sum(r["inputs"] for r in rows),
        retained=retained["first"],
        gained=gained,
        lost=lost,
        other=other,
        criterion_met=passed,
    )


def _sample(rows):
    """Draw without replacement from the revision cohort in registered label order."""
    sample = []
    for split, size in SPLITS.items():
        eligible = [r for r in rows if r["split"] == split and r["cohort"] == "other"]

        require(len({r["task"] for r in eligible}) == len(eligible) == size)

        def key(row, split=split):
            seed = f"{PLAN}/{split}/{row['task']}".encode("ascii")
            return hashlib.sha256(seed).digest(), row["task"]

        sample.append(sorted(eligible, key=key)[:9])
    return [row for pair in zip(*sample, strict=True) for row in pair]


def _response(row):
    hits = row["hits"].split("|")
    require(len(hits) == row["inputs"] > 0 and set(hits) <= {"0", "1"})
    failures = {"error", "abstain", "invalid"}
    if row["responses"] == "-":
        require(row["fit"] == row["covered"] == 0 and "1" not in hits)
        require(row["status"] in {"demo_" + k for k in failures | {"wrong"}})
    else:
        replies = row["responses"].split("|")
        require(row["fit"] == 1 and len(replies) == len(hits) and set(replies) <= failures | {"grid"})
        require(row["covered"] == all(reply == "grid" for reply in replies))
        status = "solved"
        for hit, reply in zip(hits, replies, strict=True):
            require(hit == "0" or reply == "grid")
            if hit == "0" and status == "solved":
                status = "query_" + ("wrong" if reply == "grid" else reply)
        require(row["status"] == status)
    solved = "0" not in hits
    return solved


def _workshop_result(row):
    solved = _response(row)
    fixed = row["fixed"]
    require(row["first"] == solved and row["won"] == (solved > fixed))
    require(row["lost"] == (solved < fixed) and row["tied"] == (solved == fixed))


def _workshop(fixed, rows, report):
    require(len(rows) == 18 and set(report["authors"]) == set("abc"))
    for i, (baseline, row) in enumerate(zip(_sample(fixed), rows, strict=True)):
        require(row["label"] == f"{i + 1:02}" and row["author"] == "abc"[i % 3])
        require(all(row[k] == baseline[k] for k in ("split", "task", "inputs")))
        require(row["fixed"] == baseline["first"])
        _workshop_result(row)
    groups = {s: _counts([r for r in rows if r["split"] == s], report[s]) for s in SPLITS}
    authors = {k: _counts([r for r in rows if r["author"] == k], report["authors"][k]) for k in "abc"}
    passed = all(group["first"] >= 3 for group in groups.values())
    require(report["criterion_met"] is passed)
    totals = {k: sum(r[k] for r in rows) for k in ("inputs", "won", "lost", "tied")}
    return dict(rows=len(rows), **totals, **groups, authors=authors, criterion_met=passed)


def verify(root: Path):
    """Verify pinned files, declared decisions and their independent task-level recounts."""
    from . import attempt_bounds, blindfold, paired

    root = Path(root)
    prior = _published(root, "revision")
    fixed = _published(root, "generalization")
    workshop = _published(root, "workshop")
    require(fixed["protocol_commit"] == workshop["protocol_commit"] == PLAN)
    require(fixed["prior_trials_sha256"] == prior["trials_sha256"])
    require(workshop["prior_trials_sha256"] == fixed["trials_sha256"])
    previous = _rows(root, "revision", prior)
    rows = _rows(root, "generalization", fixed)
    for name in ("blindfold", "paired"):
        for row in _rows(root, name, _published(root, name)):
            _response(row)
    return dict(
        generalization=_generalization(previous, rows, fixed),
        workshop=_workshop(rows, _rows(root, "workshop", workshop), workshop),
        bounds=attempt_bounds.verify(root),
        blindfold=blindfold.verify(root),
        paired=paired.verify(root),
    )
