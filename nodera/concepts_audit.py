"""Recount new ConceptARC tasks separately from the previously scored ARC-AGI-2 tasks."""

import csv
import hashlib
import io
import re
from collections import Counter
from pathlib import Path

from .academy import require
from .comparison import _published, _read

PLAN = "228dd0960f031e7a3dc6fc760d05cdab7e96e0cc"
SOURCE = "0e67da6af879e4bad3d7cd3c196e8d551b445725"
MANIFEST = "450550a4c18782eb14c466b2a005756739ca721b986315fe4050ed9a9f21babf"
PRIOR = "55641becc68a52ec2dca2d4c9b254efb8a680c32e2380b80c1ef9bf116dc4857"
COLUMNS = (
    "split",
    "group",
    "task",
    "file_sha256",
    "prompt_sha256",
    "demos",
    "inputs",
    "prior_counts",
    "counts",
    "prior_ranks",
    "ranks",
    "prior_rules",
    "first_rules",
    "prior_predictions_sha256",
    "predictions_sha256",
)


def check_manifest(files):
    require(len(files) == 160 and list(files) == sorted(files), "missing or unordered concept tasks")
    raw = "".join(f"{sha}  {name}\n" for name, sha in files.items()).encode("ascii")
    require(hashlib.sha256(raw).hexdigest() == MANIFEST, "ConceptARC manifest mismatch")


def _rows(root, name, digest):
    reader = csv.DictReader(io.StringIO(_read(root / name / "trials.csv", digest)), strict=True)
    if name == "concepts":
        require(tuple(reader.fieldnames or ()) == COLUMNS, "invalid concept columns")
    return list(reader)


def prior_rows(root):
    return _rows(Path(root), "inheritance", PRIOR)


def _answers(row):
    require(tuple(row) == COLUMNS and all(v is not None for v in row.values()), "invalid concept row")
    for field in ("prompt_sha256", "prior_predictions_sha256", "predictions_sha256"):
        require(re.fullmatch("[a-f0-9]{64}", row[field]), "invalid prediction or prompt digest")
    n = int(row["inputs"])
    require(1 <= int(row["demos"]) <= 10 and n > 0)
    vectors = [row[k].split("|") for k in COLUMNS[7:13]]
    require(all(len(v) == n for v in vectors), "missing input result")
    for a, b, old, now, original, label in zip(*vectors, strict=True):
        for count, rank, rule in ((a, old, original), (b, now, label)):
            require(count in ("0", "1", "2", "3") and rank in ("0", "1", "2", "3") and rank <= count)
            require(rule and (rule == "-") == (count == "0"), "wrong abstention")
        if a != "0":
            require((a, old, original) == (b, now, label), "inherited answer displaced")
        elif b != "0":
            require(label.startswith(("structure/", "spatial/")), "unattributed new answer")
        yield old, now, original, label


def _block(rows):
    result = dict(
        tasks=len(rows),
        inputs=0,
        prior=0,
        solved=0,
        gained=0,
        lost=0,
        prior_hits=0,
        hits=0,
        gained_inputs=0,
        lost_inputs=0,
        prior_answered=0,
        answered=0,
        prior_covered=0,
        covered=0,
        top_three=0,
        structure_gains=0,
        spatial_gains=0,
        mixed_gains=0,
        structure_hits=0,
        spatial_hits=0,
    )
    for row in rows:
        answers = list(_answers(row))
        before = all(old == "1" for old, *_ in answers)
        after = all(now == "1" for _, now, _, _ in answers)
        result["prior"] += before
        result["solved"] += after
        result["gained"] += after and not before
        result["lost"] += before and not after
        result["top_three"] += all(now != "0" for _, now, _, _ in answers)
        result["prior_covered"] += all(rule != "-" for _, _, rule, _ in answers)
        result["covered"] += all(rule != "-" for _, _, _, rule in answers)
        used = set()
        for old, now, original, label in answers:
            result["inputs"] += 1
            result["prior_hits"] += old == "1"
            result["hits"] += now == "1"
            result["gained_inputs"] += now == "1" and old != "1"
            result["lost_inputs"] += old == "1" and now != "1"
            result["prior_answered"] += original != "-"
            result["answered"] += label != "-"
            if original == "-" and now == "1":
                source = label.split("/")[0]
                used.add(source)
                result[source + "_hits"] += 1
        if after and not before:
            source = "mixed" if len(used) > 1 else next(iter(used))
            result[source + "_gains"] += 1
    return result


def summarize(rows, prior):
    require(len(rows) == 474 and len(prior) == 314, "incomplete cohorts")
    fresh, repeated = rows[:160], rows[160:]
    require(len({r["prompt_sha256"] for r in rows}) == len(rows), "duplicate prompt")
    check_manifest({r["task"]: r["file_sha256"] for r in fresh})
    for r in fresh:
        require(r["split"] == "concepts" and r["group"] == r["task"].split("/")[0] and int(r["inputs"]) == 3)
    groups = Counter(r["group"] for r in fresh)
    require(len(groups) == 16 and set(groups.values()) == {10}, "missing concept group")
    require(
        Counter(int(r["demos"]) for r in fresh) == {1: 1, 2: 75, 3: 61, 4: 22, 5: 1},
        "unexpected demonstration counts",
    )
    for row, ref in zip(repeated, prior, strict=True):
        require(
            row["file_sha256"] == "-"
            and all(str(row[k]) == ref[k] for k in ("split", "group", "task", "inputs"))
        )
        require(
            row["prior_ranks"] == ref["ranks"]
            and row["prior_rules"] == ref["first_rules"]
            and row["prior_predictions_sha256"] == ref["predictions_sha256"],
            "earlier predictions changed",
        )
    total = _block(fresh)
    families = {name: _block([r for r in fresh if r["group"] == name]) for name in groups}
    gained_groups = [name for name, data in families.items() if data["gained"]]
    previous = _block(repeated)
    require((previous["inputs"], previous["prior"]) == (387, 79), "inconsistent previous scores")
    held = {
        s: _block([r for r in repeated if r["split"] == s and r["group"] == "other"])
        for s in ("training", "evaluation")
    }
    require([v["tasks"] for v in held.values()] == [188, 54])
    return dict(
        criterion_met=total["gained"] >= 3 and len(gained_groups) >= 2 and not total["lost_inputs"],
        transfer_met=all(v["gained"] > 0 for v in held.values()) and not previous["lost_inputs"],
        total=total,
        gained_groups=gained_groups,
        groups=families,
        repeated=previous,
        unworked=held,
    )


def verify(root):
    root = Path(root)
    report = _published(root, "concepts")
    require(report["protocol_commit"] == PLAN and report["corpus_commit"] == SOURCE)
    require(report["manifest_sha256"] == MANIFEST and report["prior_trials_sha256"] == PRIOR)
    require(re.fullmatch("[a-f0-9]{40}", report["programs_commit"]))
    rows = _rows(root, "concepts", report["trials_sha256"])
    result = summarize(rows, prior_rows(root))
    require(all(report[k] == v for k, v in result.items()), "inconsistent concept results")
    return result
