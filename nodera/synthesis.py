"""Conservative extension of the original grid solver. New rules run only on abstentions."""

from itertools import chain

from . import induction, pattern_rules, tile_rules


def _panels(g, horizontal):
    # An odd length leaves a single separator. Only use it when uniform.
    rows = list(zip(*g, strict=True)) if horizontal else g
    n = len(rows) // 2
    if not n or (len(rows) % 2 and len(set(rows[n])) != 1):
        return None
    pairs = [
        [(x != 0, y != 0) for x, y in zip(left, right, strict=True)]
        for left, right in zip(rows[:n], rows[-n:], strict=True)
    ]
    return list(zip(*pairs, strict=True)) if horizontal else pairs


def _regions(g):
    """Partition into border-connected zeros, enclosed zeros and original nonzero colors."""
    h, w = len(g), len(g[0])
    pending = [(i, j) for i in range(h) for j in range(w) if i in (0, h - 1) or j in (0, w - 1)]
    outside = set()
    while pending:
        i, j = pending.pop()
        if 0 <= i < h and 0 <= j < w and not g[i][j] and (i, j) not in outside:
            outside.add((i, j))
            pending.extend(((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)))
    return [[(v, (i, j) in outside) for j, v in enumerate(row)] for i, row in enumerate(g)]


def _stamps(g, inverse):
    if len(g) > 5 or len(g[0]) > 5:
        return None
    return [
        [(pixel if bool(mask) != inverse else 0,) for mask in row for pixel in tile]
        for row in g
        for tile in g
    ]


def _connect(g, axes):
    out = [list(row) for row in g]
    for axis in axes:
        lines = zip(*g, strict=True) if axis == "y" else g
        for i, line in enumerate(lines):
            last = {}
            for j, color in enumerate(line):
                if not color:
                    continue
                if color in last:
                    for x in range(last[color] + 1, j):
                        a, b = (x, i) if axis == "y" else (i, x)
                        if not out[a][b]:
                            out[a][b] = color
                last[color] = j
    return [[(x,) for x in row] for row in out]


def _spatial(demos, query):
    # A single learned color table must explain every cell. No guessing unseen feature values.
    transforms = {
        "panels_horizontal": lambda g: _panels(g, True),
        "panels_vertical": lambda g: _panels(g, False),
        "enclosures": _regions,
        "stamp_foreground": lambda g: _stamps(g, False),
        "stamp_background": lambda g: _stamps(g, True),
        "bridge_rows": lambda g: _connect(g, "x"),
        "bridge_columns": lambda g: _connect(g, "y"),
        "bridge_both": lambda g: _connect(g, "xy"),
    }
    for name, transform in transforms.items():
        features = [transform(g) for g, _ in demos]
        match = induction._learn(features + [transform(query)], [t for _, t in demos])
        if match is not None:
            yield dict(rule=name, output=list(map(list, match[0])))


def compare(demos, query):
    """Return both ordered proposal lists, using the original validator and precedence."""
    base = induction.proposals(demos, query)
    if base:
        return base, base
    alternatives = []
    for item in chain(
        tile_rules.proposals(demos, query),
        pattern_rules.proposals(demos, query),
        _spatial(demos, query),
    ):
        if all(item["output"] != other["output"] for other in alternatives):
            alternatives.append(item)
            if len(alternatives) == 3:
                break
    return base, alternatives


def proposals(demos, query):
    return compare(demos, query)[1]
