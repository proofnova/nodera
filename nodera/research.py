"""Preserve a testable proposal, paired observations and unsuccessful replications."""

import csv
import hashlib
import json
import math
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from . import academy, frontier
from .academy import clean, require

PROTOCOL = "a576ab4df71a917e58fa98929160cec151cff8d4"
COHORTS = (20001, 30001)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def paired(pairs, goal, comparisons=1):
    """Unweighted paired differences. Two-sided exact sign test, conditional on non-ties."""
    require(goal in ("higher", "lower") and 1 <= len(pairs) <= 512, "expected 1..512 paired measurements")
    require(type(comparisons) is int and 1 <= comparisons <= 1024)
    gains = [(Fraction(b) - Fraction(a)) * (1 if goal == "higher" else -1) for a, b in pairs]
    win, loss = sum(x > 0 for x in gains), sum(x < 0 for x in gains)
    n = win + loss
    tail = sum(math.comb(n, i) for i in range(min(win, loss) + 1))
    p = min(Fraction(1), Fraction(2 * tail, 2**n))
    mean = sum(gains) / len(gains)
    status = "inconclusive"
    if p <= Fraction(1, 20 * comparisons):
        if win > loss and mean > 0:
            status = "supports"
        elif loss > win and mean < 0:
            status = "opposes"
    return dict(
        pairs=len(pairs),
        improved=win,
        tied=len(pairs) - n,
        worse=loss,
        mean_gain=float(mean),
        sign_p=float(p),
        result=status,
    )


def make_plan(proposal, metric, goal, size, comparisons):
    require(type(proposal) is dict and proposal.keys() == {"status", "notebook", "sources", "shared_tags"})
    require(proposal == academy.review(proposal["notebook"], academy.validate(proposal["sources"])))
    require(goal in ("higher", "lower") and type(size) is int and 1 <= size <= 512)
    require(type(comparisons) is int and 1 <= comparisons <= 1024)
    return dict(proposal=proposal, metric=clean(metric, 120), goal=goal, pairs=size, comparisons=comparisons)


def register(proposal, metric, goal, size, comparisons=1):
    plan = make_plan(proposal, metric, goal, size, comparisons)
    return dict(schema_version=1, plan=plan, plan_id=digest(plan), studies=[])


def _batch(rows, plan, used):
    require(type(rows) is list and len(rows) == plan["pairs"], "number of observations differs from plan")
    pairs = []
    for row in rows:
        require(type(row) is dict and row.keys() == {"pair", "control", "candidate"})
        name = row["pair"]
        require(
            type(name) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,59}", name) and name not in used,
            "each pair needs a new opaque ID across all batches",
        )
        used.add(name)
        values = (row["control"], row["candidate"])
        require(
            all(type(v) is str and re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,8})?", v) for v in values),
            "expected decimal numbers with up to 12 integer and 8 fraction digits",
        )
        pairs.append(tuple(Decimal(v) for v in values))
    return dict(
        observations=rows, observations_id=digest(rows), **paired(pairs, plan["goal"], plan["comparisons"])
    )


def verify(record):
    require(type(record) is dict and record.keys() == {"schema_version", "plan", "plan_id", "studies"})
    plan = record["plan"]
    require(type(plan) is dict and plan.keys() == {"proposal", "metric", "goal", "pairs", "comparisons"})
    canonical = register(plan["proposal"], plan["metric"], plan["goal"], plan["pairs"], plan["comparisons"])
    used = set()
    require(type(record["studies"]) is list and len(record["studies"]) <= 32)
    for entry in record["studies"]:
        require(type(entry) is dict and "observations" in entry)
        canonical["studies"].append(_batch(entry["observations"], plan, used))
    require(digest(canonical) == digest(record), "changed plan, observations or reported statistics")
    return canonical


def record_evidence(record, csv_path):
    checked = verify(record)
    plan, studies = checked["plan"], checked["studies"]
    require(len(studies) < 32, "at most 32 studies in one history")
    path = Path(csv_path)
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 256 * 1024)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        require(reader.fieldnames == ["pair", "control", "candidate"], "expected pair,control,candidate")
        rows = list(reader)
    used = {r["pair"] for entry in studies for r in entry["observations"]}
    studies.append(_batch(rows, plan, used))
    return checked


def status(record):
    checked = verify(record)
    results = [s["result"] for s in checked["studies"]]
    if not results:
        label = "planned"
    elif len(results) == 1:
        label = results[0]
    elif set(results) == {"supports"}:
        label = "repeated_support"
    elif set(results) == {"opposes"}:
        label = "repeated_opposition"
    elif len(set(results)) > 1:
        label = "mixed"
    else:
        label = "inconclusive"
    return dict(
        plan_id=checked["plan_id"],
        outcome=label,
        threshold=0.05 / checked["plan"]["comparisons"],
        studies=[
            {k: v for k, v in s.items() if k not in ("observations", "observations_id")}
            for s in checked["studies"]
        ],
    )


def milestone(seed):
    """A prespecified, fixed-budget discovery task. A miss is still an observation."""
    cfg = dict(seed=seed, societies=4, budget=96, tapestry=None)
    rows = frontier.simulate(cfg, 12)["timeline"]
    require(len(rows) == 12 and rows[0]["shared"]["solved"] == rows[0]["isolated"]["solved"])
    result = dict(seed=seed)
    for arm in ("shared", "isolated"):
        require(all(r[arm]["probes"] == 384 and r["generation"] == g for g, r in enumerate(rows, 1)))
        first = next((r["generation"] for r in rows if r[arm]["solved"] >= 32), None)
        result[arm] = dict(
            first_hit=first, wait=12 if first is None else first - 1, solved=[r[arm]["solved"] for r in rows]
        )
    return result


def learning_cohort(start, observations):
    require([o["seed"] for o in observations] == list(range(start, start + 32)))
    pairs = [(o["isolated"]["wait"], o["shared"]["wait"]) for o in observations]
    return dict(
        first_seed=start,
        misses={
            arm: sum(o[arm]["first_hit"] is None for o in observations) for arm in ("shared", "isolated")
        },
        mean_wait={arm: sum(o[arm]["wait"] for o in observations) / 32 for arm in ("shared", "isolated")},
        comparison=paired(pairs, "lower"),
        observations=observations,
    )


def learning(jobs):
    from concurrent.futures import ProcessPoolExecutor

    require(type(jobs) is int and 1 <= jobs <= 16)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        cohorts = [
            learning_cohort(start, list(pool.map(milestone, range(start, start + 32)))) for start in COHORTS
        ]
    return dict(
        protocol_commit=PROTOCOL,
        criterion_met=all(c["comparison"]["result"] == "supports" for c in cohorts),
        cohorts=cohorts,
    )
