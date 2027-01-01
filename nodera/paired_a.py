"""Local transformations inferred from paired grid examples."""

from collections import Counter


def _components(points, diagonal=False):
    pending = set(points)
    while pending:
        group = [pending.pop()]
        for y, x in group:
            for a in range(y - 1, y + 2):
                for b in range(x - 1, x + 2):
                    if (diagonal or y == a or x == b) and (a, b) in pending:
                        group.append((a, b))
                        pending.remove((a, b))
        yield group


def _bounds(points):
    ys, xs = zip(*points)
    return min(ys), min(xs), max(ys), max(xs)


def _palette(g):
    colors = {}
    for i, row in enumerate(g):
        for j, color in enumerate(row):
            colors.setdefault(color, set()).add((i, j))
    return colors


def _crop(g, box):
    a, b, m, n = box
    return [r[b : n + 1] for r in g[a : m + 1]]


def _mode(values):
    return Counter(values).most_common(1)[0][0]


def _edges(box):
    a, b, m, n = box
    for x in range(b, n + 1):
        yield a, x
        yield m, x
    for y in range(a + 1, m):
        yield y, b
        yield y, n


def _join_pieces(g):
    """Lock the solid core in place. Every connector must be shared by two pieces."""
    h, w = len(g), len(g[0])
    colors = _palette(g)
    red = colors.pop(2, set())
    colors.pop(0, None)
    pieces = []
    for c, pixels in colors.items():
        for body in _components(pixels):
            tips = {
                (a, b)
                for y, x in body
                for a, b in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))
                if (a, b) in red
            }
            if not tips:
                return None
            pieces.append((c, body, tips))
    if not 1 <= len(pieces) <= 12:
        return None
    core = next((i for i, (c, _, _) in enumerate(pieces) if c == 4), None)
    if core is None:
        return None
    seen = set()

    def assemble(filled, open_tips, locked, remaining, placements):
        if not remaining:
            if open_tips:
                return None
            result = [[0] * w for _ in range(h)]
            for (y, x), color in filled.items():
                result[y][x] = color
            for y, x in locked:
                result[y][x] = 2
            return result
        if placements in seen or len(seen) >= 2500:
            return None
        seen.add(placements)
        if len(open_tips) > sum(len(pieces[i][2]) for i in remaining):
            return None
        for i in remaining:
            color, body, tips = pieces[i]
            shifts = Counter((y - a, x - b) for y, x in open_tips for a, b in tips)
            for (dy, dx), matches in shifts.most_common():
                if matches < min(2, len(tips)):
                    break
                moved = {(y + dy, x + dx) for y, x in body}
                new_tips = {(y + dy, x + dx) for y, x in tips}
                if moved & (filled.keys() | locked | open_tips) or new_tips & (filled.keys() | locked):
                    continue
                if any(not (0 <= y < h and 0 <= x < w) for y, x in moved | new_tips):
                    continue
                result = assemble(
                    filled | dict.fromkeys(moved, color),
                    open_tips ^ new_tips,
                    locked | (open_tips & new_tips),
                    remaining - {i},
                    placements | {(i, dy, dx)},
                )
                if result is not None:
                    return result
        return None

    color, body, tips = pieces[core]
    return assemble(dict.fromkeys(body, color), tips, set(), set(range(len(pieces))) - {core}, frozenset())


def _stamp_motifs(g):
    """Detect the two framed panels and complete the sparse one using the marked motifs."""
    h, w = len(g), len(g[0])
    panels = []
    for y in range(h - 3):
        for x in range(w - 3):
            c = g[y][x]
            if g[y + 1][x] != c or g[y][x + 1] != c or g[y + 1][x + 1] == c:
                continue
            for v in range(y + 1, h):
                if g[v][x] != c:
                    break
                if v - y < 3 or g[v][x + 1] != c:
                    continue
                for u in range(x + 1, w):
                    if g[y][u] != c or g[v][u] != c:
                        break
                    if u - x < 3 or any(g[r][u] != c for r in range(y + 1, v)):
                        continue
                    inner = _crop(g, (y + 1, x + 1, v - 1, u - 1))
                    ink = Counter(value for row in inner for value in row)
                    bg, amount = ink.most_common(1)[0]
                    if len(ink) > 1 and bg != c and 2 * amount > ink.total():
                        panels.append(
                            ((v - y) * (u - x), (ink.total() - amount) / ink.total(), bg, (y, x, v, u))
                        )
    if len(panels) < 2:
        return None
    dest, source = sorted(sorted(panels, reverse=True)[:2], key=lambda p: p[1])
    _, _, back, box = dest
    result = _crop(g, box)
    a, b, m, n = source[3]
    src = _crop(g, (a + 1, b + 1, m - 1, n - 1))
    pixels = {(i, j) for i, row in enumerate(src) for j, c in enumerate(row) if c != source[2]}
    markers = [
        (i, j, c)
        for i, row in enumerate(result)
        for j, c in enumerate(row)
        if 0 < i < len(result) - 1 and 0 < j < len(row) - 1 and c != back
    ]
    for group in _components(pixels, True):
        for i, j, c in markers:
            anchor = [(y, x) for y, x in group if src[y][x] == c]
            if len(anchor) != 1:
                continue
            ay, ax = anchor[0]
            for y, x in group:
                r, s = y + i - ay, x + j - ax
                if 0 < r < len(result) - 1 and 0 < s < len(result[0]) - 1:
                    result[r][s] = src[y][x]
    return result


def _through_frame(g):
    """Recover the portions of outlined rectangles hidden inside the largest green frame."""
    palette = _palette(g)
    frames = []
    for group in _components(palette.get(3, set())):
        a, b, m, n = _bounds(group)
        if m - a >= 2 and n - b >= 2 and all(g[i][j] == 3 for i, j in _edges((a, b, m, n))):
            frames.append(((m - a) * (n - b), (a, b, m, n)))
    if not frames:
        return None
    _, (a, b, m, n) = max(frames)
    out = _crop(g, (a + 1, b + 1, m - 1, n - 1))
    bg = _mode(v for row in g for v in row)
    visible = {
        (i, j)
        for color, pts in palette.items()
        if color != bg
        for i, j in pts
        if not any(y <= i <= u and x <= j <= v for _, (y, x, u, v) in frames)
    }
    # Two sides of a single outline may be separated by the occluder.
    for component in _components(visible):
        colors = {g[i][j] for i, j in component}
        all_sides = [(i, j) for i, j in visible if g[i][j] in colors]
        shade = {(i + j) % 2: g[i][j] for i, j in all_sides}
        rect = _bounds(all_sides)
        top, left, bottom, right = rect
        # Start the alternating pattern at the upper left. If that corner is
        # hidden, take its starting ink from the opposite visible corner.
        if (top, left) not in visible and (bottom, right) in visible and len(colors) == 2:
            phase = (top + left) % 2
            start = g[bottom][right]
            shade = {phase: start, 1 - phase: next(c for c in colors if c != start)}
        for i, j in _edges(rect):
            if a < i < m and b < j < n:
                out[i - a - 1][j - b - 1] = shade.get((i + j) % 2, g[component[0][0]][component[0][1]])
    return out


def _repair_periods(g):
    """Choose the shortest best-fitting period along each strip's longer axis."""
    out = [row[:] for row in g]
    lines = _palette(g).get(g[1][1], set()) if min(len(g), len(g[0])) > 2 else set()
    for group in _components(lines):
        a, b, m, n = _bounds(group)
        if min(m - a, n - b) < 2:
            continue
        vertical = m - a > n - b
        strip = _crop(g, (a + 1, b + 1, m - 1, n - 1))
        steps = strip if vertical else list(zip(*strip))
        best = None
        for period in range(1, len(steps) // 2 + 1):
            motif = [tuple(_mode(column) for column in zip(*steps[k::period])) for k in range(period)]
            error = sum(c != v for t, row in enumerate(steps) for c, v in zip(row, motif[t % period]))
            if best is None or error < best[0]:
                best = error, motif
        if best is None:
            continue
        motif = best[1]
        for i in range(a + 1, m):
            for j in range(b + 1, n):
                t, k = (i - a - 1, j - b - 1) if vertical else (j - b - 1, i - a - 1)
                out[i][j] = motif[t % len(motif)][k]
    return out


def _transfer_fills(g):
    """Match enclosed regions across two related outlines by relative centroid."""
    palette = _palette(g)
    if len(palette) < 3:
        return None
    bg, edge = sorted(palette, key=lambda c: len(palette[c]), reverse=True)[:2]
    groups = sorted(
        _components(set().union(*(p for c, p in palette.items() if c != bg)), True), key=len, reverse=True
    )
    if len(groups) < 2:
        return None
    target, source = sorted(groups[:2], key=lambda q: sum(g[i][j] != edge for i, j in q))

    def regions(obj, ink=None):
        a, b, m, n = _bounds(obj)
        frame = {(y, x) for y, x in obj if g[y][x] == edge}
        free = {(y, x) for y in range(a, m + 1) for x in range(b, n + 1)} - frame
        if ink is not None:
            free &= palette[ink]
        for region in _components(free):
            if any(y in (a, m) or x in (b, n) for y, x in region):
                continue
            cy = sum(y - a for y, x in region) / len(region) / (m - a)
            cx = sum(x - b for y, x in region) / len(region) / (n - b)
            yield cy, cx, region

    reference = [(y, x, ink) for ink in palette.keys() - {bg, edge} for y, x, _ in regions(source, ink)]
    if not reference:
        return None
    a, b, m, n = _bounds(target)
    result = [[bg] * (n - b + 1) for _ in range(m - a + 1)]
    for i, j in target:
        result[i - a][j - b] = edge
    for y, x, points in regions(target):
        _, _, color = min(reference, key=lambda p: (p[0] - y) ** 2 + (p[1] - x) ** 2)
        for i, j in points:
            result[i - a][j - b] = color
    return result


def _count_regions(g):
    """Restore interrupted straight dividers and count the rooms of each color."""
    colors = _palette(g)
    if len(colors) < 3:
        return None
    bg = max(colors, key=lambda c: len(colors[c]))
    del colors[bg]

    def area(c):
        a, b, m, n = _bounds(colors[c])
        return (m - a + 1) * (n - b + 1)

    noise = max(colors, key=area)
    del colors[noise]
    amounts = []
    for c, points in colors.items():
        a, b, m, n = _bounds(points)
        walls = set(points)
        for i, j in points:
            for dy, dx in [(0, 1), (1, 0)]:
                y, x = i, j
                span = []
                hits = 0
                while y <= m and x <= n and g[y][x] != bg:
                    span.append((y, x))
                    if (y, x) in points:
                        hits += 1
                        if hits >= 3 and 3 * hits >= 2 * len(span):
                            walls.update(span)
                    y += dy
                    x += dx
        gaps = {(y, x) for y in range(a + 1, m) for x in range(b + 1, n)} - walls
        count = sum(1 for _ in _components(gaps))
        amounts.append((count, c))
    width = max(size for size, _ in amounts)
    if not 0 < width <= 30:
        return None
    return [[color] * size + [noise] * (width - size) for size, color in sorted(amounts)]


def _tile_around_anchor(g):
    """Scale the sparse map with the solid glyph, exchanging the two inks."""
    palette = _palette(g)
    bg = max(palette, key=lambda c: len(palette[c]))
    palette.pop(bg)
    if len(palette) != 2:
        return None
    ink, shape = max(
        ((c, pts) for c, p in palette.items() for pts in _components(p)), key=lambda term: len(term[1])
    )
    if len(shape) < 2:
        return None
    other = next(c for c in palette if c != ink)
    markers = palette[ink] - set(shape)
    if len(markers) != 1:
        return None
    y0, x0 = next(iter(markers))
    a, b, m, n = _bounds(shape)
    h, w = m - a + 1, n - b + 1
    result = [[bg] * len(row) for row in g]
    for y, x in markers | palette[other]:
        dy, dx = (y - y0) * h // 2, (x - x0) * w // 2
        for i, j in shape:
            if 0 <= i + dy < len(g) and 0 <= j + dx < len(g[0]):
                result[i + dy][j + dx] = other if g[y][x] == ink else ink
    return result


def _route_symbols(g):
    """Trace each wire straight through bridges and opaque patches, then split the endpoint symbols."""
    h, w = len(g), len(g[0])
    tracks = {8, 9, 5}

    def at(y, x):
        return g[y][x] if 0 <= y < h and 0 <= x < w else None

    dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))
    ends = {}
    for y, row in enumerate(g):
        for x, value in enumerate(row):
            if value != 8:
                continue
            nearby = [(dy, dx) for dy, dx in dirs if at(y + dy, x + dx) in tracks]
            if len(nearby) != 1:
                continue
            dy, dx = nearby[0]
            cy, cx = y - 2 * dy, x - 2 * dx
            if 0 < cy < h - 1 and 0 < cx < w - 1:
                ends[y, x] = cy, cx, dy, dx

    def follow(start):
        y, x = start
        _, _, dy, dx = ends[start]
        visited = set()
        while (y, x, dy, dx) not in visited:
            visited.add((y, x, dy, dx))
            if (y, x) != start and (y, x) in ends:
                return (y, x)
            if at(y + dy, x + dx) not in tracks:
                turns = [(a, b) for a, b in ((dx, dy), (-dx, -dy)) if at(y + a, x + b) in tracks]
                if len(turns) != 1:
                    return None
                dy, dx = turns[0]
            y, x = y + dy, x + dx
        return None

    result = [row[:] for row in g]
    paired = set()

    def connect(start, end):
        if start in paired or end in paired:
            return
        paired.update([start, end])
        y, x, dy, dx = ends[start]
        v, u, _, _ = ends[end]
        color = at(y, x) or at(v, u)
        if not color:
            return
        for a in range(-1, 2):
            for b in range(-1, 2):
                on_axis = abs(a) + abs(b) == 1
                result[y + a][x + b] = color if on_axis else 0
                result[v + a][u + b] = 0 if on_axis else color

    for start, (_, _, dy, dx) in ends.items():
        if dy + dx > 0:
            end = follow(start)
            if end is not None:
                connect(start, end)
    # An elbow behind an opaque rectangle may leave one unmatched pair.
    starts = [p for p, (_, _, dy, dx) in ends.items() if p not in paired and dy + dx > 0]
    targets = [p for p, (_, _, dy, dx) in ends.items() if p not in paired and dy + dx < 0]
    if len(starts) == len(targets) == 1:
        connect(starts[0], targets[0])
    return result


RULES = {
    "01": _join_pieces,
    "04": _stamp_motifs,
    "07": _through_frame,
    "10": _repair_periods,
    "13": _transfer_fills,
    "16": _count_regions,
    "19": _tile_around_anchor,
    "22": _route_symbols,
}
