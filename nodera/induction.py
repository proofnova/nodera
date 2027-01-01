"""Learn a small grid program from demonstrations. No task IDs, test labels or external state."""

from collections import Counter
from itertools import chain, groupby, product


def _grid(value):
    if not isinstance(value, (list, tuple)) or not 1 <= len(value) <= 30:
        raise ValueError("expected 1..30 rows")
    if any(
        not isinstance(row, (list, tuple))
        or not 1 <= len(row) <= 30
        or len(row) != len(value[0])
        or any(type(c) is not int or not 0 <= c < 10 for c in row)
        for row in value
    ):
        raise ValueError("expected a rectangular grid of digits")
    return tuple(map(tuple, value))


def _shape(grid):
    return len(grid), len(grid[0])


def _transpose(g):
    return tuple(zip(*g, strict=True))


def _orient(g, code):
    if code & 4:
        g = _transpose(g)
    if code & 2:
        g = g[::-1]
    if code & 1:
        g = tuple(row[::-1] for row in g)
    return g


def _squeeze(g):
    return tuple(k for k, _ in groupby(g))


def _rect(g, points):
    rows, cols = zip(*points, strict=True)
    return tuple(row[min(cols) : max(cols) + 1] for row in g[min(rows) : max(rows) + 1])


def _components(g, bg, mono, diagonal):
    h, w = _shape(g)
    seen = set()
    steps = [(0, 1), (0, -1), (-1, 0), (1, 0)]
    if diagonal:
        steps.extend(product((-1, 1), repeat=2))
    for x, row in enumerate(g):
        for y, color in enumerate(row):
            if color == bg or (x, y) in seen:
                continue
            queue = [(x, y)]
            seen.add((x, y))
            for i, j in queue:
                for di, dj in steps:
                    r, c = i + di, j + dj
                    if 0 <= r < h and 0 <= c < w and (r, c) not in seen:
                        if g[r][c] != bg and (not mono or g[r][c] == color):
                            seen.add((r, c))
                            queue.append((r, c))
            yield queue


def _compress(g, bg):
    def compact(row):
        active = tuple(v for v in row if v != bg)
        return active + (bg,) * (len(row) - len(active))

    return tuple(map(compact, g))


def _bridge(g, bg):
    out = []
    for row in g:
        line = list(row)
        last = -1
        for j, v in enumerate(row):
            if v != bg:
                if last >= 0 and v == row[last]:
                    line[last:j] = [v] * (j - last)
                last = j
        out.append(tuple(line))
    return tuple(out)


def _lenses(g):
    """Names are stable across examples. Each lens proposes a candidate subproblem."""
    yield "input", g
    yield "compress-lines", _transpose(_squeeze(_transpose(_squeeze(g))))
    counts = Counter(chain.from_iterable(g))
    common = counts.most_common()[0][0]
    rare = min(counts, key=counts.get)
    h, w = _shape(g)
    for name, color in (("mode", common), ("rare", rare)):
        yield f"swatch/{name}", ((color,),)
    for axis, view in enumerate((g, _transpose(g))):
        for n in (2, 3, 4):
            for gap in (0, 1):
                length, remainder = divmod(len(view) - (n - 1) * gap, n)
                if remainder or length < 1:
                    continue
                panels = [view[k * (length + gap) : k * (length + gap) + length] for k in range(n)]
                for i, panel in enumerate(panels):
                    yield f"panel/{axis}/{n}/{gap}/{i}", panel
                for mode, func in (("most", max), ("least", min)):
                    yield (
                        f"panel/{axis}/{n}/{gap}/{mode}",
                        func(panels, key=lambda p: len(set(chain.from_iterable(p)))),
                    )
                if n == 2:
                    # Learn a truth table from the pair of cells, allowing a change of palette.
                    yield (
                        f"overlay/{axis}/{gap}",
                        tuple(
                            tuple((a, b) for a, b in zip(x, y, strict=True))
                            for x, y in zip(*panels, strict=True)
                        ),
                    )
    for name, bg in (("zero", 0), ("mode", common)):
        active = [(r, c) for r in range(h) for c in range(w) if g[r][c] != bg]
        if not active:
            continue
        yield f"crop/{name}", _rect(g, active)
        for side in (0, 1, 4, 5):
            view = _orient(g, side)
            yield f"gravity/{name}/{side}", _compress(view, bg)
            yield f"bridge/{name}/{side}", _bridge(view, bg)
        yield f"bridge-both/{name}", _transpose(_bridge(_transpose(_bridge(g, bg)), bg))
        for mono, diagonal in product((False, True), repeat=2):
            parts = list(_components(g, bg, mono, diagonal))
            for method, fn in (
                ("big", lambda p: len(p)),
                ("small", lambda p: -len(p)),
                ("colorful", lambda p: len({g[r][c] for r, c in p})),
            ):
                region = max(parts, key=fn)
                yield f"object/{name}/{int(mono)}{int(diagonal)}/{method}", _rect(g, region)
    for color in counts:
        yield f"color-box/{color}", _rect(g, [(i, j) for i in range(h) for j in range(w) if g[i][j] == color])


def _sizes(g, target):
    h, w = _shape(g)
    y, x = _shape(target)
    yield "unit", 1, 1
    if y % h == 0 and x % w == 0 and (y, x) != (h, w):
        for t in ("enlarge", "repeat", "mirror"):
            yield t, y // h, x // w
    if h % y == 0 and w % x == 0 and (y, x) != (h, w):
        for t in ("sample", "majority", "minority"):
            yield t, h // y, w // x


def _resize(g, mode, a, b):
    if mode == "unit":
        return g
    h, w = _shape(g)
    if mode in ("sample", "majority", "minority"):
        if h % a or w % b:
            return None
        if mode == "sample":
            return tuple(r[::b] for r in g[::a])

        def vote(i, j):
            counts = Counter(v for r in g[i : i + a] for v in r[j : j + b])
            return (max if mode == "majority" else min)(counts, key=counts.get)

        return tuple(tuple(vote(i, j) for j in range(0, w, b)) for i in range(0, h, a))
    if h * a > 30 or w * b > 30:
        return None
    if mode == "enlarge":
        return tuple(tuple(v for v in r for _ in range(b)) for r in g for _ in range(a))
    if mode == "repeat":
        return tuple(row * b for row in g) * a
    return tuple(
        tuple(chain.from_iterable(row[::-1] if j % 2 else row for j in range(b)))
        for i in range(a)
        for row in (g[::-1] if i % 2 else g)
    )


def _features(g, radius, local):
    h, w = _shape(g)
    offsets = [(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)]
    if radius == 8:
        offsets.extend(product((-1, 1), repeat=2))

    def feature(i, j):
        values = tuple(g[i + a][j + b] if 0 <= i + a < h and 0 <= j + b < w else -1 for a, b in offsets)
        if local == "adjacent":
            return values
        if local == "count":
            return values[0], sum(v == values[0] for v in values[1:])
        return values[0], tuple(v == values[0] for v in values[1:])

    return tuple(tuple(feature(i, j) for j in range(w)) for i in range(h))


def _learn(inputs, targets):
    """One consistent lookup table must reproduce every cell of every demonstration."""
    palette = {}
    for grid, target in zip(inputs[:-1], targets, strict=True):
        if grid is None or _shape(grid) != _shape(target):
            return
        for key, answer in zip(chain.from_iterable(grid), chain.from_iterable(target), strict=True):
            if palette.setdefault(key, answer) != answer:
                return
    query = inputs[-1]
    if query is None:
        return
    # Previously unseen scalar colors pass through. Never invent the meaning of a new feature.
    if any(type(k) is not int and k not in palette for k in chain.from_iterable(query)):
        return
    output = tuple(tuple(palette.get(k, k) for k in row) for row in query)
    return output, sum(k != v for k, v in palette.items())


def _candidates(grids, targets):
    views = [dict(_lenses(g)) for g in grids]
    seen = set()
    for name in views[0]:
        if any(name not in v for v in views):
            continue
        parts = tuple(v[name] for v in views)
        # Deduplication includes the query, so distinct predictions cannot be merged by accident.
        if parts in seen:
            continue
        seen.add(parts)
        for turn in range(8):
            oriented = [_orient(g, turn) for g in parts]
            for operation, a, b in _sizes(oriented[0], targets[0]):
                if operation == "unit" and _shape(oriented[0]) != _shape(targets[0]):
                    continue
                shapes = [_resize(g, operation, a, b) for g in oriented]
                match = _learn(shapes, targets)
                if match is not None:
                    out, recolors = match
                    cost = (name != "input") * 2 + (turn != 0) + (operation != "unit") * 2
                    yield cost + 2 * recolors, f"{name}/d{turn}/{operation}/{a}x{b}", out
    if all(_shape(g) == _shape(t) for g, t in zip(grids[:-1], targets, strict=True)):
        for n, method in product((4, 8), ("count", "mask", "adjacent")):
            match = _learn([_features(g, n, method) for g in grids], targets)
            if match is not None:
                yield 12 + n, f"neighbours/{n}/{method}", match[0]


def proposals(demos, query):
    """Return up to three distinct demonstration-consistent answers, simplest first."""
    if not isinstance(demos, (list, tuple)) or not 1 <= len(demos) <= 10:
        raise ValueError("expected 1..10 demonstrations")
    grids, targets = [], []
    for pair in demos:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("each demonstration needs input and output")
        grids.append(_grid(pair[0]))
        targets.append(_grid(pair[1]))
    grids.append(_grid(query))
    candidates = {}
    for cost, name, answer in _candidates(grids, targets):
        if answer not in candidates or cost < candidates[answer][0]:
            candidates[answer] = cost, name
    return [
        dict(rule=candidates[grid][1], output=list(map(list, grid)))
        for grid in sorted(candidates, key=lambda g: candidates[g][0])[:3]
    ]


def predict(demos, query):
    return [item["output"] for item in proposals(demos, query)]
