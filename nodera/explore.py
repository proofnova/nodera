"""Keep prior answers, learning from structure and motion only on abstention."""

from . import inheritance, motion, structural, synthesis
from .induction import _grid


def _fallback(demos, query):
    for kind, search in (
        ("structure/objects", structural.proposals),
        ("structure/motion", motion.proposals),
        ("spatial", synthesis.proposals),
    ):
        proposals = search(demos, query)
        if proposals:
            return [
                dict(rule=f"{kind}/{p['rule']}", output=list(map(list, _grid(p["output"]))))
                for p in proposals
            ]
    return []


def predict(demos, queries):
    _, prior = inheritance.predict(demos, queries)
    groups = [old or _fallback(demos, q) for old, q in zip(prior["proposals"], queries, strict=True)]
    return prior, groups


def proposals(demos, query):
    return predict(demos, [query])[1][0]
