"""Geometric transformations inferred from paired examples."""

from collections import Counter
from itertools import combinations, islice, product


def _background(grid):
    return Counter(v for row in grid for v in row).most_common(1)[0][0]


def _pixels(grid, bg):
    return {(r, c): v for r, row in enumerate(grid) for c, v in enumerate(row) if v != bg}


def _bounds(points):
    rs, cs = zip(*points)
    return min(rs), min(cs), max(rs), max(cs)


def _box(top, left, bottom, right):
    return product(range(top, bottom + 1), range(left, right + 1))


def _components(points, diagonal=False):
    todo = set(points)
    directions = [
        (i, j) for i, j in product(range(-1, 2), repeat=2) if abs(i) + abs(j) == 1 or (diagonal and (i or j))
    ]
    while todo:
        queue = [min(todo)]
        todo.remove(queue[0])
        for r, c in queue:
            for dr, dc in directions:
                p = r + dr, c + dc
                if p in todo:
                    todo.remove(p)
                    queue.append(p)
        yield set(queue)


def _shift(piece, dr, dc):
    return {(r + dr, c + dc): v for (r, c), v in piece.items()}


def _render(piece, bg):
    if not piece:
        return None
    t, left, b, r = _bounds(piece)
    if b - t >= 30 or r - left >= 30:
        return None
    return [[piece.get((i, j), bg) for j in range(left, r + 1)] for i in range(t, b + 1)]


def trace_boundary(grid):
    """Trace the outside edge of the free area containing the start marker."""
    h, w = len(grid), len(grid[0])
    start = next(((r, c) for r, c in _box(0, 0, h - 1, w - 1) if grid[r][c] == 6), None)
    if start is None:
        return None
    free = {(r, c) for r, c in _box(0, 0, h - 1, w - 1) if grid[r][c] in (6, 8)}
    area = next(region for region in _components(free) if start in region)
    border = set()
    obstacles = set()
    for island in _components(set(_box(0, 0, h - 1, w - 1)) - free, diagonal=True):
        if any(r in (0, h - 1) or c in (0, w - 1) for r, c in island):
            border.update(island)
        if any(p in area for r, c in island for p in _box(r - 1, c - 1, r + 1, c + 1)):
            obstacles.update(island)
    result = [[8] * w for _ in grid]
    for r, c in obstacles:
        result[r][c] = grid[r][c]
    for r, c in area:
        if r in (0, h - 1) or c in (0, w - 1) or any(p in border for p in _box(r - 1, c - 1, r + 1, c + 1)):
            result[r][c] = 7
    result[start[0]][start[1]] = 6
    return result


def _reduce(piece):
    t, left, b, r = _bounds(piece)
    height, width = b + 1 - t, r + 1 - left
    for scale in range(min(height, width), 0, -1):
        if height % scale or width % scale:
            continue
        reduced = {((y - t) // scale, (x - left) // scale): v for (y, x), v in piece.items()}
        if len(reduced) * scale * scale == len(piece) and all(
            reduced[(y - t) // scale, (x - left) // scale] == v for (y, x), v in piece.items()
        ):
            return reduced, scale


def swap_motifs(grid):
    """Exchange two distinct motifs, keeping their shared anchors and individual scales."""
    bg = _background(grid)
    fg = _pixels(grid, bg)
    motifs = {}
    placements = []
    for group in _components(fg, diagonal=True):
        tile, scale = _reduce({p: fg[p] for p in group})
        key = frozenset(tile.items())
        motifs[key] = tile
        t, left, _, _ = _bounds(group)
        placements.append((key, scale, t, left))
    if len(motifs) != 2:
        return None
    first = next(iter(motifs))
    a, b = motifs.values()
    matches = Counter((y - r, x - c) for (r, c), v in a.items() for (y, x), u in b.items() if u == v)
    if not matches:
        return None
    dr, dc = matches.most_common(1)[0][0]
    result = [[bg] * len(row) for row in grid]
    for key, scale, t, left in placements:
        tile = _shift(b, -dr, -dc) if key == first else _shift(a, dr, dc)
        for (r, c), color in tile.items():
            for y, x in _box(
                t + r * scale, left + c * scale, t + (r + 1) * scale - 1, left + (c + 1) * scale - 1
            ):
                if 0 <= y < len(grid) and 0 <= x < len(grid[0]):
                    result[y][x] = color
    return result


def sort_squares(grid):
    """Stack hollow and filled squares in adjacent columns, in reading order."""
    bg = _background(grid)
    fg = _pixels(grid, bg)
    stacks = [[], []]
    size = 0
    for piece in _components(fg):
        t, left, b, r = _bounds(piece)
        if b - t != r - left or (size and b - t + 1 != size):
            return None
        size = b - t + 1
        stacks[len(piece) == size * size].append([row[left : r + 1] for row in grid[t : b + 1]])
    count = max(map(len, stacks))
    if not count or count * size > 30 or size > 15:
        return None
    return [
        sum((col[i][j] if i < len(col) else [bg] * size for col in stacks), [])
        for i in range(count)
        for j in range(size)
    ]


def remove_asymmetry(grid):
    """Keep the largest vertically symmetric subset of each color."""
    bg = _background(grid)
    fg = _pixels(grid, bg)
    result = [[bg] * len(row) for row in grid]
    for v in set(fg.values()):
        points = {p for p in fg if fg[p] == v}
        axes = range(2 * len(grid[0]) - 1)
        axis = max(axes, key=lambda a: sum((r, a - c) in points for r, c in points))
        for r, c in points:
            if (r, axis - c) in points:
                result[r][c] = v
    return result


def carve_blocks(grid):
    """Cut each small color-matched pattern out of its square and crop the collection."""
    bg = _background(grid)
    fg = _pixels(grid, bg)
    blocks = {}
    for piece in _components(fg):
        t, left, b, r = _bounds(piece)
        if (
            b - t == r - left
            and b - t >= 3
            and len(piece) == (b - t + 1) ** 2
            and len({fg[p] for p in piece}) == 1
        ):
            blocks[fg[t, left]] = piece
    if not blocks:
        return None
    drawing = {}
    for value, block in blocks.items():
        t, left, b, r = _bounds(block)
        stamp = {p for p in fg if fg[p] == value and p not in block}
        if not stamp:
            return None
        y, x, _, _ = _bounds(stamp)
        holes = {(i - y + t + 1, j - x + left + 1) for i, j in stamp}
        drawing.update({p: value for p in block - holes})
    t, left, b, r = _bounds(drawing)
    drawing[t - 1, left - 1] = drawing[b + 1, r + 1] = bg
    return _render(drawing, bg)


def fit_keys(grid):
    """Rotate the loose multicolored keys into matching slots at the edge."""
    h, w = len(grid), len(grid[0])
    bg = _background(grid)
    fg = _pixels(grid, bg)
    result = [[bg] * w for _ in grid]
    keys = []
    walls = {}
    for group in _components(fg):
        colors = {fg[p] for p in group}
        if len(colors) > 1:
            keys.append({p: fg[p] for p in group})
            continue
        for r, c in group:
            result[r][c] = fg[r, c]
        for side, edge in ((0, 0), (0, h - 1), (1, 0), (1, w - 1)):
            if any(p[side] == edge for p in group):
                walls.setdefault((side, edge, next(iter(colors))), set()).update(group)
    if not keys or len(keys) > 8:
        return None
    slots = [set(_box(*_bounds(wall))) - wall for wall in walls.values()]
    slots = [s for s in slots if s]
    if len(keys) != len(slots):
        return None
    for slot in slots:
        found = []
        for index, key in enumerate(keys):
            for turns in range(8):
                if turns == 4:
                    key = {(-y, x): v for (y, x), v in key.items()}
                for color in set(key.values()):
                    tip = {p for p, v in key.items() if v == color}
                    if len(tip) != len(slot):
                        continue
                    r, c = min(slot)
                    t, left = min(tip)
                    if {(y - t + r, x - left + c) for y, x in tip} != slot:
                        continue
                    moved = _shift(key, r - t, c - left)
                    if all(0 <= y < h and 0 <= x < w and result[y][x] == bg for y, x in moved):
                        # A reflected key reverses the colors of the two ends.
                        if turns >= 4 and len(set(key.values())) == 2:
                            a, b = sorted(set(key.values()))
                            moved = {p: a + b - v for p, v in moved.items()}
                        found.append((index, moved))
                key = {(x, -y): v for (y, x), v in key.items()}
        if not found:
            return None
        index, moved = found[0]
        keys.pop(index)
        for (y, x), v in moved.items():
            result[y][x] = v
    return result


def _joins(a, b):
    at, al, ab, ar = _bounds(a)
    bt, bl, bb, br = _bounds(b)
    offsets = Counter((r - y, c - x) for (r, c), col in a.items() for (y, x), v in b.items() if col == v)
    for (dr, dc), n in offsets.items():
        if n < 2:
            continue
        t, left, r, s = max(at, bt + dr), max(al, bl + dc), min(ab, bb + dr), min(ar, br + dc)
        if all(a.get((y, x)) == b.get((y - dr, x - dc)) for y, x in _box(t, left, r, s)):
            yield (r - t + 1) * (s - left + 1), n, dr, dc


def assemble_pieces(grid):
    """Align cutouts using the largest rectangular overlaps, including their negative space."""
    bg = _background(grid)
    fg = _pixels(grid, bg)
    pieces = [{p: fg[p] for p in group} for group in _components(fg)]
    if not pieces or len(pieces) > 20:
        return None
    edges = []
    for i, j in combinations(range(len(pieces)), 2):
        for area, count, dy, dx in _joins(pieces[i], pieces[j]):
            edges.append((area, count, i, j, dy, dx))
    edges.sort(reverse=True)
    positioned = {0: (0, 0)}
    drawing = dict(pieces[0])
    while len(positioned) < len(pieces):
        for area, count, i, j, dy, dx in edges:
            if (i in positioned) == (j in positioned):
                continue
            if j in positioned:
                i, j, dy, dx = j, i, -dy, -dx
            r, c = positioned[i]
            new = _shift(pieces[j], r + dy, c + dx)
            if any(p in drawing and drawing[p] != v for p, v in new.items()):
                continue
            positioned[j] = r + dy, c + dx
            drawing.update(new)
            break
        else:
            return None
    return _render(drawing, bg)


def _frames(grid):
    """Enumerate rectangular borders via the lengths of monochrome runs."""
    h, w = len(grid), len(grid[0])
    down = [[1] * w for _ in grid]
    across = [[1] * w for _ in grid]
    for y in reversed(range(h)):
        for x in reversed(range(w)):
            if y + 1 < h and grid[y + 1][x] == grid[y][x]:
                down[y][x] += down[y + 1][x]
            if x + 1 < w and grid[y][x + 1] == grid[y][x]:
                across[y][x] += across[y][x + 1]
    for y, x in _box(0, 0, h - 1, w - 1):
        if not grid[y][x] or down[y][x] < 5 or across[y][x] < 5:
            continue
        for b in range(y + 4, y + down[y][x]):
            for r in range(x + 4, min(x + across[y][x], x + across[b][x])):
                if down[y][r] > b - y:
                    yield y, x, b, r


def _find_panels(grid):
    frames = list(islice(_frames(grid), 401))
    squares = [f for f in frames if f[2] - f[0] == f[3] - f[1]]
    if len(squares) > 100 or len(frames) > 400:
        return None
    # A pair of outer frames encloses two same-sized tiles apiece.
    pairs = {}
    for t, left, b, r in frames:
        inside = [f for f in squares if t < f[0] and left < f[1] and b > f[2] and r > f[3]]
        if len(inside) < 2:
            continue
        size = max(f[2] - f[0] for f in inside)
        group = tuple(f for f in inside if f[2] - f[0] == size)
        if len(group) == 2:
            pairs[group] = size
    for a, b in combinations(pairs, 2):
        if pairs[a] != pairs[b] or set(a) & set(b):
            continue

        def extract(frame):
            t, left, b, r = frame
            return [row[left + 1 : r] for row in grid[t + 1 : b]]

        x, y = map(extract, a)
        u, v = map(extract, b)
        if sum(not any(map(any, m)) for m in (x, y, u, v)) != 1:
            continue
        if not any(map(any, x)) or not any(map(any, y)):
            x, y, u, v = u, v, x, y
        return x, y, u if any(map(any, u)) else v
    return None


def _turn(grid, orientation):
    if orientation >= 4:
        grid = [row[::-1] for row in grid]
    for _ in range(orientation % 4):
        grid = [list(row) for row in zip(*grid[::-1])]
    return grid


def _connect(tile, color):
    result = [row[:] for row in tile]
    for vertical in (False, True):
        for i, row in enumerate(zip(*tile) if vertical else tile):
            marks = [j for j, v in enumerate(row) if v]
            if len(marks) > 1:
                for j in range(marks[0] + 1, marks[-1]):
                    y, x = (j, i) if vertical else (i, j)
                    if not tile[y][x]:
                        result[y][x] = color
    return result


def panel_analogy(grid):
    """Infer the relation in a complete pair, then apply it to the unpaired tile."""
    panels = _find_panels(grid)
    if not panels:
        return None
    a, b, target = panels
    positions = list(_box(0, 0, len(a) - 1, len(a) - 1))
    palette = set(_pixels(target, 0).values())
    if len(palette) == 1 and all(bool(a[y][x]) != bool(b[y][x]) for y, x in positions):
        fill = next(iter(palette))
        return [[0 if v else fill for v in row] for row in target]
    for source, dest in ((a, b), (b, a)):
        for orientation in range(8):
            aligned = _turn(source, orientation)
            mapping = {aligned[y][x]: target[y][x] for y, x in positions}
            if mapping.get(0) != 0 or len(set(mapping.values())) != len(mapping):
                continue
            if all(mapping[aligned[y][x]] == target[y][x] for y, x in positions):
                if set(_pixels(dest, 0).values()) <= mapping.keys():
                    return [[mapping[v] for v in row] for row in _turn(dest, orientation)]
    # When the new pattern is different, infer a drawing operation and its line color.
    for source, dest in ((a, b), (b, a)):
        for color in set(_pixels(dest, 0).values()):
            if _connect(source, color) == dest:
                persistent = (set(_pixels(source, 0).values()) - {color}) & palette
                choices = palette - persistent
                if len(choices) == 1:
                    return _connect(target, next(iter(choices)))
    return None


RULES = {
    "03": trace_boundary,
    "06": panel_analogy,
    "09": swap_motifs,
    "12": sort_squares,
    "15": assemble_pieces,
    "18": fit_keys,
    "21": remove_asymmetry,
    "24": carve_blocks,
}
