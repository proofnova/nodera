"""Fit object, layout and line-of-sight programs to all supplied examples.

Only a program's arguments depend on the new grid. No identifier, previous
trial, test target or persistent state participates in the search.
"""

from collections import Counter, defaultdict
from itertools import chain, groupby

from .induction import _components, _grid, _orient, _shape, _transpose


def _flat(grid):
    return chain.from_iterable(grid)


def _parts(grid, bg, kind):
    if kind == "pigment":
        by_color = defaultdict(list)
        for r, row in enumerate(grid):
            for c, v in enumerate(row):
                if v != bg:
                    by_color[v].append((r, c))
        return list(by_color.values())
    return list(_components(grid, bg, kind.startswith("same"), kind.endswith("8")))


def _attributes(g, parts):
    """A column is a candidate explanation for differences between objects."""
    h, w = _shape(g)
    result = defaultdict(list)
    for cells in parts:
        rs, cs = zip(*cells, strict=True)
        top, left, bottom, right = min(rs), min(cs), max(rs), max(cs)
        height, width = bottom - top + 1, right - left + 1
        colors = Counter(g[r][c] for r, c in cells)
        size = len(cells)
        shape = tuple(sorted((r - top, c - left) for r, c in cells))
        values = dict(
            mass=size,
            area=width * height,
            gaps=width * height - size,
            width=width,
            height=height,
            palette=len(colors),
            solid=size == width * height,
            square=width == height,
            singleton=size == 1,
            border=top == 0 or left == 0 or bottom == h - 1 or right == w - 1,
            horizontal=height < width,
            top=top,
            left=left,
            bottom=bottom,
            right=right,
            color=max(colors, key=colors.get),
            shape=shape,
        )
        for k, v in values.items():
            result[k].append(v)
    for feature in ("shape", "color", "mass", "area", "width", "height"):
        counts = Counter(result[feature])
        result[feature + "-frequency"] = [counts[v] for v in result[feature]]
    result["border-color"] = list(zip(result["border"], result["color"], strict=True))
    return result


def _boxes(g, parts, bg):
    for cells in parts:
        rs, cs = zip(*cells, strict=True)
        top, left, bottom, right = min(rs), min(cs), max(rs), max(cs)
        crop = tuple(row[left : right + 1] for row in g[top : bottom + 1])
        cut = [[bg] * len(crop[0]) for _ in crop]
        for r, c in cells:
            cut[r - top][c - left] = g[r][c]
        yield crop, tuple(map(tuple, cut))


def _selections(attrs):
    for k, values in attrs.items():
        if k in ("shape", "border-color"):
            continue
        for direction, choose in (("max", max), ("min", min)):
            yield direction + "-" + k, values.index(choose(values))


def _selected_views(grids, parts, attrs, backgrounds):
    """Compose a relative object selector with a crop, cutout or frame removal."""
    choices = [dict(_selections(a)) for a in attrs]
    seen = set()
    cache = {}
    for selector in choices[0]:
        ids = tuple(choice[selector] for choice in choices)
        if ids in seen:
            continue
        seen.add(ids)
        selected = []
        for i, j in enumerate(ids):
            if (i, j) not in cache:
                cache[i, j] = next(_boxes(grids[i], [parts[i][j]], backgrounds[i]))
            selected.append(cache[i, j])
        crops, cutouts = zip(*selected, strict=True)
        yield selector + "/crop", crops
        if crops != cutouts:
            yield selector + "/isolate", cutouts
        if all(min(_shape(box)) > 2 for box in crops):
            yield selector + "/inside", tuple(tuple(row[1:-1] for row in box[1:-1]) for box in crops)


def _objects(grids, parts, attrs, targets):
    """Infer one colour action per component. An absent action leaves it alone."""
    labels = []
    for g, regions, t in zip(grids[:-1], parts[:-1], targets, strict=True):
        covered = set()
        row = []
        for cells in regions:
            covered.update(cells)
            colors = {t[r][c] for r, c in cells}
            if all(t[r][c] == g[r][c] for r, c in cells):
                row.append(None)
            elif len(colors) == 1:
                row.append(colors.pop())
            else:
                return
        if any(
            t[r][c] != v and (r, c) not in covered for r, line in enumerate(g) for c, v in enumerate(line)
        ):
            return
        labels.append(row)
    for k in attrs[0]:
        values = [a[k] for a in attrs]
        modes = [("value", values)]
        if k in ("mass", "area", "width", "height", "palette", "top", "left", "right", "bottom"):
            for name, f in (("max", max), ("min", min)):
                modes.append((name, [[v == end for v in vs] for vs in values for end in [f(vs)]]))
        for mode, columns in modes:
            table = {}
            if any(
                table.setdefault(key, action) != action
                for keys, changes in zip(columns[:-1], labels, strict=True)
                for key, action in zip(keys, changes, strict=True)
            ):
                continue
            if any(v not in table for v in columns[-1]):
                continue
            out = list(map(list, grids[-1]))
            for key, cells in zip(columns[-1], parts[-1], strict=True):
                if table[key] is not None:
                    for r, c in cells:
                        out[r][c] = table[key]
            cost = len(table) + (k == "shape") * 4 + (k in ("top", "left", "bottom", "right")) * 3
            yield cost, f"paint/{mode}-{k}", tuple(map(tuple, out))


def _stencils(g, bg):
    """Two nested coordinate systems, using the grid both as stencil and tile."""
    h, w = _shape(g)
    if h * h > 30 or w * w > 30:
        return
    for reverse in (False, True):
        for tint in (False,) if reverse else (False, True):

            def tile(a, b, reverse=reverse, tint=tint):
                if (a == bg) != reverse or b == bg:
                    return bg
                return a if tint and not reverse else b

            yield (
                f"stencil/{int(reverse)}/{int(tint)}",
                tuple(tuple(tile(a, b) for a in line for b in stripe) for line in g for stripe in g),
            )


def _layout(g, bg):
    """Read uniform dividers as variable-width panels and reduce their contents."""

    def runs(lines):
        return [
            list(group)
            for divider, group in groupby(range(len(lines)), lambda i: len(set(lines[i])) == 1)
            if not divider
        ]

    rows, cols = runs(g), runs(_transpose(g))
    if not rows or not cols:
        return
    blocks = [[Counter(g[r][c] for r in rs for c in cs) for cs in cols] for rs in rows]
    for name, choose in (("mode", max), ("rare", min)):
        yield "panels/" + name, tuple(tuple(choose(b, key=b.get) for b in row) for row in blocks)
    yield "panels/distinct", tuple(tuple((len(b),) for b in row) for row in blocks)
    yield "panels/load", tuple(tuple((sum(b.values()) - b[bg],) for b in row) for row in blocks)


def _sight(g, bg):
    """Every cell sees the nearest non-background colour in each direction."""

    def lines(grid):
        result = []
        for row in grid:
            side = []
            last = bg
            for v in row:
                side.append(last)
                if v != bg:
                    last = v
            result.append(tuple(side))
        return tuple(result)

    def pairs(grid):
        return lines(grid), _orient(lines(_orient(grid, 1)), 1)

    left, right = pairs(g)
    above, below = map(_transpose, pairs(_transpose(g)))
    for name, a, b in (("row", left, right), ("column", above, below)):
        yield (
            "between/" + name,
            tuple(
                tuple((v, x, y) for v, x, y in zip(line, first, last, strict=True))
                for line, first, last in zip(g, a, b, strict=True)
            ),
        )
    yield (
        "between/cross",
        tuple(
            tuple((v, x if x != bg else y, z if z != bg else t) for v, x, y, z, t in zip(*rows, strict=True))
            for rows in zip(g, left, right, above, below, strict=True)
        ),
    )
    yield (
        "between/aligned",
        tuple(
            tuple((v, x == y != bg, z == t != bg) for v, x, y, z, t in zip(*rows, strict=True))
            for rows in zip(g, left, right, above, below, strict=True)
        ),
    )


def _unmask(grids, targets):
    """Learn the occluding colour from changed cells. Require global symmetry."""
    changed = {
        a
        for g, t in zip(grids[:-1], targets, strict=True)
        for a, b in zip(_flat(g), _flat(t), strict=True)
        if a != b
    }
    if len(changed) != 1:
        return
    mask = changed.pop()
    query = grids[-1]
    if mask not in _flat(query):
        return
    for turn in range(1, 8):
        if turn & 4 and any(len(g) != len(g[0]) for g in grids):
            continue
        if not all(t == _orient(t, turn) and mask not in _flat(t) for t in targets):
            continue
        prediction = None
        for i, g in enumerate(grids):
            # Follow each square's orbit. An entirely hidden orbit is ambiguous.
            filled = g
            for _ in range(3):
                reflected = _orient(filled, turn)
                filled = tuple(
                    tuple(b if a == mask else a for a, b in zip(row, other, strict=True))
                    for row, other in zip(filled, reflected, strict=True)
                )
            if i < len(targets) and filled != targets[i]:
                break
            if i == len(targets):
                prediction = filled
        if prediction and prediction == _orient(prediction, turn) and mask not in _flat(prediction):
            yield 1, f"restore/{mask}/d{turn}", prediction


def _fit(views, targets):
    # A single colour interpretation must satisfy every demonstrated cell.
    table = {}
    for view, target in zip(views[:-1], targets, strict=True):
        for x, y in zip(_flat(view), _flat(target), strict=True):
            if table.setdefault(x, y) != y:
                return None
    if any(type(v) is not int and v not in table for v in _flat(views[-1])):
        return None
    result = tuple(tuple(table.get(v, v) for v in row) for row in views[-1])
    return sum(k != v for k, v in table.items()), result


def _search(grids, targets):
    sizes = tuple(map(_shape, targets))
    same = sizes == tuple(map(_shape, grids[:-1]))
    if same:
        yield from _unmask(grids, targets)
    seen_views = set()

    def match(name, views):
        shapes = tuple(map(_shape, views[:-1]))
        if shapes != sizes and tuple((w, h) for h, w in shapes) != sizes:
            return
        if views in seen_views:
            return
        seen_views.add(views)
        for turn in range(8):
            if (tuple((w, h) for h, w in shapes) if turn & 4 else shapes) != sizes:
                continue
            fitted = _fit(tuple(_orient(g, turn) for g in views), targets)
            if fitted:
                edits, out = fitted
                yield 2 * edits + (turn != 0), f"{name}/d{turn}", out

    modes = tuple(max(c, key=c.get) for g in grids for c in [Counter(_flat(g))])
    options = {"zero": (0,) * len(grids)}
    if any(modes):
        options["mode"] = modes
    # Bound per-partition work on highly fragmented textures.
    seen_parts = set()
    for label, backgrounds in options.items():
        for transform in (_sight,) if same else (_stencils, _layout):
            groups = [dict(transform(g, bg)) for g, bg in zip(grids, backgrounds, strict=True)]
            for name in groups[0]:
                if all(name in group for group in groups):
                    yield from match(label + "/" + name, tuple(group[name] for group in groups))
        for kind in ("same4", "same8", "mixed4", "mixed8", "pigment"):
            parts = [_parts(g, bg, kind) for g, bg in zip(grids, backgrounds, strict=True)]
            if not all(parts) or sum(map(len, parts)) > 512:
                continue
            key = (backgrounds, tuple(tuple(tuple(p) for p in group) for group in parts))
            if key in seen_parts:
                continue
            seen_parts.add(key)
            prefix = label + "/" + kind + "/"
            attrs = [_attributes(g, p) for g, p in zip(grids, parts, strict=True)]
            if same:
                for cost, name, out in _objects(grids, parts, attrs, targets):
                    yield cost, prefix + name, out
                continue
            for selector, views in _selected_views(grids, parts, attrs, backgrounds):
                yield from match(prefix + selector, views)
    if same:
        # Colour components include the background. This can distinguish an
        # enclosed pocket from the same colour touching the outside.
        for kind in ("same4", "same8"):
            parts = [_parts(g, -1, kind) for g in grids]
            if sum(map(len, parts)) > 512:
                continue
            attrs = [_attributes(g, p) for g, p in zip(grids, parts, strict=True)]
            for cost, name, out in _objects(grids, parts, attrs, targets):
                yield cost, "all/" + kind + "/" + name, out


def proposals(demos, query):
    """Return up to three distinct demonstration-consistent structural predictions."""
    if not isinstance(demos, (list, tuple)) or not 1 <= len(demos) <= 10:
        raise ValueError("expected 1..10 demonstrations")
    grids, targets = [], []
    for pair in demos:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("expected pairs of grids")
        grids.append(_grid(pair[0]))
        targets.append(_grid(pair[1]))
    grids.append(_grid(query))
    best = {}
    for cost, rule, output in _search(grids, targets):
        if output not in best or cost < best[output][0]:
            best[output] = cost, rule
    return [
        dict(rule=best[g][1], output=list(map(list, g))) for g in sorted(best, key=lambda g: best[g][0])[:3]
    ]
