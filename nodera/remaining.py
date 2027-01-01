"""Compare the complete evaluation remainder to human bounds on identical questions."""

import re
from collections import Counter, defaultdict
from pathlib import Path

from .academy import require
from .attempt_bounds import _rows
from .blindfold import _condition
from .comparison import _published
from .learning_audit import _response

PLAN = "9fa096f5184b39b18f0304260f87b0050a705e8a"
PRIOR = "55641becc68a52ec2dca2d4c9b254efb8a680c32e2380b80c1ef9bf116dc4857"
ARCHIVE = "acf3b380cc09e7e9c9665f9bc24c251c3b8232899d62504702cc12b301b5dfeb"


def summarize(rows, prior, bounds):
    selected = [r for r in prior if r["split"] == "evaluation" and r["group"] == "other"]
    require(len({r["task"] for r in selected}) == len(selected) == len(rows) == 54)
    visits = defaultdict(list)
    for r in bounds:
        if r["split"] == "evaluation":
            visits[r["task"]].append(r)
    expanded = []
    statuses = Counter()
    correct = solved = 0
    for i, (row, baseline) in enumerate(zip(rows, selected, strict=True)):
        require(row["task"] == baseline["task"] and str(row["inputs"]) == baseline["inputs"])
        require(row["label"] == f"{i + 1:02}" and row["author"] == "abc"[i % 3])
        require(set(baseline["ranks"].split("|")) != {"1"})
        require(re.fullmatch("[0-9a-f]{64}", row["predictions_sha256"]))
        clean = {k: int(v) if k in ("inputs", "first", "fit", "covered") else v for k, v in row.items()}
        solved += _response(clean)
        statuses[row["status"]] += 1
        matches = sorted(visits[row["task"]], key=lambda r: int(r["index"]))
        for j, (entry, hit) in enumerate(zip(matches, row["hits"].split("|"), strict=True)):
            require(entry["index"] == str(j))
            correct += int(hit)
            expanded.append(
                dict(
                    task=entry["task"],
                    program=hit,
                    **{k: int(entry[k]) for k in ("visits", "empty", "lower", "upper")},
                )
            )
    primary = _condition(expanded, False)
    sensitivity = _condition(expanded, True)
    require(primary["matched"] == 50)
    passed = (
        solved >= 27
        and primary["comparison"] == "above"
        and sensitivity["matched"] >= 45
        and sensitivity["comparison"] == "above"
    )
    return dict(
        criterion_met=passed,
        tasks=len(rows),
        inputs=len(expanded),
        solved=solved,
        hits=correct,
        statuses=dict(sorted(statuses.items())),
        all_visits=primary,
        submitted=sensitivity,
    )


def verify(root):
    root = Path(root)
    primary = _published(root, "remaining")
    prior = _published(root, "inheritance")
    bounds = _published(root, "bounds")
    require(primary["protocol_commit"] == PLAN)
    require(primary["prior_trials_sha256"] == prior["trials_sha256"] == PRIOR)
    require(primary["bounds_sha256"] == bounds["trials_sha256"] == ARCHIVE)
    result = summarize(
        _rows(root, "remaining", primary), _rows(root, "inheritance", prior), _rows(root, "bounds", bounds)
    )
    require(all(primary[k] == v for k, v in result.items()), "mismatched comparison")
    return result
