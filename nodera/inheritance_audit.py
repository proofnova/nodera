"""Recount inherited solutions separately from new-task transfer and fresh examples."""

import csv
import io
import re
from pathlib import Path

from .academy import require
from .comparison import _published, _read

FAMILIES = ("hinges", "frames", "slides", "points")
PRIOR = {
    "generalization": "e53e9424ab4de2570db4d76e883936c462399c76a1fc32adb09acce822907480",
    "workshop": "09366b6bc8adb3fbf0517a8744a0583afed5b50ec78816a982a0e16380470805",
    "paired": "1e89f9dcf70d51dee16ec7b47bc77d746a37a20af0ed470ccdd4a27642489c25",
}


def _table(root, name, sha):
    return list(csv.DictReader(io.StringIO(_read(root / name / "trials.csv", sha)), strict=True))


def populations(root):
    earlier = {name: _table(root, name, sha) for name, sha in PRIOR.items()}
    authored = {}
    for name, size in (("workshop", 18), ("paired", 24)):
        group = earlier[name]
        require(len(group) == size)
        for r in group:
            require(r["task"] not in authored)
            authored[r["task"]] = "repair" if r["first"] == "0" else name
    fixed = earlier["generalization"]
    require(len(set(r["task"] for r in fixed)) == len(fixed) == 314)
    for r in fixed:
        r["group"] = "classroom" if r["cohort"] == "classroom" else authored.get(r["task"], "other")
    return fixed


def _scores(row):
    size = int(row["inputs"])
    first = row["ranks"].split("|")
    old = row["prior_ranks"].split("|")
    labels = row["first_rules"].split("|")
    require(len(first) == len(old) == len(labels) == size > 0)
    require(set(first + old) <= {"0", "1", "2", "3"})
    require(all(label and (label != "-" or hit == "0") for label, hit in zip(labels, first, strict=True)))
    require(re.fullmatch("[a-f0-9]{64}", row["predictions_sha256"]))
    return first, old


def _block(group):
    totals = dict(
        tasks=len(group),
        inputs=0,
        hits=0,
        prior_hits=0,
        prior=0,
        solved=0,
        top_three=0,
        gained=0,
        lost=0,
        unchanged=0,
        errors=0,
        invalid=0,
        abstentions=0,
    )
    for row in group:
        first, old = _scores(row)
        complete, before = set(first) == {"1"}, set(old) == {"1"}
        totals["inputs"] += len(first)
        totals["hits"] += first.count("1")
        totals["prior_hits"] += old.count("1")
        totals["prior"] += before
        totals["solved"] += complete
        totals["top_three"] += "0" not in first
        totals["gained" if complete > before else "lost" if complete < before else "unchanged"] += 1
        totals["abstentions"] += row["first_rules"].split("|").count("-")
        for k in ("errors", "invalid"):
            value = int(row[k])
            require(value >= 0)
            totals[k] += value
    return totals


def inherited(rows, prior):
    for r, ref in zip(rows, prior, strict=True):
        require(all(str(r[k]) == ref[k] for k in ("task", "inputs", "split", "group")))
        require(r["prior_ranks"] == ref["ranks"])
    total = _block(rows)
    require((total["tasks"], total["inputs"], total["prior"]) == (314, 387, 38))
    stages = {
        k: _block([r for r in rows if r["group"] == k]) for k in ("classroom", "workshop", "paired", "repair")
    }
    require([v["tasks"] for v in stages.values()] == [30, 18, 23, 1])

    def split(unworked):
        return {
            s: _block(
                [
                    r
                    for r in rows
                    if r["split"] == s and (r["group"] == "other" if unworked else r["group"] != "classroom")
                ]
            )
            for s in ("training", "evaluation")
        }

    held = split(True)
    require([v["tasks"] for v in held.values()] == [188, 54])
    reuse = total["lost"] == 0 and all(
        stages[k]["solved"] == stages[k]["tasks"] for k in ("workshop", "paired")
    )
    transfer = all(v["gained"] > 0 and not v["lost"] for v in held.values())
    return dict(
        criterion_met=reuse,
        transfer_met=transfer,
        total=total,
        stages=stages,
        unworked=held,
        other=split(False),
    )


def fresh(rows):
    require(len(rows) == 128)
    seen = set()
    for i, r in enumerate(rows):
        require((r["family"], int(r["index"]), int(r["inputs"])) == (FAMILIES[i // 32], i % 32, 2))
        hashes = r["inputs_sha256"].split("|")
        require(len(hashes) == 5 and all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes))
        seen.update(hashes)
        if r["family"] == "hinges":
            require(r["original_hits"] in {"0|1", "1|0", "1|1", "0|0"})
        else:
            require(r["original_hits"] == "-")
    require(len(seen) == 640, "duplicate synthetic input")
    families = {k: _block([r for r in rows if r["family"] == k]) for k in FAMILIES}
    passed = all(v["solved"] >= 30 and v["gained"] > v["lost"] and not v["lost"] for v in families.values())
    original = [r["original_hits"] for r in rows if r["family"] == "hinges"]
    return dict(
        criterion_met=passed,
        distinct_inputs=len(seen),
        families=families,
        total=_block(rows),
        original_hinge_hits=sum(s.count("1") for s in original),
        original_hinge_solved=original.count("1|1"),
    )


def verify(root):
    root = Path(root)
    results = {}
    for name in ("inheritance", "skills"):
        published = _published(root, name)
        rows = _table(root, name, published["trials_sha256"])
        if name == "inheritance":
            require(published["previous"] == PRIOR)
            stats = inherited(rows, populations(root))
        else:
            stats = fresh(rows)
        require(all(published[k] == v for k, v in stats.items()), "inconsistent study summary")
        results[name] = stats
    return results
