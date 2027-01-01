"""Independently recount the four public task tables without running a solver or loading private records."""

import csv
import hashlib
import io
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

from .academy import require
from .comparison import _published, _read
from .joint import _match

_SPLITS = ("training", "evaluation")
_DUPLICATES = dict(training="40853293.json", evaluation="070dd51e.json")
_POLICIES = ("original", "forced", "council")
_FAMILIES = dict(shadow="tiled_shadow", border="border_motifs", overlap="overlap_", detour="detour_")
_OUTCOMES = dict(first=(1,), later=(2, 3), wrong=(0,), abstain=(0,), error=(0,), timeout=(0,))
_COUNCIL = (
    "split task participants plurality_votes human_hits plurality_hit action base_answered base_hit "
    "extended_answered extended_hit original_hits original_corrections original_losses original_plurality_hit "
    "forced_hits forced_corrections forced_losses forced_plurality_hit council_hits council_corrections "
    "council_losses council_plurality_hit"
)
_NOVEL = (
    "family number case_sha256 predictions_sha256 status_1 rank_1 rule_1 base_1 status_2 rank_2 rule_2 base_2 "
    "base_first base_three extended_first extended_three rule_gain both_target"
)
_UNSEEN = (
    "split task inputs base_coverage base_first base_three extended_coverage extended_first extended_three "
    "targeted_gain other_gain rules predictions_sha256"
)
_TEXT = dict(
    split="training|evaluation",
    cohort="inspected|remaining",
    task=r"[0-9a-f]{8}\.json",
    family="|".join(_FAMILIES),
    action="abstained|protected|override",
    rules=r"[a-z0-9_|/-]{1,1024}",
    status_1="|".join(_OUTCOMES),
    status_2="|".join(_OUTCOMES),
    rule_1=r"[a-z0-9_/-]{0,128}",
    rule_2=r"[a-z0-9_/-]{0,128}",
    case_sha256=r"[a-f0-9]{64}",
    predictions_sha256=r"[a-f0-9]{64}",
)


def _load(root, name, columns):
    report = _published(root, name)
    text = _read(root / name / "trials.csv", report["trials_sha256"])
    reader = csv.reader(io.StringIO(text), strict=True)
    header = columns.split()
    require(next(reader, None) == header, "unexpected columns")
    rows = []
    for fields in reader:
        row = {}
        for key, value in zip(header, fields, strict=True):
            require(re.fullmatch(_TEXT.get(key, r"0|[1-9][0-9]{0,3}"), value), "invalid trial value")
            row[key] = value if key in _TEXT else int(value)
        rows.append(row)
    return report, rows


def _ordered(rows, training, evaluation):
    require([r["split"] for r in rows] == ["training"] * training + ["evaluation"] * evaluation)
    names = [r["task"] for r in rows]
    require(
        len(names) == len(set(names)) and names == sorted(names[:training]) + sorted(names[training:]),
        "duplicate or reordered tasks",
    )


def _decision(r):
    n, v, h, p = (r[k] for k in ("participants", "plurality_votes", "human_hits", "plurality_hit"))
    require(0 < v <= n and 0 <= h <= v and p in (0, 1))
    require((not p or h == v) and (2 * v <= n or p == int(h == v)), "inconsistent plurality")
    for k in ("base", "extended"):
        require(0 <= r[k + "_hit"] <= r[k + "_answered"] <= 1)
    if r["base_answered"]:
        require(r["extended_answered"] and r["base_hit"] == r["extended_hit"])
    action = "abstained" if not r["extended_answered"] else "protected" if 2 * v > n else "override"
    require(r["action"] == action, "incorrect strict-majority decision")
    for policy, use, hit in (
        ("original", r["base_answered"], r["base_hit"]),
        ("forced", r["extended_answered"], r["extended_hit"]),
        ("council", action == "override", r["extended_hit"]),
    ):
        new = n * hit if use else h
        require(r[policy + "_hits"] == new and r[policy + "_plurality_hit"] == (hit if use else p))
        require(r[policy + "_corrections"] == max(new - h, 0) and r[policy + "_losses"] == max(h - new, 0))


def _council_block(rows, decide):
    def total(key):
        return sum(r[key] for r in rows)

    def rate(key):
        return sum(Fraction(r[key], r["participants"]) for r in rows) / len(rows)

    human = rate("human_hits")
    b = dict(
        tasks=len(rows),
        pairs=total("participants"),
        human_hits=total("human_hits"),
        human_rate=float(human),
        human_rate_exact=str(human),
        plurality_solved=total("plurality_hit"),
        majority_tasks=sum(2 * r["plurality_votes"] > r["participants"] for r in rows),
    )
    for action in ("protected", "override", "abstained"):
        b[action + "_tasks"] = sum(r["action"] == action for r in rows)
    for k in ("base", "extended"):
        b[k + "_answered"] = total(k + "_answered")
        b[k + "_solved"] = total(k + "_hit")
    for method in _POLICIES:
        value = rate(method + "_hits")
        won = total(method + "_plurality_hit")
        delta = [r[method + "_plurality_hit"] - r["plurality_hit"] for r in rows]
        b[method] = dict(
            hits=total(method + "_hits"),
            rate=float(value),
            rate_exact=str(value),
            gain=float(value - human),
            gain_exact=str(value - human),
            corrections=total(method + "_corrections"),
            losses=total(method + "_losses"),
            plurality_solved=won,
            plurality_gain=won - b["plurality_solved"],
            plurality_corrections=delta.count(1),
            plurality_losses=delta.count(-1),
        )
    if decide:
        old, new = b["original"], b["council"]
        b["personal_met"] = Fraction(new["gain_exact"]) > 0 and new["losses"] < old["losses"]
        b["plurality_met"] = new["plurality_gain"] >= 1 and new["plurality_losses"] <= old["plurality_losses"]
        b["criterion_met"] = b["personal_met"] and b["plurality_met"]
    return b


def _council(rows):
    _ordered(rows, 400, 400)
    for row in rows:
        _decision(row)
    result = {"sensitivity": {"excluded": _DUPLICATES}}
    for split, pairs in zip(_SPLITS, (4736, 4101), strict=True):
        group = [r for r in rows if r["split"] == split]
        filtered = [r for r in group if r["task"] != _DUPLICATES[split]]
        require(len(filtered) == 399 and sum(r["participants"] for r in group) == pairs)
        result[split] = dict(
            overall=_council_block(group, True),
            without_duplicate=_council_block(filtered, True),
            first_half=_council_block(group[:200], False),
            second_half=_council_block(group[200:], False),
        )
    for source, dest in (("overall", result), ("without_duplicate", result["sensitivity"])):
        for field in ("personal_met", "plurality_met", "criterion_met"):
            dest[field] = all(result[s][source][field] for s in _SPLITS)
    return result


def _novel_case(row):
    expected = _FAMILIES[row["family"]]
    status = [row["status_1"], row["status_2"]]
    targeted = []
    for i, outcome in enumerate(status, 1):
        rule, base = row[f"rule_{i}"], row[f"base_{i}"]
        require(row[f"rank_{i}"] in _OUTCOMES[outcome], "outcome and rank differ")
        require(0 <= base <= int(bool(rule)) and bool(rule) == (outcome in ("first", "later", "wrong")))
        matches = rule.startswith(expected) if expected.endswith("_") else rule == expected
        targeted.append(not base and outcome == "first" and matches)
    both_base = row["base_1"] and row["base_2"]
    first = status.count("first") == 2
    three = all(s in ("first", "later") for s in status)
    counts = dict(
        base_first=int(both_base and first),
        base_three=int(both_base and three),
        extended_first=int(first),
        extended_three=int(three),
        rule_gain=int(first and any(targeted)),
        both_target=int(all(targeted)),
    )
    _match(row, counts)
    return counts


def _novel(rows):
    require([(r["family"], r["number"]) for r in rows] == [(f, i) for f in _FAMILIES for i in range(1, 101)])
    families = {}
    for name in _FAMILIES:
        group = [r for r in rows if r["family"] == name]
        counts, outcomes = Counter(), Counter()
        for row in group:
            counts.update(_novel_case(row))
            outcomes.update((row["status_1"], row["status_2"]))
        hits = counts["extended_first"]
        families[name] = dict(
            tasks=len(group),
            inputs=sum(outcomes.values()),
            **counts,
            first_misses=len(group) - hits,
            query_outcomes={s: outcomes[s] for s in _OUTCOMES},
            criterion_met=hits >= 90,
        )
    return dict(
        tasks=len(rows),
        inputs=2 * len(rows),
        distinct_task_digests=len({r["case_sha256"] for r in rows}),
        families=families,
        criterion_met=all(b["criterion_met"] for b in families.values()),
    )


def _unseen(rows):
    _ordered(rows, 233, 114)
    result = {}
    for split, n in zip(_SPLITS, (274, 161), strict=True):
        group = [r for r in rows if r["split"] == split]
        totals = Counter()
        for r in group:
            rules = r["rules"].split("|")
            require(r["inputs"] == len(rules) and all(rules))
            require(r["extended_coverage"] == int("-" not in rules))
            if set(rules) == {"-"}:
                empty = ("[" + ",".join(["[]"] * len(rules)) + "]").encode()
                require(r["predictions_sha256"] == hashlib.sha256(empty).hexdigest())
            for k in ("base", "extended"):
                require(0 <= r[k + "_first"] <= r[k + "_three"] <= r[k + "_coverage"] <= 1)
            require(r["base_coverage"] <= r["extended_coverage"] and r["base_three"] <= r["extended_three"])
            gain = r["extended_first"] - r["base_first"]
            require(r["targeted_gain"] + r["other_gain"] == gain)
            require(not r["targeted_gain"] or any(v.startswith(tuple(_FAMILIES.values())) for v in rules))
            totals.update({k: v for k, v in r.items() if type(v) is int})
        require(totals["inputs"] == n)
        losses = sum(r["base_first"] > r["extended_first"] for r in group)
        result[split] = dict(
            tasks=len(group),
            **totals,
            losses=losses,
            criterion_met=totals["targeted_gain"] >= 1 and not losses,
        )
    result["criterion_met"] = all(result[s]["criterion_met"] for s in _SPLITS)
    return result


def verify(root):
    """Check both file pins per experiment and independently derive decisions from CSV rows."""
    root = Path(root)
    result = {"general_superiority_established": False}
    try:
        for name, header, recount in (
            ("council", _COUNCIL, _council),
            ("novel", _NOVEL, _novel),
            ("unseen", _UNSEEN, _unseen),
        ):
            publication, rows = _load(root, name, header)
            summary = recount(rows)
            _match(publication, summary)
            result[name + "_met"] = summary["criterion_met"]
            result[name] = summary
    except (KeyError, TypeError, IndexError, csv.Error) as exc:
        raise ValueError("invalid public evidence") from exc
    result["scope"] = (
        "Task aggregates only. Replaying source inputs is required to verify grids, votes and exclusions."
    )
    return result


_REPERTOIRE = (
    "split task inputs base_coverage base_first base_three extended_coverage extended_first extended_three "
    "rules predictions_sha256 cohort"
)


def _repair_block(rows):
    totals = Counter()
    for row in rows:
        totals.update({k: v for k, v in row.items() if type(v) is int})
    losses = sum(r["base_first"] > r["extended_first"] for r in rows)
    return dict(
        tasks=len(rows),
        **totals,
        losses=losses,
        improved=not losses and totals["extended_first"] > totals["base_first"],
    )


def verify_all(root):
    """Link each repaired task to the exact negative result that preceded it."""
    root = Path(root)
    result = verify(root)
    prior, old = _load(root, "unseen", _UNSEEN)
    report, rows = _load(root, "repertoire", _REPERTOIRE)
    require(report["prior_trials_sha256"] == prior["trials_sha256"])
    _ordered(rows, 233, 114)
    for r, before in zip(rows, old, strict=True):
        require(all(r[key] == before[key] for key in ("task", "split", "inputs")))
        for k in ("first", "three", "coverage"):
            require(before["extended_" + k] == r["base_" + k] <= r["extended_" + k] <= 1)
        require(r["extended_first"] <= r["extended_three"] <= r["extended_coverage"])
        rules = r["rules"].split("|")
        require(len(rules) == r["inputs"] and all(rules))
        require(r["extended_coverage"] == int("-" not in rules))
        if r["rules"] == before["rules"] and set(rules) == {"-"}:
            require(r["predictions_sha256"] == before["predictions_sha256"])
    summary = {}
    for split, n in zip(_SPLITS, (21, 12), strict=True):
        block = [r for r in rows if r["split"] == split]
        summary[split] = {"overall": _repair_block(block)}
        for label in ("inspected", "remaining"):
            summary[split][label] = _repair_block([r for r in block if r["cohort"] == label])
        require(summary[split]["inspected"]["tasks"] == n)
    summary["criterion_met"] = all(summary[s]["inspected"]["improved"] for s in _SPLITS)
    summary["transfer_met"] = all(summary[s]["remaining"]["improved"] for s in _SPLITS)
    _match(report, summary)
    return dict(
        result,
        live_pilot=dict(status="awaiting_verified_sessions", criterion_met=None),
        repertoire=summary,
        repair_met=summary["criterion_met"],
        transfer_met=summary["transfer_met"],
    )
