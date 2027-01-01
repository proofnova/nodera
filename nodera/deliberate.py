"""Compare a preservation policy with a vote across demonstration-fitted rules."""

from collections import Counter

from . import explore, motion, strips, structural, synthesis
from .academy import require


def _choose(proposals):
    """One vote per nonempty method. Dict insertion order is the tie break."""
    ballots = {key: tuple(map(tuple, value)) for key, value in proposals.items() if value is not None}
    if not ballots:
        return None, []
    votes = Counter(ballots.values())
    choice = max(votes, key=votes.get)
    return list(map(list, choice)), [k for k, v in ballots.items() if v == choice]


def _first(items):
    return items[0]["output"] if items else None


def _ask(demos, query, baseline=None):
    # A wider single line has no 30-column comparator. Never resize or truncate it.
    line = _first(strips.proposals(demos, query))
    grids = [g for pair in demos for g in pair] + [query]
    if any(len(g[0]) > 30 for g in grids):
        return None, None, {"strips": line}
    if baseline is None:
        prior, extended = explore.predict(demos, [query])
        baseline = prior["proposals"][0], extended[0]
    inherited, old = map(_first, baseline)
    # When explore supplied a fallback, count that method just once.
    moves = _first(motion.proposals(demos, query))
    objects = _first(structural.proposals(demos, query))
    spatial = _first(synthesis.proposals(demos, query))
    linear = all(len(g) == 1 for g in grids)
    if linear:
        choices = dict(strips=line, motion=moves, structure=objects, spatial=spatial, inherited=inherited)
    else:
        choices = dict(motion=moves, strips=line, structure=objects, inherited=inherited, spatial=spatial)
    return old, old if old is not None else line, choices


def review(demos, query, *, _baseline=None):
    require(type(demos) in (list, tuple) and 1 <= len(demos) <= 10, "expected 1..10 demonstrations")
    old, fallback, choices = _ask(demos, query, _baseline)
    winner, support = _choose(choices)
    return dict(
        previous=old,
        fallback=fallback,
        review=winner,
        supporting_methods=support,
        proposals=choices,
        changed=winner != fallback,
        graded=False,
    )


def predict(demos, queries):
    require(queries, "expected at least one query")
    baselines = [None] * len(queries)
    if len(queries) > 1 and all(len(g[0]) <= 30 for g in [*queries, *(g for pair in demos for g in pair)]):
        prior, extended = explore.predict(demos, queries)
        baselines = list(zip(prior["proposals"], extended, strict=True))
    result = []
    for query, baseline in zip(queries, baselines, strict=True):
        entry = review(demos, query, _baseline=baseline)
        result.append({k: entry[k] for k in ("previous", "fallback", "review")})
    return result
