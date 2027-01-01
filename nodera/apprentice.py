"""Replay a fixed library taught in words. The selector has no task or assignment metadata."""

import json
from importlib.resources import files

from . import reader_a, reader_b, reader_c
from .induction import _grid

RULES = dict(sorted((reader_a.RULES | reader_b.RULES | reader_c.RULES).items()))


def lessons():
    texts = {}
    for packet in "abc":
        path = files("nodera").joinpath("lessons").joinpath(packet + ".json")
        texts.update(json.loads(path.read_text(encoding="utf-8")))
    return dict(sorted(texts.items()))


def _apply(rule, grid):
    """Keep abstentions, malformed outputs and execution failures distinct."""
    try:
        value = rule(list(map(list, grid)))
    except (ArithmeticError, AssertionError, LookupError, TypeError, ValueError, StopIteration):
        return "error", None
    if value is None:
        return "abstain", None
    try:
        return "grid", _grid(value)
    except ValueError:
        return "invalid", None


def predict(demos, queries):
    """Stop each failed demonstration check immediately. Run matched rules on every query."""
    examples = [(_grid(g), _grid(y)) for g, y in demos]
    inputs = [_grid(g) for g in queries]
    if not 1 <= len(examples) <= 10 or not inputs:
        raise ValueError("expected 1..10 examples and at least one query")
    record = {}
    for label, rule in RULES.items():
        for i, (grid, target) in enumerate(examples):
            status, output = _apply(rule, grid)
            if output != target:
                record[label] = dict(gate="wrong" if output is not None else status, failed=i, answers=[])
                break
        else:
            record[label] = dict(gate="fit", failed=None, answers=[_apply(rule, g) for g in inputs])
    return record


def ranked(record, index):
    """Deduplicate answers without changing the order of the lowest numbered matching rules."""
    seen = set()
    for label, row in record.items():
        if row["gate"] != "fit":
            continue
        _, output = row["answers"][index]
        if output is not None and output not in seen:
            seen.add(output)
            yield label, output
            if len(seen) == 3:
                break


def proposals(demos, query):
    record = predict(demos, [query])
    return [
        dict(rule="lesson/" + label, output=list(map(list, output))) for label, output in ranked(record, 0)
    ]
