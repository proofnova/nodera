"""Offer revised lessons first and retain the original functions as fallbacks."""

from . import apprentice, revised_rules
from .induction import _grid


def predict(demos, queries):
    examples = [(_grid(g), _grid(y)) for g, y in demos]
    inputs = [_grid(g) for g in queries]
    if not 1 <= len(examples) <= 10 or not inputs:
        raise ValueError("expected 1..10 examples and at least one query")
    revised = {}
    for label, rule in sorted(revised_rules.RULES.items()):
        for i, (grid, target) in enumerate(examples):
            status, output = apprentice._apply(rule, grid)
            if output != target:
                revised["revision/" + label] = dict(
                    gate="wrong" if output is not None else status, failed=i, answers=[]
                )
                break
        else:
            revised["revision/" + label] = dict(
                gate="fit", failed=None, answers=[apprentice._apply(rule, g) for g in inputs]
            )
    return revised | apprentice.predict(examples, inputs)


def proposals(demos, query):
    record = predict(demos, [query])
    return [
        dict(rule=key if "/" in key else "lesson/" + key, output=list(map(list, output)))
        for key, output in apprentice.ranked(record, 0)
    ]
