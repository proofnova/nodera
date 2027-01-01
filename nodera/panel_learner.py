"""Learn an operation on a grid of panels. Fit the same partition and feature to all examples."""

from collections import Counter
from itertools import chain, groupby, product

from .induction import _grid, _orient, _shape


def _axes(lines):
    """Try full separator lines, then contiguous equal subdivisions anchored by count or size."""
    n = len(lines)
    yield "all", [(0, n)]
    common = Counter(row[0] for row in lines if len(set(row)) == 1)
    for rank, color in enumerate(common.most_common(2)):
        boundaries = {i for i, row in enumerate(lines) if all(x == color[0] for x in row)}
        spans = []
        for sep, indices in groupby(range(n), key=lambda i: i in boundaries):
            group = list(indices)
            if not sep:
                spans.append((group[0], group[-1] + 1))
        if spans:
            yield f"line{rank}", spans
    for k in range(2, min(11, n + 1)):
        if n % k == 0:
            step = n // k
            yield f"count{k}", [(i, i + step) for i in range(0, n, step)]
            if step > 1:
                yield f"size{step}", [(i, i + step) for i in range(0, n, step)]


def _panels(g, rows, cols):
    return [tuple(row[c:d] for row in g[a:b]) for a, b in rows for c, d in cols]


def _tokenize(tile, bg):
    cells = tuple(chain.from_iterable(tile))
    counts = Counter(cells)
    active = Counter({v: n for v, n in counts.items() if v != bg})
    signature = {}
    pattern = tuple(signature.setdefault(x, len(signature)) for x in cells)
    return dict(
        dominant=counts.most_common(1)[0][0],
        foreground=max(active, key=active.get) if active else bg,
        rare=min(counts, key=counts.get),
        center=tile[len(tile) // 2][len(tile[0]) // 2],
        colors=len(counts),
        mass=active.total(),
        occupied=int(bool(active)),
        peaks=max(counts.values()),
        singles=sum(n == 1 for n in counts.values()),
        palette=tuple(sorted(counts)),
        pattern=(_shape(tile), pattern),
        mask=(_shape(tile), tuple(c != bg for c in cells)),
        symmetry=tuple(tile == _orient(tile, flip) for flip in (1, 2, 3, 4)),
        exact=tile,
    )


def _images(tiles, shape, bg, small, one):
    attrs = [_tokenize(t, bg) for t in tiles]
    for key in attrs[0]:
        values = [a[key] for a in attrs]
        freq = Counter(values)
        if small:
            w = shape[1]
            for mode, vector in (("value", values), ("frequency", [freq[x] for x in values])):
                yield f"{key}/{mode}", tuple(tuple(vector[i : i + w]) for i in range(0, len(vector), w))
        if one:
            if len(freq) > 1:
                for mode, f in (("min", min), ("max", max)):
                    win = f(freq, key=freq.get)
                    if list(freq.values()).count(freq[win]) == 1 and freq[win] == 1:
                        yield f"{key}/{mode}-frequency", tiles[values.index(win)]
            if type(values[0]) is int:
                for mode, f in (("min", min), ("max", max)):
                    winner = f(values)
                    if freq[winner] == 1:
                        yield f"{key}/{mode}", tiles[values.index(winner)]
    if not one or len({_shape(t) for t in tiles}) != 1:
        return

    def overlap(stack):
        active = [x for x in stack if x != bg]
        counts = Counter(stack)
        return (
            max(counts, key=counts.get),
            active[0] if active else bg,
            active[-1] if active else bg,
            len(active),
            tuple(stack),
            tuple(x != bg for x in stack),
        )

    stacks = [[overlap(stack) for stack in zip(*lines, strict=True)] for lines in zip(*tiles, strict=True)]
    for k, mode in enumerate(("mode", "front", "back", "count", "colors", "presence")):
        yield "overlay/" + mode, tuple(tuple(v[k] for v in line) for line in stacks)


def _map(views, targets):
    table = {}
    for grid, out in zip(views, targets, strict=True):
        if _shape(grid) != _shape(out):
            return None
        for k, v in zip(chain.from_iterable(grid), chain.from_iterable(out), strict=True):
            if table.setdefault(k, v) != v:
                return None
    return table


def _predict(inputs, targets):
    shapes = list(map(_shape, targets))
    axes = [(dict(_axes(g)), dict(_axes(tuple(zip(*g, strict=True))))) for g in inputs]
    backgrounds = [Counter(chain.from_iterable(g)).most_common(1)[0][0] for g in inputs]
    seen = set()
    for r, c in product(*axes[0]):
        if any(r not in u or c not in v for u, v in axes):
            continue
        spans = tuple((tuple(u[r]), tuple(v[c])) for u, v in axes)
        if spans in seen or any(len(a) * len(b) < 2 for a, b in spans):
            continue
        seen.add(spans)
        sizes = [(len(a), len(b)) for a, b in spans]
        small = all(sh in (size, size[::-1]) for sh, size in zip(shapes, sizes[:-1], strict=True))
        one = all(
            any((b - a, d - c) in (sh, sh[::-1]) for (a, b), (c, d) in product(rows, cols))
            for sh, (rows, cols) in zip(shapes, spans[:-1], strict=True)
        )
        if not (small or one):
            continue
        sets = [_panels(g, *parts) for g, parts in zip(inputs, spans, strict=True)]
        for name, bgs in (("mode", backgrounds), ("zero", [0] * len(inputs))):
            if name == "zero" and not any(backgrounds):
                continue
            images = [
                dict(_images(tiles, shape, bg, small, one))
                for tiles, shape, bg in zip(sets, sizes, bgs, strict=True)
            ]
            for method in images[0]:
                if any(method not in d for d in images):
                    continue
                views = [d[method] for d in images]
                for code in range(8):
                    if any(
                        _shape(g)[:: (-1 if code & 4 else 1)] != s
                        for g, s in zip(views[:-1], shapes, strict=True)
                    ):
                        continue
                    oriented = [_orient(g, code) for g in views]
                    mapping = _map(oriented[:-1], targets)
                    if not mapping:
                        continue
                    query = oriented[-1]
                    identity = all(k == v for k, v in mapping.items())
                    if identity and all(type(x) is int and 0 <= x <= 9 for row in query for x in row):
                        answer = query
                    elif all(x in mapping for row in query for x in row):
                        answer = tuple(tuple(mapping[x] for x in row) for row in query)
                    else:
                        continue
                    yield f"panels/{r}/{c}/{name}/{method}/{code}", answer


def proposals(demos, query):
    inputs = [_grid(x) for x, _ in demos] + [_grid(query)]
    targets = [_grid(y) for _, y in demos]
    unique = {}
    for rule, grid in _predict(inputs, targets):
        unique.setdefault(grid, dict(rule=rule, output=list(map(list, grid))))
        if len(unique) == 3:
            break
    return list(unique.values())
