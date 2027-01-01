"""Anonymized failure feedback with old guesses but no answer key."""

import json

from tools import study_remaining as first
from tools.study_induction import _require

PRIOR = "60631504065e5544fdd7181319689137fc0a40d081f6ada387830bc9f1e68ec0"
ASSIGN = {"30": "a", "32": "b", "37": "c", "52": "c"}


def packets(original, earlier):
    output = {a: {} for a in "abc"}
    _require({r["label"] for r in earlier if r["first"] == "0"} == set(ASSIGN), "unexpected failures")
    for r in earlier:
        key = r["label"]
        if key not in ASSIGN:
            continue
        author = r["author"]
        task = json.loads(original[author])[key]
        record = first._predict((author, key, task["train"], task["queries"]))
        _require(first.blind.base.digest(record) == r["predictions_sha256"], "previous predictions changed")
        output[ASSIGN[key]][key] = dict(
            **task,
            previous=[grid for _, grid in record["answers"]],
            correct=[v == "1" for v in r["hits"].split("|")],
        )
    return {k: (json.dumps(v, separators=(",", ":")) + "\n").encode() for k, v in output.items()}
