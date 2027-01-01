"""Geometric transformations on small integer grids."""

from collections import Counter, defaultdict
from itertools import combinations

_AXES = ((1, 0), (-1, 0), (0, 1), (0, -1))
_NEIGHBORS = _AXES + ((1, 1), (1, -1), (-1, 1), (-1, -1))


def _copy(grid):
    return [row[:] for row in grid]


def _blank(grid, color=0):
    return [[color] * len(grid[0]) for _ in grid]


def _points(grid):
    for r, row in enumerate(grid):
        for c, color in enumerate(row):
            yield r, c, color


def _colors(grid):
    return Counter(color for _, _, color in _points(grid))


def _background(grid):
    return _colors(grid).most_common(1)[0][0]


def _components(points, diagonal=False):
    todo = set(points)
    offsets = _NEIGHBORS if diagonal else _AXES
    groups = []
    for start in sorted(todo):
        if start not in todo:
            continue
        part = {start}
        todo.remove(start)
        work = [start]
        while work:
            r, c = work.pop()
            for dr, dc in offsets:
                nxt = r + dr, c + dc
                if nxt in todo:
                    part.add(nxt)
                    todo.remove(nxt)
                    work.append(nxt)
        groups.append(part)
    return groups


def _box(part):
    rows, cols = zip(*part)
    return min(rows), min(cols), max(rows), max(cols)


def _rotate(part):
    return {(c, -r) for r, c in part}


def _normalize(part):
    r0, c0, _, _ = _box(part)
    return frozenset((r - r0, c - c0) for r, c in part)


def _rotation_key(part):
    variants = []
    for _ in range(4):
        variants.append(tuple(sorted(_normalize(part))))
        part = _rotate(part)
    return min(variants)


def _crosses(grid):
    out = _copy(grid)
    for r in range(1, len(grid) - 1):
        for c in range(1, len(grid[0]) - 1):
            if grid[r][c] == 4 and all(grid[r + i][c + j] == 4 for i, j in _AXES):
                out[r][c] = 8
                for i, j in _AXES:
                    out[r + i][c + j] = 8
    return out


def _attach(grid):
    bg = _background(grid)
    out = _blank(grid, bg)
    parts = _components(((r, c) for r, c, v in _points(grid) if v != bg), True)
    hub = max(parts, key=lambda p: len({grid[r][c] for r, c in p}))
    for r, c in hub:
        out[r][c] = grid[r][c]
    top, left, bottom, right = _box(hub)
    for part in parts:
        if part == hub:
            continue
        r, c = min(part)
        color = grid[r][c]
        anchor = {(i, j) for i, j in hub if grid[i][j] == color}
        if not anchor:
            continue
        ar, ac = min(anchor)
        dr = (ar == bottom) - (ar == top)
        dc = (ac == right) - (ac == left)
        for _ in range(4):
            near = min(i * dr + j * dc for i, j in part)
            edge = {(i, j) for i, j in part if i * dr + j * dc == near}
            a, b, y, x = _box(part)
            f, g, m, n = _box(edge)
            if _normalize(edge) == _normalize(anchor) and (a + y == f + m if dc else b + x == g + n):
                er, ec = min(edge)
                for i, j in part:
                    out[i + ar + dr - er][j + ac + dc - ec] = color
                break
            part = _rotate(part)
    return out


def _outlines(grid):
    out = _copy(grid)
    dots = defaultdict(set)
    for r, c, color in _points(grid):
        if color:
            dots[color].add((r, c))
    for color, part in dots.items():
        outline = set(part)
        degree = Counter()
        pairs = sorted(combinations(sorted(part), 2), key=lambda p: sum((i - j) ** 2 for i, j in zip(*p)))
        for (r, c), (y, x) in pairs:
            dr, dc = y - r, x - c
            if dr and dc and abs(dr) != abs(dc):
                continue
            if max(degree[r, c], degree[y, x]) >= 2:
                continue
            degree[r, c] += 1
            degree[y, x] += 1
            n = max(abs(dr), abs(dc))
            outline.update((r + k * dr // n, c + k * dc // n) for k in range(n + 1))
        for r, c in outline:
            out[r][c] = color
        if len(part) < 2:
            continue
        for r, c in part:
            for dr, dc in _NEIGHBORS:
                a, b = r + dr, c + dc
                if 0 <= a < len(grid) and 0 <= b < len(grid[0]):
                    mark = grid[a][b]
                    if mark and len(dots[mark]) == 1:
                        for i, j in outline:
                            y, x = i + dr, j + dc
                            if 0 <= y < len(grid) and 0 <= x < len(grid[0]) and not out[y][x]:
                                out[y][x] = mark
    return out


def _chain(grid):
    bg = grid[0][0]
    order = [v for v in grid[-2] if v != bg]
    frame = grid[1][1]
    centers = []
    for area in _components((r, c) for r, c, v in _points(grid) if v == frame):
        r0, c0, r1, c1 = _box(area)
        core = {(r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1) if (r, c) not in area}
        if core:
            r, c = min(core)
            centers.append((grid[r][c], _box(area), _box(core)))

    def between(a, b):
        _, (r0, c0, r1, c1), (i, j, k, end_col) = a
        _, (y0, x0, y1, x1), (u, v, w, z) = b
        if (i, k) == (u, w):
            return [(r, c) for c in range(min(c1, x1) + 1, max(c0, x0)) for r in range(i, k + 1)]
        if (j, end_col) == (v, z):
            return [(r, c) for r in range(min(r1, y1) + 1, max(r0, y0)) for c in range(j, end_col + 1)]
        return []

    links = {}
    for a, b in combinations(range(len(centers)), 2):
        gap = between(centers[a], centers[b])
        if gap and all(grid[r][c] == bg for r, c in gap):
            links[a, b] = links[b, a] = gap
    paths = [()]
    for v in order:
        paths = [
            path + (i,)
            for path in paths
            for i, node in enumerate(centers)
            if node[0] == v and i not in path and (not path or (path[-1], i) in links)
        ][:1000]
    if not paths:
        return None
    out = _copy(grid)
    for a, b in zip(paths[0], paths[0][1:]):
        for r, c in links[a, b]:
            out[r][c] = centers[a][0]
    return out


def _split(grid):
    h, w = len(grid), len(grid[0])
    out = _blank(grid, 1)
    figure = {(r, c) for r, c, v in _points(grid) if v == 7}
    marks = [(r, c) for r, c, v in _points(grid) if v == 2]
    vertical = next(((r, c) for r, c in marks if r in (0, h - 1)), None)
    horizontal = next(((r, c) for r, c in marks if c in (0, w - 1)), None)
    pieces = defaultdict(set)
    for r, c in figure:
        if (vertical and c == vertical[1]) or (horizontal and r == horizontal[0]):
            out[r][c] = 7
            continue
        rs = (r > horizontal[0]) if horizontal else (vertical[0] > 0)
        cs = (c > vertical[1]) if vertical else (horizontal[1] > 0)
        if len(marks) == 2 and rs != (vertical[0] > 0) and cs != (horizontal[1] > 0):
            continue
        pieces[rs, cs].add((r, c))
    for (down, right), part in pieces.items():
        r0, c0, r1, c1 = _box(part)
        for r, c in part:
            out[r + (h - 1 - r1 if down else -r0)][c + (w - 1 - c1 if right else -c0)] = 7
    for r, c in marks:
        dr, dc = (r == 0) - (r == h - 1), (c == 0) - (c == w - 1)
        length = max((i - r) * dr + (j - c) * dc for i, j in figure if (i - r) * dc == (j - c) * dr)
        for k in range(length):
            i, j = r + k * dr, c + k * dc
            if out[i][j] != 7:
                out[i][j] = 2
    return out


def _align(grid):
    bg = _background(grid)
    out = _blank(grid, bg)
    h, w = len(grid), len(grid[0])
    areas = _components((r, c) for r, c, v in _points(grid) if v != bg)
    targets = {}
    for area in areas:
        if len(area) == 1:
            r, c = min(area)
            if (h > w and r in (0, h - 1)) or (w >= h and c in (0, w - 1)):
                targets[grid[r][c]] = (r, c)
    for area in areas:
        guide = next(
            (
                (r, c)
                for r, c in sorted(area)
                if grid[r][c] in targets
                and (len(area) == 1 or sum(grid[i][j] == grid[r][c] for i, j in area) == 1)
            ),
            None,
        )
        if guide is None:
            continue
        r, c = guide
        y, x = targets[grid[r][c]]
        dr, dc = (0, x - c) if h > w else (y - r, 0)
        # A completely enclosed marker slides diagonally toward its guide.
        if all((r + i, c + j) in area for i, j in _NEIGHBORS):
            distance = min(abs(y - r), abs(x - c))
            dr = distance * ((y > r) - (y < r))
            dc = distance * ((x > c) - (x < c))
        for i, j in area:
            if 0 <= i + dr < h and 0 <= j + dc < w:
                out[i + dr][j + dc] = grid[i][j]
    return out


def _twins(grid):
    bg = _background(grid)
    out = _blank(grid, bg)
    parts = _components(((r, c) for r, c, v in _points(grid) if v != bg), True)
    keys = Counter(_rotation_key(part) for part in parts)
    for part in parts:
        r0, _, r1, _ = _box(part)
        dr = -r0 if keys[_rotation_key(part)] > 1 else len(grid) - 1 - r1
        for r, c in part:
            out[r + dr][c] = grid[r][c]
    return out


def _panel(grid):
    bg = _background(grid)
    parts = [
        p
        for color in _colors(grid)
        if color != bg
        for p in _components((r, c) for r, c, v in _points(grid) if v == color)
    ]
    panel = max(parts, key=len)
    r0, c0, r1, c1 = _box(panel)
    out = [row[c0 : c1 + 1] for row in grid[r0 : r1 + 1]]
    palette = defaultdict(Counter)
    for part in parts:
        if part != panel:
            r, c = min(part)
            palette[_rotation_key(part)][grid[r][c]] += 1
    holes = _components((r, c) for r, c, v in _points(out) if v == bg)
    for hole in holes:
        votes = palette[_rotation_key(hole)]
        if votes:
            color = votes.most_common(1)[0][0]
            for r, c in hole:
                out[r][c] = color
    return out


def _turn(grid):
    dots = {(r, c) for r, c, v in _points(grid) if v}
    choices = []
    for axis in (0, 1):
        for i in range(1, len(grid) - 1):
            if all(p[axis] != i for p in dots):
                before = {p for p in dots if p[axis] < i}
                after = dots - before
                if before and after:
                    large = max((before, after), key=len)
                    r0, c0, r1, c1 = _box(large)
                    if r1 - r0 == c1 - c0:
                        choices.append(large)
    part = max(choices, key=len)
    r0, c0, r1, c1 = _box(part)
    side = r1 - r0 + 1
    angles = Counter(grid[r][c] for r, c in dots - part)
    out = [[0] * side for _ in range(side)]
    for r, c in part:
        v = grid[r][c]
        i, j = r - r0, c - c0
        for _ in range(angles[v] % 4):
            i, j = j, side - 1 - i
        out[i][j] = v
    return out


def _sink(grid):
    bg = grid[0][0]
    bins = {}
    for i, row in enumerate(grid):
        if row[0] == row[-1] != bg and row[1] != row[0] and len(set(row[1:-1])) == 1:
            bins[row[1]] = (i, row[0])
    first = next(i for i, row in enumerate(grid) if row[0] != bg)
    out = _blank(grid, bg)
    out[first:] = _copy(grid[first:])
    for v, (bottom, color) in bins.items():
        parts = _components((r, c) for r, c, z in _points(grid[:first]) if z == v)
        for part in parts:
            shift = bottom - _box(part)[2]
            for r, c in part:
                out[r + shift][c] = color
    return out


def _rays(grid):
    out = _copy(grid)
    h, w = len(grid), len(grid[0])
    for r, c, v in _points(grid):
        if v != 1 or min(r, c, h - r - 1, w - c - 1) < 2:
            continue
        ring = {grid[r + i][c + j] for i in range(-2, 3) for j in range(-2, 3) if abs(i) + abs(j) == 2}
        if len(ring) != 1 or 1 in ring or 0 in ring:
            continue
        for dr in (-1, 1):
            for dc in (-1, 1):
                line = [(r + i * dr, c + (4 - i) * dc) for i in (1, 2, 3)]
                line = [(y, x) for y, x in line if 0 <= y < h and 0 <= x < w]
                if len(line) < 2:
                    continue
                color = grid[line[0][0]][line[0][1]]
                if color == 1 or any(grid[y][x] != color for y, x in line):
                    continue
                for y, x in line:
                    if abs(y - r) == 2:
                        continue
                    while 0 <= y < h and 0 <= x < w:
                        out[y][x] = color
                        y, x = y + dr, x + dc
    return out


def _fill(grid):
    bg = _background(grid)
    h, w = len(grid), len(grid[0])
    # A two-column key assigns a paint color and layer order to each
    # pair of corner marks. The first entry is the top layer.
    options = []
    for c in range(w - 1):
        for r in range(h):
            if grid[r][c] == bg or (r and grid[r - 1][c] != bg):
                continue
            entries = {}
            for i in range(r, h):
                v = grid[i][c]
                if v == bg or v in entries:
                    break
                entries[v] = grid[i][c + 1]
            if len(entries) < 2:
                continue
            shapes = []
            for color, paint in entries.items():
                part = {
                    (y, x)
                    for y, x, v in _points(grid)
                    if v == color and not (r <= y < r + len(entries) and c <= x <= c + 1)
                }
                if len(part) in (4, 6):
                    y0, x0, y1, x1 = _box(part)
                    if y0 == y1 or x0 == x1:
                        continue
                    shapes.append((part, color, paint))
            options.append(((len(shapes), len(entries), r, -c), shapes))
    _, shapes = max(options, key=lambda item: item[0])
    out = _copy(grid)
    for part, color, paint in reversed(shapes):
        y0, x0, y1, x1 = _box(part)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                out[y][x] = color if (y, x) in part and len(part) > 4 else (paint or bg)
    return out


def _stamp(grid):
    out = _blank(grid)
    h, w = len(grid), len(grid[0])
    glyphs = _components(((r, c) for r, c, v in _points(grid) if v == 8), True)
    source_shapes = []
    used = set()
    for part in glyphs:
        y0, x0, y1, x1 = _box(part)
        for dr, dc in _AXES:
            r = (y0 + y1) // 2 if dc else (y1 if dr > 0 else y0)
            c = (x0 + x1) // 2 if dr else (x1 if dc > 0 else x0)
            y, x = r + dr, c + dc
            i, j = y + dr, x + dc
            if not (0 <= i < h and 0 <= j < w):
                continue
            paint, source = grid[y][x], grid[i][j]
            if paint in (0, 8) or source in (0, 8):
                continue
            used.update(((y, x), (i, j)))
            source_shapes.append((source, paint, [(a - r, b - c) for a, b in part]))
            break
    for source, paint, offsets in source_shapes:
        for r, c, v in _points(grid):
            if v != source or (r, c) in used:
                continue
            for dr, dc in offsets:
                i, j = r + dr, c + dc
                if 0 <= i < h and 0 <= j < w:
                    out[i][j] = paint
    return out


def _gravity(grid):
    out = [grid[0][:]] + [[0 if v in grid[0] else v for v in row] for row in grid[1:]]
    width = len(grid[0])
    # Where a removed crossbeam ran between surviving supports, carry the
    # upright through the joint before letting unsupported spans fall.
    for r in range(2, len(grid) - 1):
        for c in range(1, width - 1):
            if grid[r][c] and not out[r][c] and out[r - 1][c] and not grid[r + 1][c]:
                left = right = c
                while left and grid[r][left - 1] == grid[r][c]:
                    left -= 1
                while right + 1 < width and grid[r][right + 1] == grid[r][c]:
                    right += 1
                if left and right + 1 < width and out[r][left - 1] and out[r][right + 1]:
                    out[r][c] = out[r - 1][c]
    for _ in range(len(out)):
        moved = False
        for r in range(len(out) - 2, 0, -1):
            current, below = out[r : r + 2]
            for c, v in enumerate(current):
                if not v or below[c]:
                    continue
                a = b = c
                while a and current[a - 1] and not below[a - 1]:
                    a -= 1
                while b + 1 < width and current[b + 1] and not below[b + 1]:
                    b += 1
                if a and current[a - 1] and b + 1 < width and current[b + 1]:
                    continue
                for i in range(a, b + 1):
                    below[i] = current[i]
                    current[i] = 0
                moved = True
        if not moved:
            break
    return out


def _filter(grid):
    out = _copy(grid)
    key = {v for row in grid[:3] for v in row[:3]} - {7}
    for part in _components((r, c) for r, c, v in _points(grid) if v != 7 and (r > 3 or c > 3)):
        if key <= {grid[r][c] for r, c in part}:
            for r, c in part:
                out[r][c] = 7
    return out


def _patch(grid):
    clean = _copy(grid)
    h, w = len(grid), len(grid[0])
    colors = set(_colors(grid)) - {0}
    for r, c, v in _points(grid):
        neighbors = Counter(grid[r + i][c + j] for i, j in _NEIGHBORS if 0 <= r + i < h and 0 <= c + j < w)
        for i, j in ((0, 1), (1, 0)):
            if 0 <= r - i and r + i < h and 0 <= c - j and c + j < w:
                side = grid[r - i][c - j]
                if side == clean[r - i][c - j] == grid[r + i][c + j] != v and neighbors[side] >= 5:
                    clean[r][c] = side
        if v and not neighbors[v]:
            clean[r][c] = 0
    out = _copy(clean)
    for r, c, v in _points(clean):
        if v and not grid[r][c]:
            other = next(iter(colors - {v}))
            for dr, dc in _NEIGHBORS:
                if 0 <= r + dr < h and 0 <= c + dc < w and out[r + dr][c + dc] != 8:
                    out[r + dr][c + dc] = other
            out[r][c] = 8
    return out


def _hole_count(part):
    r0, c0, r1, c1 = _box(part)
    spaces = _components((r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1) if (r, c) not in part)
    return sum(all(r0 < r < r1 and c0 < c < c1 for r, c in space) for space in spaces)


def _holes(grid):
    out = _copy(grid)
    palette = {}
    for color in _colors(grid):
        if color in (0, 5):
            continue
        for part in _components((r, c) for r, c, v in _points(grid) if v == color):
            r0, c0, r1, c1 = _box(part)
            if min(r1 - r0, c1 - c0) == 2:
                palette[_hole_count(part)] = color
    for part in _components((r, c) for r, c, v in _points(grid) if v == 5):
        color = palette.get(_hole_count(part), 0)
        for r, c in part:
            out[r][c] = color
    return out


def _decode(grid):
    bg = _background(grid)
    y0, x0, y1, x1 = _box({(r, c) for r, c, v in _points(grid) if v == 5})
    out = [row[x0 : x1 + 1] for row in grid[y0 : y1 + 1]]
    blocks = _components((r, c) for r, c, v in _points(out) if v not in (5, bg))
    palette = {}
    arrows = set()
    for r in range(len(grid) - 2):
        for c in range(len(grid[0]) - 3):
            a, b = grid[r][c], grid[r][c + 3]
            if a == b or bg in (a, b):
                continue
            if grid[r][c : c + 4] == grid[r + 2][c : c + 4] == [a, a, b, b] and grid[r + 1][c : c + 4] == [
                a,
                a,
                a,
                b,
            ]:
                palette[a] = b
                arrows.update((i, j) for i in range(r, r + 3) for j in range(c, c + 4))
    for color, paint in palette.items():
        pieces = _components(
            (
                (r, c)
                for r, c, v in _points(grid)
                if v == color and (r, c) not in arrows and not (y0 <= r <= y1 and x0 <= c <= x1)
            ),
            True,
        )
        glyph = _normalize(max(pieces, key=len))
        for block in blocks:
            r, c = min(block)
            if grid[r + y0][c + x0] != color:
                continue
            for i, j in block:
                out[i][j] = paint if (i - r, j - c) in glyph else bg
    return out


RULES = {
    "01": _crosses,
    "04": _attach,
    "07": _outlines,
    "10": _chain,
    "13": _split,
    "16": _align,
    "19": _twins,
    "22": _panel,
    "25": _turn,
    "28": _sink,
    "31": _rays,
    "34": _fill,
    "37": _stamp,
    "40": _gravity,
    "43": _filter,
    "46": _patch,
    "49": _holes,
    "52": _decode,
}
