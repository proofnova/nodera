"""Apply previously authored rules to new examples without looking up a task identifier."""

from collections import Counter

from . import apprentice, generalization, paired_a, paired_b, paired_c, workshop_a, workshop_b, workshop_c
from .induction import _grid


def doors(grid):
    """A slanted arm must reach the hinge. Detached diagonals are noise."""
    out = paired_b.RULES["05"](grid)
    if out is None:
        return None
    bg, ink = paired_b._palette(grid)
    erased = {(y, x) for y, row in enumerate(grid) for x, c in enumerate(row) if c == ink and out[y][x] == bg}
    if not erased:
        return None
    walls = {(y, x) for y, row in enumerate(grid) for x, c in enumerate(row) if c == ink} - erased
    result = [[ink if (y, x) in walls else bg for x in range(len(row))] for y, row in enumerate(grid)]
    for y, x in walls:
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            if (y + 4 * dy, x + 4 * dx) not in walls:
                continue
            gap = [(y + i * dy, x + i * dx) for i in range(1, 4)]
            if any(p in walls for p in gap):
                continue
            for sign in (1, -1):
                dr, dc = dy + sign * dx, dx + sign * dy
                if (y + dr, x + dc) in erased and (y + 2 * dr, x + 2 * dc) in erased:
                    for r, c in gap:
                        result[r][c] = ink
    return result


def _rules():
    yield "repair/hinge", doors
    for key, group in (
        ("paired", paired_a.RULES | paired_b.RULES | paired_c.RULES),
        ("workshop", workshop_a.RULES | workshop_b.RULES | workshop_c.RULES),
    ):
        for label, rule in sorted(group.items()):
            yield key + "/" + label, rule


RULES = dict(_rules())


def predict(demos, queries):
    """Test every demonstration. Only matching rules can propose a grid."""
    samples = [(_grid(a), _grid(b)) for a, b in demos]
    questions = [_grid(q) for q in queries]
    previous, base = generalization.predict(samples, questions)
    classroom = [bool(item["proposals"] and item["proposals"][0]["voters"] == ["classroom"]) for item in base]
    attempts = Counter()
    answers = [{} for _ in questions]
    for label, rule in RULES.items():
        if all(classroom):
            break
        for example, target in samples:
            status, value = apprentice._apply(rule, example)
            if value != target:
                attempts["wrong" if value is not None else status] += 1
                break
        else:
            attempts["matched"] += 1
            for i, query in enumerate(questions):
                if not classroom[i]:
                    status, value = apprentice._apply(rule, query)
                    attempts["query_" + status] += 1
                    if value is not None:
                        answers[i].setdefault(value, dict(rule=label, output=list(map(list, value))))
    for group, original in zip(answers, base, strict=True):
        for item in original["proposals"]:
            group.setdefault(_grid(item["output"]), item)
    return (previous, base), dict(
        proposals=[list(group.values())[:3] for group in answers], attempts=dict(sorted(attempts.items()))
    )


def proposals(demos, query):
    return predict(demos, [query])[1]["proposals"][0]
