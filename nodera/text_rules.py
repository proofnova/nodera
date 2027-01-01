"""Bounded, typed programming by example for spreadsheet fields.

A candidate is evaluated across all demonstrations and the query at once.
Only demonstration targets are used for fitting. No expression is evaluated
from input text. Every call builds a fresh search space.
"""

import heapq
import itertools
import re

from .academy import require

_LIMIT = 128
_MAX_STATES = 1024
_MAX_STEPS = 200_000
_SPLITS = (" ", ".", "-", "/", "_", "@", ",", ":", ";", "(", ")", "[", "]", "#", "\n")
_PATTERNS = {"word": r"\S+", "letters": r"[^\W\d_]+", "digits": r"\d+", "field": r"[^\W_]+"}


def _value(x):
    return (type(x) is int and abs(x) <= 10**9) or (
        type(x) is str and len(x) <= _LIMIT and all(c in "\t\n" or c.isprintable() for c in x)
    )


def _validate(demos, query):
    require(type(demos) in (list, tuple) and 1 <= len(demos) <= 20, "expected 1..20 examples")
    require(
        type(query) in (list, tuple) and 1 <= len(query) <= 4 and all(map(_value, query)),
        "invalid input columns",
    )
    signature = tuple(map(type, query))
    known = {}
    for pair in demos:
        require(type(pair) in (list, tuple) and len(pair) == 2, "expected input and output")
        args, out = pair
        require(
            type(args) in (list, tuple) and tuple(map(type, args)) == signature and all(map(_value, args)),
            "column types changed",
        )
        require(_value(out) or type(out) is bool, "invalid expected output")
        require(type(out) is type(demos[0][1]), "mixed targets")
        require(known.setdefault(tuple(args), out) == out, "conflicting examples")
    return list(known.items())


def _fields(text):
    """Primitive text views in a fixed order, including relative positions."""
    yield "copy", text
    yield "strip", text.strip()
    yield "normalize", " ".join(text.split())
    yield "lower", text.lower()
    yield "upper", text.upper()
    yield "title", text.title()
    yield "digits", "".join(c for c in text if c.isdigit())
    yield "without-digits", "".join(c for c in text if not c.isdigit())
    yield "letters", "".join(c for c in text if c.isalpha())
    yield "alphanumeric", "".join(c for c in text if c.isalnum())
    yield "compact", "".join(text.split())
    yield "reverse", text[::-1]
    for key, pattern in _PATTERNS.items():
        chunks = re.findall(pattern, text)
        for i in range(min(8, len(chunks))):
            yield f"{key}[{i}]", chunks[i]
            yield f"{key}[{-i - 1}]", chunks[-i - 1]
    for sep in _SPLITS:
        if sep not in text:
            continue
        label = repr(sep)
        yield f"before({label})", text.partition(sep)[0]
        yield f"after({label})", text.partition(sep)[2]
        yield f"through-last({label})", text.rpartition(sep)[0]
        yield f"after-last({label})", text.rpartition(sep)[2]
        yield f"delete({label})", text.replace(sep, "")
    for start, end in (("(", ")"), ("[", "]"), ("<", ">"), ("{", "}")):
        if start in text and end in text.partition(start)[2]:
            yield f"inside({start}{end})", text.partition(start)[2].partition(end)[0]
    for k in range(1, min(33, len(text) + 1)):
        yield f"left({k})", text[:k]
        yield f"right({k})", text[-k:]
        yield f"drop-left({k})", text[k:]
        yield f"drop-right({k})", text[:-k]


def _tokens(rows):
    for col in range(len(rows[0])):
        yield f"arg{col + 1}", tuple(x[col] for x in rows)


def _fragments(rows):
    strings = []
    integers = []
    for name, values in _tokens(rows):
        if type(values[0]) is int:
            integers.append((name, values))
            yield f"decimal({name})", tuple(map(str, values))
            yield f"magnitude({name})", tuple(str(abs(v)) for v in values)
            continue
        strings.append((name, values))
        views = [dict(_fields(s)) for s in values]
        for op in views[0]:
            if all(op in d for d in views):
                yield f"{name}.{op}", tuple(d[op] for d in views)
    for (name, strings_in), (idx, indices) in itertools.product(strings, integers):
        pairs = list(zip(strings_in, indices, strict=True))
        if min(indices) < 0 or max(indices) > _LIMIT:
            continue
        yield f"{name}.left({idx})", tuple(s[:i] for s, i in pairs)
        yield f"{name}.drop-left({idx})", tuple(s[i:] for s, i in pairs)
        yield f"{name}.drop-right({idx})", tuple(s[: len(s) - i] if i <= len(s) else "" for s, i in pairs)
        for offset in (1, 0):
            if all(0 <= i - offset < len(s.split()) for s, i in pairs):
                yield f"{name}.word({idx}-{offset})", tuple(s.split()[i - offset] for s, i in pairs)
            if all(0 <= i - offset < len(s) for s, i in pairs):
                yield f"{name}.character({idx}-{offset})", tuple(s[i - offset] for s, i in pairs)
    for (a, left), (b, right) in itertools.permutations(strings, 2):
        pairs = list(zip(left, right, strict=True))
        if all(right):
            yield f"{a}.remove({b})", tuple(x.replace(y, "") for x, y in pairs)
            if all(y in x for x, y in pairs):
                yield f"{a}.before({b})", tuple(x.partition(y)[0] for x, y in pairs)
                yield f"{a}.after({b})", tuple(x.partition(y)[2] for x, y in pairs)


def _numbers(rows):
    columns = list(_tokens(rows))
    for name, values in columns:
        if type(values[0]) is int:
            yield name, values
            yield f"abs({name})", tuple(map(abs, values))
            continue
        yield f"length({name})", tuple(map(len, values))
        yield f"words({name})", tuple(len(s.split()) for s in values)
        yield f"digits({name})", tuple(sum(c.isdigit() for c in s) for s in values)
        if all(re.fullmatch(r"[+-]?[0-9]{1,9}", v.strip()) for v in values):
            yield f"integer({name})", tuple(map(int, values))
        for sep in _SPLITS:
            yield f"count({name},{sep!r})", tuple(s.count(sep) for s in values)
    for (a, left), (b, right) in itertools.permutations(columns, 2):
        pairs = list(zip(left, right, strict=True))
        if type(left[0]) is type(right[0]) is str and all(right):
            yield f"count({a},{b})", tuple(s.count(x) for s, x in pairs)
            yield f"word-count({a},{b})", tuple(s.split().count(x) for s, x in pairs)
            for offset in (0, 1):
                yield f"index({a},{b})+{offset}", tuple(s.find(x) + offset for s, x in pairs)
        if type(left[0]) is type(right[0]) is int:
            yield f"{a}+{b}", tuple(x + y for x, y in pairs)
            yield f"{a}-{b}", tuple(x - y for x, y in pairs)


def _predicates(rows):
    columns = [(name, values) for name, values in _tokens(rows) if type(values[0]) is str]
    for name, values in columns:
        yield f"has-number({name})", tuple(any(c.isdigit() for c in x) for x in values)
        yield f"numeric({name})", tuple(s.isdigit() for s in values)
    for (a, left), (b, right) in itertools.permutations(columns, 2):
        pairs = list(zip(left, right, strict=True))
        yield f"equals({a},{b})", tuple(x == y for x, y in pairs)
        yield f"contains({a},{b})", tuple(y in x for x, y in pairs)
        yield f"startswith({a},{b})", tuple(x.startswith(y) for x, y in pairs)
        yield f"endswith({a},{b})", tuple(x.endswith(y) for x, y in pairs)
    if len(columns) > 2:
        for i, (name, col) in enumerate(columns):
            others = [x for j, (_, x) in enumerate(columns) if j != i]
            candidates = list(zip(*others, strict=True))
            for op, fn in (("any", any), ("all", all)):
                yield (
                    f"contains-{op}({name})",
                    tuple(fn(y in s for y in choices) for s, choices in zip(col, candidates, strict=True)),
                )
            yield f"in({name})", tuple(s in choices for s, choices in zip(col, candidates, strict=True))


def _template(columns, targets):
    """Learn a shared punctuation mask around a sequence of variable fields."""
    for name, values in columns:
        if not all(values) or not all(s.isalnum() for s in values):
            continue
        slots = tuple(i for i, c in enumerate(targets[0]) if c.isalnum())
        if not slots or len(slots) == len(targets[0]) or any(len(x) != len(slots) for x in values):
            continue

        def render(x, slots=slots):
            result = list(targets[0])
            for i, v in zip(slots, x, strict=True):
                result[i] = v
            return "".join(result)

        if all(render(x) == y for x, y in zip(values[:-1], targets, strict=True)):
            return dict(rule=f"format({name})", output=render(values[-1]))
    return None


def _compose(fields, targets):
    """Shortest common segmentation of the targets by typed projections and literals."""
    index = {}
    for rule, values in fields:
        for transform, fn, weight in (
            ("", str, 2),
            (".lower", str.lower, 3),
            (".upper", str.upper, 3),
            (".strip", str.strip, 3),
            (".initial", lambda x: x[:1], 3),
        ):
            segments = tuple(fn(x) for x in values)
            train = segments[:-1]
            if not all(train) or any(s not in target for s, target in zip(train, targets, strict=True)):
                continue
            score = weight + int("drop-" in rule or "left(" in rule or "right(" in rule)
            if train not in index or score < index[train][0]:
                index[train] = (score, rule + transform, segments[-1])
    goal = tuple(map(len, targets))
    start = (0,) * len(goal)
    serial = itertools.count()
    queue = [(0, next(serial), start, False, (), "")]
    costs = {(start, False): 0}
    attempts = 0
    while queue:
        cost, _, at, dynamic, steps, result = heapq.heappop(queue)
        if costs[at, dynamic] != cost:
            continue
        if at == goal and dynamic:
            return dict(rule=" + ".join(steps), output=result)
        if any(i == end for i, end in zip(at, goal, strict=True)):
            continue
        common = {t[i] for t, i in zip(targets, at, strict=True)}
        for pieces, (price, name, part) in itertools.chain(
            index.items(),
            [((targets[0][at[0]],) * len(at), (4, "literal", targets[0][at[0]]))] if len(common) == 1 else [],
        ):
            attempts += 1
            if attempts > _MAX_STEPS:
                return None
            if not all(t.startswith(p, i) for t, p, i in zip(targets, pieces, at, strict=True)):
                continue
            nxt = tuple(i + len(p) for i, p in zip(at, pieces, strict=True))
            used = dynamic or name != "literal"
            if cost + price >= costs.get((nxt, used), 10**9) or len(result) + len(part) > _LIMIT:
                continue
            if len(costs) >= _MAX_STATES:
                return None
            costs[nxt, used] = cost + price
            heapq.heappush(queue, (cost + price, next(serial), nxt, used, (*steps, name), result + part))
    return None


def compare(demos, query):
    """Return (elementary, extended) without grading or persisting the query."""
    samples = _validate(demos, query)
    rows = [x for x, _ in samples] + [query]
    targets = tuple(out for _, out in samples)
    kind = type(targets[0])
    generate = {str: _fragments, int: _numbers, bool: _predicates}[kind]
    fields = []
    for rule, values in generate(rows):
        if values[:-1] == targets and type(values[-1]) is kind and (kind is bool or _value(values[-1])):
            match = dict(rule=rule, output=values[-1])
            return match, match
        if kind is str:
            fields.append((rule, values))
    if len(targets) > 1 and len(set(targets)) == 1:
        match = dict(rule="constant", output=targets[0])
        return match, match
    if kind is not str:
        return None, None
    return None, _template(fields, targets) or _compose(fields, targets)
