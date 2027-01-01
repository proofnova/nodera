"""Recount the study from anonymous, per-file held-out prediction statuses."""

import csv
import io
import json
import re
from collections import Counter
from pathlib import Path

from .academy import require
from .comparison import _published, _read

PLAN = "228dd0960f031e7a3dc6fc760d05cdab7e96e0cc"
SOURCE = "13c8deb68a873635879c9a69bc78caebd340f646"
MANIFEST = "b24c971e68da2dbee603076b9752caf4381b4a6f2fffaf1523e193c0757af848"
SIZES = {2: 21, 3: 41, 4: 21, 5: 6, 6: 4, 7: 6, 16: 1}
COLUMNS = ("task", "inputs", "elementary", "full", "predictions_sha256")
SCOPE = (
    "Leave one distinct input out within each public text task. Folds overlap. "
    "This measures finite example reconstruction, not author intent or general intelligence."
)


def metadata(commit, digest):
    require(re.fullmatch("[0-9a-f]{40}", commit), "expected the 40-character program commit")
    require(re.fullmatch("[0-9a-f]{64}", digest), "expected a fixed program digest")
    return dict(
        protocol_commit=PLAN,
        programs_commit=commit,
        program_sha256=digest,
        source_commit=SOURCE,
        source_manifest_sha256=MANIFEST,
        raw_examples=362,
        duplicate_examples=1,
        scope=SCOPE,
    )


def _block(group):
    def counts(index):
        statuses = [pair[index] for pair in group]
        return dict(
            solved=sum(all(s == "hit" for s in row) for row in statuses),
            hits=sum(row.count("hit") for row in statuses),
            abstentions=sum(row.count("abstain") for row in statuses),
        )

    elementary, full = counts(0), counts(1)
    return dict(
        tasks=len(group),
        inputs=sum(len(old) for old, _ in group),
        elementary=elementary,
        full=full,
        gained=full["solved"] - elementary["solved"],
        lost_inputs=sum(
            a == "hit" and b != "hit" for old, new in group for a, b in zip(old, new, strict=True)
        ),
    )


def summarize(rows):
    folds = []
    for i, row in enumerate(rows, 1):
        require(tuple(row) == COLUMNS and all(type(v) is str for v in row.values()))
        require(row["task"] == str(i) and re.fullmatch("[0-9a-f]{64}", row["predictions_sha256"]))
        old, new = row["elementary"].split("|"), row["full"].split("|")
        require(row["inputs"] == str(len(old)) == str(len(new)))
        require(set(old + new) <= {"hit", "miss", "abstain"})
        require(
            all(a == "abstain" or a == b for a, b in zip(old, new, strict=True)),
            "the full mode must keep every elementary proposal",
        )
        folds.append((old, new))
    require(Counter(len(old) for old, _ in folds) == SIZES, "unexpected fold counts")
    primary = _block([pair for pair in folds if len(pair[0]) >= 3])
    one_demo = _block([pair for pair in folds if len(pair[0]) == 2])
    passed = primary["full"]["solved"] >= 20 and primary["gained"] >= 3 and primary["lost_inputs"] == 0
    return dict(criterion_met=passed, total=_block(folds), primary=primary, one_demo=one_demo)


def verify(root):
    """Verify published checksums and scores. Replaying the solver needs the separate source files."""
    root = Path(root)
    report = _published(root, "strings")
    raw = _read(root / "strings" / "trials.csv", report["trials_sha256"])
    rows = csv.DictReader(io.StringIO(raw), strict=True)
    require(rows.fieldnames == list(COLUMNS))
    result = summarize(rows)
    expected = dict(
        **metadata(report["programs_commit"], report["program_sha256"]),
        **result,
        trials_sha256=report["trials_sha256"],
    )
    require(json.dumps(expected, sort_keys=True) == json.dumps(report, sort_keys=True), "inconsistent study")
    return result
