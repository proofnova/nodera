"""Score one targeted correction pass while retaining the original predictions."""

import re
from pathlib import Path

from .academy import require
from .attempt_bounds import _rows
from .comparison import _published
from .learning_audit import _response

PLAN = "06da15ea65f3f84247cdb516bb4021edaa05ec0c"
PRIOR = "60631504065e5544fdd7181319689137fc0a40d081f6ada387830bc9f1e68ec0"
TARGETS = ("30", "32", "37", "52")


def summarize(rows, prior):
    require(len(rows) == len(prior) == 54)
    require(tuple(r["label"] for r in prior if r["first"] == "0") == TARGETS)
    gained = []
    lost = []
    inputs = hits = retained = solved = 0
    for now, then in zip(rows, prior, strict=True):
        require(all(str(now[k]) == then[k] for k in ("task", "author", "inputs", "label")))
        require(re.fullmatch("[a-f0-9]{64}", now["predictions_sha256"]))
        if then["label"] not in TARGETS:
            require({k: str(v) for k, v in now.items()} == then, "an untargeted prediction changed")
        record = {k: int(v) if k in ("fit", "first", "inputs", "covered") else v for k, v in now.items()}
        complete = _response(record)
        solved += complete
        if complete:
            if then["first"] == "0":
                gained.append(now["label"])
            else:
                retained += 1
        for i, (a, b) in enumerate(zip(then["hits"].split("|"), now["hits"].split("|"), strict=True)):
            inputs += 1
            hits += int(b)
            if a == "1" and b == "0":
                lost.append(dict(label=then["label"], index=i))
    require(inputs == 73)
    return dict(
        criterion_met=len(gained) >= 3 and retained == 50 and not lost,
        all_repaired=len(gained) == 4,
        solved=solved,
        retained=retained,
        gained=gained,
        lost_inputs=lost,
        hits=hits,
        inputs=inputs,
        tasks=len(rows),
    )


def verify(root):
    root = Path(root)
    before = _published(root, "remaining")
    after = _published(root, "reconsider")
    require(
        after["protocol_commit"] == PLAN and after["prior_trials_sha256"] == before["trials_sha256"] == PRIOR
    )
    result = summarize(_rows(root, "reconsider", after), _rows(root, "remaining", before))
    require(all(after[k] == v for k, v in result.items()), "changed correction")
    return result
