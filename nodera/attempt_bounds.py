"""First-submission bounds when an archive gives counts but no chronological answers."""

import csv
import io
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from .academy import require
from .comparison import _published, _read


def _mean(values):
    return sum(values, Fraction()) / len(values)


def compare(rows, program, submitted=False):
    """Average inside each query then across queries and finally tasks, all with equal weights."""
    groups = defaultdict(list)
    for r in rows:
        if r[program] != "":
            groups[r["task"]].append(r)
    missing = partial = visits = inputs = 0
    scores = []
    for group in groups.values():
        block = []
        for r in group:
            n = r["visits"] - (r["empty"] if submitted else 0)
            if n:
                block.append((Fraction(r["lower"], n), Fraction(r["upper"], n), Fraction(int(r[program])), n))
        if len(block) != len(group):
            if block:
                partial += 1
            else:
                missing += 1
            continue
        visits += sum(v[3] for v in block)
        inputs += len(block)
        scores.append(tuple(_mean([v[i] for v in block]) for i in range(3)))
    result = dict(
        eligible=len(groups),
        matched=len(scores),
        missing=missing,
        partial=partial,
        queries=inputs,
        attempts=visits,
        lower=None,
        upper=None,
        first=None,
        comparison=None,
    )
    if scores:
        lo, hi, first = (_mean([t[i] for t in scores]) for i in range(3))
        result.update(
            lower=str(lo),
            upper=str(hi),
            first=str(first),
            comparison="above" if first > hi else "below" if first < lo else "unresolved",
        )
    return result


def summarize(rows):
    summary = {}
    for sample, drop in (("all_visits", False), ("submitted", True)):
        summary[sample] = {
            name: {
                s: compare([r for r in rows if r["split"] == s], name, drop)
                for s in ("training", "evaluation")
            }
            for name in ("fixed", "adaptive")
        }
    summary["criterion_met"] = all(
        v["comparison"] == "above" for v in summary["all_visits"]["fixed"].values()
    )
    return summary


def _rows(root, name, report):
    return list(
        csv.DictReader(io.StringIO(_read(root / name / "trials.csv", report["trials_sha256"])), strict=True)
    )


def verify(root):
    root = Path(root)
    report = _published(root, "bounds")
    rows = _rows(root, "bounds", report)
    reference = {}
    for name in ("generalization", "workshop"):
        source = _published(root, name)
        require(report[name + "_sha256"] == source["trials_sha256"])
        for item in _rows(root, name, source):
            if name == "generalization":
                if item["cohort"] != "other":
                    continue
                for i, k in enumerate(item["ranks"].split("|")):
                    reference[item["split"], item["task"], str(i)] = [str(int(k == "1")), ""]
            else:
                for i, hit in enumerate(item["hits"].split("|")):
                    reference[item["split"], item["task"], str(i)][1] = hit
    require(len(rows) == len(reference) == 350)
    for r in rows:
        key = (r["split"], r["task"], r["index"])
        require(reference.pop(key, None) == [r["fixed"], r["adaptive"]], "unmatched prediction")
        for col in ("visits", "empty", "lower", "upper"):
            r[col] = int(r[col])
        require(0 <= r["empty"] <= r["visits"] and 0 <= r["lower"] <= r["upper"] <= r["visits"] - r["empty"])
    calculated = summarize(rows)
    require(all(report[k] == v for k, v in calculated.items()), "wrong bounds or coverage")
    return dict(
        rows=len(rows), **calculated, scope="Grouped attempt counts. Submission order was not recorded."
    )
