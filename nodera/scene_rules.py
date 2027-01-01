"""Infer same-size transformations only when every demonstration is reproduced."""

from collections import Counter
from itertools import chain, permutations


def _grid(g):
    return (
        isinstance(g, (list, tuple))
        and 1 <= len(g) <= 30
        and all(
            isinstance(r, (list, tuple))
            and 1 <= len(r) <= 30
            and len(r) == len(g[0])
            and all(type(x) is int and 0 <= x < 10 for x in r)
            for r in g
        )
    )


def _halves(g):
    if min(len(g), len(g[0])) != 1:
        return None
    line = list(chain.from_iterable(g))
    n = len(line) // 2
    if not n:
        return None
    result = line[:n][::-1] + line[n:-n] + line[-n:][::-1]
    return [result] if len(g) == 1 else [[v] for v in result]


def _quadrant(g, bg, ink):
    h, w = len(g), len(g[0])
    at = [(y, x) for y, row in enumerate(g) for x, v in enumerate(row) if v == ink]
    if h % 2 or w % 2 or len(at) != 1:
        return None
    y, x = at[0]
    return [
        [ink if (i < h // 2) == (y < h // 2) and (j < w // 2) == (x < w // 2) else bg for j in range(w)]
        for i in range(h)
    ]


def _wedge(g, bg, inks, both):
    if len(g) < 2 or any(v != bg for row in g[1:] for v in row):
        return None
    a, b = inks
    swap = {a: b, b: a}
    if any(c not in swap and c != bg for c in g[0]):
        return None
    rows = [list(g[0])]
    width = len(g[0])
    for depth in range(1, len(g)):
        previous = rows[-1]
        row = [bg] * width
        for x in range(depth, width - depth):
            if not both or previous[x + 1] != bg:
                row[x] = swap.get(previous[x - 1], bg)
        rows.append(row)
    return rows


def _shortest(g, bg):
    pairs = []
    for i, row in enumerate(g):
        positions = [x for x, v in enumerate(row) if v != bg]
        if not positions:
            continue
        if len(positions) != 2 or row[positions[0]] != row[positions[1]]:
            return None
        a, b = positions
        pairs.append((b - a, i, a, b))
    if not pairs:
        return None
    out = [list(row) for row in g]
    width = min(p[0] for p in pairs)
    for span, i, a, b in pairs:
        if span == width:
            out[i][a:b] = [out[i][a]] * span
    return out


def _stagger(g, bg, step):
    out = [list(row) for row in g]
    active = [y for y, row in enumerate(g) if any(c != bg for c in row)]
    if len(active) < 2:
        return None
    for y in active[1::2]:
        out[y] = [bg] * len(g[y])
        for x, v in enumerate(g[y]):
            if v != bg:
                if not 0 <= x + step < len(g[y]):
                    return None
                out[y][x + step] = v
    return out


def _components(g, inside):
    h, w = len(g), len(g[0])
    seen = set()
    for i, row in enumerate(g):
        for j, v in enumerate(row):
            if (i, j) in seen or not inside(v):
                continue
            cells = [(i, j)]
            seen.add((i, j))
            border = set()
            for y, x in cells:
                for a, b in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if not (0 <= a < h and 0 <= b < w):
                        border.add(None)
                    elif not inside(g[a][b]):
                        border.add(g[a][b])
                    elif (a, b) not in seen:
                        seen.add((a, b))
                        cells.append((a, b))
            yield cells, border


def _markers(g, bg, body):
    out = [[bg] * len(g[0]) for _ in g]
    for cells, border in _components(g, lambda c: c == body):
        colors = border - {bg, None}
        if len(colors) > 1:
            return None
        ink = next(iter(colors), body)
        for y, x in cells:
            out[y][x] = ink
    return out


def _panels(g, bg):
    # A separating cross splits four panels with a common color inventory.
    h, w = len(g), len(g[0])
    if (
        h % 2 == 0
        or w % 2 == 0
        or min(h, w) < 3
        or any(c != bg for c in g[h // 2])
        or any(row[w // 2] != bg for row in g)
    ):
        return None
    blocks = []
    inventory = Counter()
    for y0 in (0, h // 2 + 1):
        for x0 in (0, w // 2 + 1):
            cells = [(y, x) for y in range(y0, y0 + h // 2) for x in range(x0, x0 + w // 2)]
            counts = Counter(g[y][x] for y, x in cells if g[y][x] != bg)
            inventory |= counts
            blocks.append((cells, counts))
    if inventory.total() != len(blocks[0][0]):
        return None
    result = [list(r) for r in g]
    for cells, counts in blocks:
        missing = inventory - counts
        if len(missing) > 1:
            return None
        for y, x in cells:
            if g[y][x] == bg:
                result[y][x] = next(iter(missing))
    return result


def _legend(g, bg, prefer_rows):
    # A solid two-line color key labels the holes of monochrome outlines.
    keys = []
    for cells, _ in _components(g, lambda c: c != bg):
        yy, xx = zip(*cells)
        h, w = max(yy) - min(yy) + 1, max(xx) - min(xx) + 1
        if h * w != len(cells) or min(h, w) != 2:
            continue
        tile = [row[min(xx) : max(xx) + 1] for row in g[min(yy) : max(yy) + 1]]
        if h > 2 or (w == 2 and not prefer_rows):
            tile = list(zip(*tile))
        src, dst = tile
        if len(set(src)) == len(src) and len(set(src + dst)) > 1:
            keys.append(dict(zip(src, dst, strict=True)))
    if len(keys) != 1:
        return None
    result = [list(row) for row in g]
    for cells, edge in _components(g, lambda c: c == bg):
        if len(edge) == 1:
            ink = keys[0].get(next(iter(edge)))
            if ink is not None:
                for y, x in cells:
                    result[y][x] = ink
    return result


def _links(g, bg):
    """Resolve a one-hop key through the centers of linked frames, erasing unused frames."""
    h, w = len(g), len(g[0])
    directions = ((-1, 0), (1, 0), (0, -1), (0, 1))
    frames = {}
    occupied = set()
    for y, row in enumerate(g):
        for x, center in enumerate(row):
            if center == bg:
                continue
            neighbors = [g[y + dy][x + dx] for dy, dx in directions if 0 <= y + dy < h and 0 <= x + dx < w]
            if len(neighbors) < 3 or len(set(neighbors)) != 1 or neighbors[0] == bg:
                continue
            color = neighbors[0]
            corners = {g[y + i][x + j] for i in (-1, 1) for j in (-1, 1) if 0 <= y + i < h and 0 <= x + j < w}
            if corners not in ({color}, {bg}) or (center == color and corners != {bg}):
                continue
            if color in frames:
                return None
            cells = {
                (a, b)
                for a in range(max(0, y - 1), min(h, y + 2))
                for b in range(max(0, x - 1), min(w, x + 2))
                if g[a][b] != bg
            }
            if cells & occupied:
                return None
            frames[color] = (y, x, cells)
            occupied.update(cells)
    line = {
        (y, x) for y, row in enumerate(g) for x, v in enumerate(row) if v != bg and (y, x) not in occupied
    }
    if len({g[y][x] for y, x in line}) != 1 or len(frames) < 2:
        return None

    def endpoint(y, x):
        for dy, dx in directions:
            a, b = y + 2 * dy, x + 2 * dx
            if (a, b) not in line:
                continue
            # Ignore diagonal shortcuts around an orthogonal turn.
            neighbors = sum(
                (a + i, b + j) in line
                and (i == 0 or j == 0 or ((a + i, b) not in line and (a, b + j) not in line))
                for i in (-1, 0, 1)
                for j in (-1, 0, 1)
                if i or j
            )
            if neighbors == 1:
                return True
        return False

    out = [list(row) for row in g]
    survivors = 0
    for y, x, cells in frames.values():
        if endpoint(y, x) and g[y][x] in frames:
            a, b, _ = frames[g[y][x]]
            out[y][x] = g[a][b]
            survivors += 1
        else:
            for i, j in cells:
                out[i][j] = bg
    return out if survivors == 2 else None


def _candidates(demos):
    yield "reverse_halves", _halves, ()
    source = set.intersection(*(set(chain.from_iterable(g)) for g, _ in demos))
    output = set(chain.from_iterable(row for _, t in demos for row in t))
    if len(output) == 2:
        for bg, ink in permutations(sorted(output)):
            yield "marker_quadrant", _quadrant, (bg, ink)
    for bg in sorted(source):
        yield "complete_panel_inventory", _panels, (bg,)
        yield "linked_frames", _links, (bg,)
        yield "join_shortest_span", _shortest, (bg,)
        for rows in (True, False):
            yield "fill_by_legend", _legend, (bg, rows)
        for body in sorted(source - {bg}):
            yield "component_markers", _markers, (bg, body)
        if bg in output and len(output) == 3:
            for both in (True, False):
                yield "shrinking_diagonals", _wedge, (bg, sorted(output - {bg}), both)
        # Learn an offset from matching occupied rows, including leading blank margins.
        for g, t in demos:
            changed = next(((a, b) for a, b in zip(g, t) if a != b), None)
            if changed:
                starts = [next((i for i, v in enumerate(row) if v != bg), None) for row in changed]
                if None not in starts and starts[0] != starts[1]:
                    yield "stagger_rows", _stagger, (bg, starts[1] - starts[0])
                break


def proposals(demos, query):
    """Return at most three distinct grids supported by all demonstrations."""
    if not _grid(query) or not isinstance(demos, (list, tuple)) or not demos:
        return []
    for pair in demos:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2 or not all(map(_grid, pair)):
            return []
        a, b = pair
        if (len(a), len(a[0])) != (len(b), len(b[0])):
            return []
    examples = [([list(row) for row in a], [list(row) for row in b]) for a, b in demos]
    if all(g == t for g, t in examples):
        return []
    answers = []
    for rule, transform, args in _candidates(examples):
        if all(transform(g, *args) == t for g, t in examples):
            out = transform([list(row) for row in query], *args)
            if out is not None and all(x["output"] != out for x in answers):
                answers.append(dict(rule=rule, output=out))
                if len(answers) == 3:
                    break
    return answers
