"""Cross-check the three public human comparisons and audit complementary ARC coverage."""

import csv
import hashlib
import io
import re
from fractions import Fraction
from pathlib import Path

from . import academy
from .academy import require

PRIMARY = ("alphabet", "panel", "induction")
PLAN = "7dad8df77a6d541f361df01dc25db2a0e12cf238"


def _read(path, digest):
    require(path.is_file() and not path.is_symlink(), "expected a published file")
    with path.open("rb") as stream:
        raw = stream.read(1_048_577)
    require(len(raw) <= 1_048_576)
    raw = raw.replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == digest, "published file changed")
    return raw.decode("utf-8")


def _published(root, name):
    (entry,) = [item for item in academy.findings()["items"] if item["id"] == name]
    data = academy.loads(_read(root / name / "summary.json", entry["evidence_sha256"]))
    require(data["criterion_met"] is entry["criterion_met"])
    require(data["protocol_commit"] == entry["protocol"].split("/blob/")[1].split("/")[0])
    return data


def _recount(rows, report):
    require(len(rows) == report["tasks"] == 400)
    names = [r["task"] for r in rows]
    require(names == sorted(set(names)) and all(re.fullmatch(r"[0-9a-f]{8}\.json", k) for k in names))
    for r in rows:
        require(5 <= r["participants"] <= 19)
        require(0 <= r["machine_first"] <= r["machine_three"] <= 1)
        require(0 <= r["human_first"] <= r["human_three"] <= r["participants"])
        require(r["machine_three"] <= r["proposals"] <= 3)
        require(not (r["machine_three"] > r["machine_first"] and r["proposals"] < 2))
    require(sum(r["participants"] for r in rows) == report["observed_pairs"] == 4101)
    counts = {}
    for horizon in ("first", "three"):
        stats = report[horizon]
        machine, human = "machine_" + horizon, "human_" + horizon
        solved = sum(r[machine] for r in rows)
        average = sum(Fraction(r[human], r["participants"]) for r in rows) / len(rows)
        gap = Fraction(solved, len(rows)) - average
        require(stats["machine_solved"] == solved and stats["machine_rate"] == solved / len(rows))
        require(stats["human_rate_exact"] == str(average) and stats["human_rate"] == float(average))
        require(stats["gap_exact"] == str(gap) and stats["gap"] == float(gap))
        if horizon == "first":
            require(report["criterion_met"] == (gap > 0))
        both = sum(r[machine] and r[human] > 0 for r in rows)
        human_only = sum(not r[machine] and r[human] > 0 for r in rows)
        require(human_only + both == stats["human_any_solved"])
        counts[horizon] = dict(
            both=both,
            human_only=human_only,
            machine_only=solved - both,
            neither=len(rows) - solved - human_only,
        )
    return counts


def inspect(root):
    """Only pinned summaries and the deidentified task table enter the offline view."""
    root = Path(root)
    studies = {k: _published(root, k) for k in PRIMARY}
    data = studies["induction"]
    raw = _read(root / "induction" / "trials.csv", data["trials_sha256"])
    tasks = []
    for row in csv.DictReader(io.StringIO(raw), strict=True):
        row.pop("predictions_sha256")
        tasks.append({key: value if key == "task" else int(value) for key, value in row.items()})
    counts = _recount(tasks, data)
    decisions = {k: v["criterion_met"] for k, v in studies.items()}
    summary = dict(
        comparison_plan=PLAN,
        decisions=decisions,
        all_three_pass=all(decisions.values()),
        general_superiority_established=False,
        scope="Different specialist procedures and public samples. No common intelligence score.",
        verification="Pinned summaries and ARC task aggregates. Use each source replay for the full comparison.",
        post_hoc_coverage=counts,
        no_grid_proposed=sum(r["proposals"] == 0 for r in tasks),
    )
    return dict(summary=summary, studies=studies, tasks=tasks)


def verify(root):
    return inspect(root)["summary"]
