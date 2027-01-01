"""Audit the registered ARC comparisons from public aggregates, without answers or participant rows."""

import csv
import hashlib
import io
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

from .academy import require
from .comparison import _published, _read, _recount

_PRIOR = "task participants human_first human_three machine_first machine_three proposals predictions_sha256"
_PEOPLE = (
    "split task participants human_hits answered machine_hit partnership_hits corrections regressions "
    "plurality_hit plurality_with_program_hit"
)
_SCORES = ("proposed", "coverage", "first", "first_input0", "three", "three_input0")
_PROGRAMS = [f"{method}_{field}" for method in ("base", "extended") for field in _SCORES]
_TARGETED = ("tiled_shadow", "border_motifs", "detour_", "overlap_")
_REPAIRS = ("310f3251.json", "79fb03f4.json", "8719f442.json", "a8610ef7.json")
_TEXT = {
    "split": r"training|evaluation",
    "task": r"[a-f0-9]{8}\.json",
    "predictions_sha256": r"[a-f0-9]{64}",
    "rule": r"[a-z0-9_/-]{0,128}",
}


def _rows(root, name, summary, header):
    raw = _read(root / name / "trials.csv", summary["trials_sha256"])
    reader = csv.reader(io.StringIO(raw), strict=True)
    require(next(reader, None) == header, "unexpected trial columns")
    result = []
    for fields in reader:
        require(len(fields) == len(header), "incomplete trial")
        row = {}
        for key, value in zip(header, fields, strict=True):
            require(re.fullmatch(_TEXT.get(key, r"0|[1-9][0-9]{0,3}"), value), "invalid trial value")
            row[key] = value if key in _TEXT else int(value)
        result.append(row)
    return result


def _match(published, observed):
    """Compare only fields identifiable from the anonymized task table."""
    for key, value in observed.items():
        require(key in published and type(published[key]) is type(value), "missing or mistyped aggregate")
        if isinstance(value, dict):
            if key == "added_by_rule":
                require(published[key].keys() == value.keys(), "unexpected rule attribution")
            _match(published[key], value)
        else:
            require(published[key] == value, "recount disagrees with published aggregate")


def _validate_choice(r):
    n, h, m = r["participants"], r["human_hits"], r["machine_hit"]
    voted, answered = r["plurality_hit"], r["answered"]
    require(0 <= h <= n and n > 0 and 0 <= m <= answered <= 1)
    require(int(2 * h > n) <= voted <= int(h > 0), "impossible plurality")
    selected = n * m if answered else h
    require(r["partnership_hits"] == selected, "override mismatch")
    require(r["corrections"] == max(0, selected - h) and r["regressions"] == max(0, h - selected))
    require(r["plurality_with_program_hit"] == (m if answered else voted))


def _rates(rows, exact=False):
    n = len(rows)
    result = dict(tasks=n, pairs=sum(r["participants"] for r in rows))
    if not rows:
        return dict(result, human_rate=None, machine_rate=None, partnership_rate=None, gain=None)
    rates = {
        k + "_rate": sum(Fraction(r[k + "_hits"], r["participants"]) for r in rows) / n
        for k in ("human", "partnership")
    }
    rates["machine_rate"] = Fraction(sum(r["machine_hit"] for r in rows), n)
    rates["gain"] = rates["partnership_rate"] - rates["human_rate"]
    for key, value in rates.items():
        result[key] = float(value)
        if exact:
            result[key + "_exact"] = str(value)
    return result


def _partnership(rows, *, primary=False):
    result = _rates(rows, exact=True)
    answered = [r for r in rows if r["answered"]]
    silent = [r for r in rows if not r["answered"]]
    solved = sum(r["machine_hit"] for r in rows)
    result.update(
        answered=len(answered),
        abstained=len(silent),
        machine_solved=solved,
        machine_misses=len(rows) - solved,
        wrong_proposals=len(answered) - solved,
        covered_tasks=_rates(answered),
        abstained_tasks=_rates(silent),
    )
    for key in ("human", "partnership"):
        result[key + "_misses"] = result["pairs"] - sum(r[key + "_hits"] for r in rows)
    for key in ("corrections", "regressions"):
        result[key] = sum(r[key] for r in rows)
        result[key + "_rate"] = float(sum(Fraction(r[key], r["participants"]) for r in rows) / len(rows))
    votes = [(r["plurality_hit"], r["plurality_with_program_hit"]) for r in rows]
    h, p = sum(a for a, b in votes), sum(b for a, b in votes)
    result["plurality"] = dict(
        human_solved=h,
        partnership_solved=p,
        human_rate=h / len(rows),
        partnership_rate=p / len(rows),
        gain=(p - h) / len(rows),
        corrections=sum(a < b for a, b in votes),
        regressions=sum(a > b for a, b in votes),
    )
    if primary:
        result["criterion_met"] = Fraction(result["gain_exact"]) >= Fraction(1, 100) and Fraction(
            result["partnership_rate_exact"]
        ) > Fraction(result["machine_rate_exact"])
    return result


def _validate_program(r, paired):
    n = r["inputs"]
    first_old, first_new = paired["answered"], int(bool(r["rule"]))
    require(r["base_first_input0"] == paired["machine_hit"], "first answer changed between studies")
    require(first_new >= first_old)
    # Proposed counts inputs, not guesses. A rule name refers only to the first input.
    for key, first_answer in (("base_", first_old), ("extended_", first_new)):
        proposed, coverage, one, one0, three, three0 = (r[key + k] for k in _SCORES)
        require(first_answer <= proposed <= first_answer + n - 1 and coverage == int(proposed == n))
        require(0 <= one <= three <= coverage and one <= one0 <= three0 <= first_answer and three <= three0)
        if n == 1:
            require((one, three) == (one0, three0), "single-input mismatch")
    delta = r["extended_proposed"] - r["base_proposed"]
    require(delta >= first_new - first_old, "a prior proposal was displaced")
    for key in _SCORES[2:]:
        old, new = r["base_" + key], r["extended_" + key]
        if key.endswith("_input0"):
            require(old == new if first_old else old <= new, "nonempty answer replaced")
        else:
            require(old <= new and (delta or old == new), "incompatible all-input result")
    # A digest is independently reconstructible only for an empty answer sequence.
    empty = hashlib.sha256(("[" + ",".join(["[]"] * n) + "]").encode()).hexdigest()
    require((r["predictions_sha256"] == empty) == (r["extended_proposed"] == 0))


def _synthesis(rows):
    hits = Counter(r["rule"] for r in rows if r["extended_first"] > r["base_first"])
    counts = {k: sum(r[k] for r in rows) for k in ("inputs", *_PROGRAMS)}
    return dict(
        tasks=len(rows),
        **counts,
        added_by_rule=dict(sorted(hits.items())),
        added_targeted=sum(v for k, v in hits.items() if k.startswith(_TARGETED)),
        losses=sum(r["base_first"] > r["extended_first"] for r in rows),
    )


def _blocks(rows):
    return {
        "training": {"first_half": rows[:200], "second_half": rows[200:400], "overall": rows[:400]},
        "evaluation": {"overall": rows[400:]},
    }


def _audit(people, programs, prior):
    require(len(people) == len(programs) == 800 and len(prior) == 400)
    require([r["split"] for r in people] == ["training"] * 400 + ["evaluation"] * 400)
    require(len({r["task"] for r in people}) == 800, "duplicate or overlapping tasks")
    for start, histogram in ((0, {1: 386, 2: 12, 3: 2}), (400, {1: 381, 2: 19})):
        group = programs[start : start + 400]
        require([r["task"] for r in group] == sorted(r["task"] for r in group), "task order changed")
        require(Counter(r["inputs"] for r in group) == histogram, "input coverage changed")
    for p, r in zip(people, programs, strict=True):
        require((p["split"], p["task"]) == (r["split"], r["task"]), "unmatched task")
        _validate_choice(p)
        _validate_program(r, p)

    recovery = []
    no_proposal = hashlib.sha256(b"[]").hexdigest()
    oracle = 0
    for p, r, old in zip(people[400:], programs[400:], prior, strict=True):
        require(p["task"] == old["task"] and p["participants"] == old["participants"])
        require((old["predictions_sha256"] == no_proposal) == (old["proposals"] == 0))
        require(p["human_hits"] == old["human_first"] and p["answered"] == int(old["proposals"] > 0))
        require(
            (r["base_first_input0"], r["base_three_input0"]) == (old["machine_first"], old["machine_three"])
        )
        if not old["human_three"] and not old["machine_three"]:
            recovery.append(
                dict(
                    task=r["task"],
                    participants=p["participants"],
                    first=r["extended_first_input0"],
                    three=r["extended_three_input0"],
                    rule=r["rule"],
                )
            )
        oracle += bool(old["human_three"] or r["extended_three_input0"])
    require(tuple(r["task"] for r in recovery) == _REPAIRS, "the recovery set changed")
    joint = {
        s: {k: _partnership(b, primary=k != "overall") for k, b in blocks.items()}
        for s, blocks in _blocks(people).items()
    }
    extended = {s: {k: _synthesis(b) for k, b in blocks.items()} for s, blocks in _blocks(programs).items()}
    extended["evaluation"].update(
        other=_synthesis([r for r in programs[400:] if r["task"] not in _REPAIRS]), oracle_three_input0=oracle
    )
    halves = ("first_half", "second_half")
    joint["criterion_met"] = all(joint["training"][k]["criterion_met"] for k in halves)
    extended.update(
        recovery=recovery,
        criterion_met=all(r["first"] for r in recovery),
        transfer_met=all(
            b["extended_first"] > b["base_first"] and not b["losses"]
            for b in (extended["training"][k] for k in halves)
        ),
    )
    return joint, extended


def verify(root):
    """Recount task-level evidence and compare with the three digest-pinned publications."""
    root = Path(root)
    try:
        old, people, programs = (_published(root, k) for k in ("induction", "partnership", "synthesis"))
        require(old["trials_sha256"] == programs["prior_trials_sha256"])
        require(people["human_sha256"] == old["human_sha256"])
        require(
            people["solver_sha256"] == old["solver_sha256"] == programs["sources_sha256"]["nodera.induction"]
        )
        require(old["arc_manifest_sha256"] == people["evaluation_manifest_sha256"])
        for key in ("arc_commit", "training_manifest_sha256", "evaluation_manifest_sha256"):
            require(people[key] == programs[key], "inconsistent study inputs")
        prior = _rows(root, "induction", old, _PRIOR.split())
        _recount(prior, old)
        person_rows = _rows(root, "partnership", people, _PEOPLE.split())
        program_rows = _rows(
            root, "synthesis", programs, ["split", "task", "inputs", "rule", *_PROGRAMS, "predictions_sha256"]
        )
        joint, extended = _audit(person_rows, program_rows, prior)
        changes = {}
        for split, n in (("training", 4736), ("evaluation", 4101)):
            # A proposal count is the number of inputs answered, regardless of list length.
            block = extended[split]["overall"]
            first_answers = sum(bool(r["rule"]) for r in program_rows if r["split"] == split)
            changes[split] = dict(
                added_answered_inputs=block["extended_proposed"] - block["base_proposed"],
                added_answered_input0=first_answers - joint[split]["overall"]["answered"],
                added_full_tasks=block["extended_first"] - block["base_first"],
                added_first_input_hits=block["extended_first_input0"] - block["base_first_input0"],
            )
            require(joint[split]["overall"]["pairs"] == people[split]["observed_pairs"] == n)
        _match(people, joint)
        _match(programs, extended)
    except (KeyError, TypeError, IndexError, csv.Error) as exc:
        raise ValueError("invalid public evidence") from exc
    return dict(
        partnership_met=joint["criterion_met"],
        recovery_met=extended["criterion_met"],
        transfer_met=extended["transfer_met"],
        general_superiority_established=False,
        partnership=joint,
        synthesis=extended,
        proposal_changes=changes,
        scope="Task aggregates only. Participant subgroups, grids and nonempty predictions require source replay. The retrospective union uses the answer key.",
    )
