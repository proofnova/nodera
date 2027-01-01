"""A deterministic portfolio. Each learner votes at most once per predicted grid."""

from . import cell_learner, motif_learner, object_learner, panel_learner, revision
from .induction import _grid

LEARNERS = dict(panels=panel_learner, motifs=motif_learner, objects=object_learner, cells=cell_learner)


def _items(items):
    if type(items) is not list or len(items) > 3:
        raise ValueError("expected zero through three candidates")
    unique = {}
    for item in items:
        grid = _grid(item["output"])
        rule = item["rule"]
        if not isinstance(rule, str) or not rule:
            raise ValueError("missing rule")
        unique.setdefault(grid, dict(rule=rule, output=list(map(list, grid))))
    return list(unique.values())


def _vote(groups):
    votes = {}
    for index, (name, items) in enumerate(groups.items()):
        for rank, item in enumerate(items):
            grid = _grid(item["output"])
            entry = votes.setdefault(grid, dict(voters=[], priority=(rank, index), rule=item["rule"]))
            if name in entry["voters"]:
                continue
            entry["voters"].append(name)
            if (rank, index) < entry["priority"]:
                entry.update(priority=(rank, index), rule=item["rule"])
    order = sorted(votes, key=lambda g: (-len(votes[g]["voters"]), votes[g]["priority"]))
    return [
        dict(rule=votes[g]["rule"], output=list(map(list, g)), voters=votes[g]["voters"]) for g in order[:3]
    ]


def _run(demos, query, baseline):
    if baseline:
        return dict(
            proposals=[dict(**item, voters=["classroom"]) for item in baseline], experts={}, errors=[]
        )
    groups = {}
    errors = []
    for name, module in LEARNERS.items():
        try:
            pairs = [(list(map(list, g)), list(map(list, t))) for g, t in demos]
            groups[name] = _items(module.proposals(pairs, list(map(list, query))))
        except (
            ArithmeticError,
            AssertionError,
            LookupError,
            TypeError,
            ValueError,
            StopIteration,
            RecursionError,
        ):
            errors.append(name)
            groups[name] = []
    return dict(proposals=_vote(groups), experts=groups, errors=errors)


def predict(demos, queries):
    examples = [(_grid(x), _grid(y)) for x, y in demos]
    inputs = [_grid(g) for g in queries]
    if not 1 <= len(examples) <= 10 or not inputs:
        raise ValueError("expected 1..10 demonstrations and at least one query")
    record = revision.predict(examples, inputs)
    results = []
    for i, query in enumerate(inputs):
        old = [
            dict(rule=key if "/" in key else "lesson/" + key, output=list(map(list, grid)))
            for key, grid in revision.apprentice.ranked(record, i)
        ]
        results.append(_run(examples, query, old))
    return record, results


def proposals(demos, query):
    return predict(demos, [query])[1][0]["proposals"]
