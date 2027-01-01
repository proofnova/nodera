"""Grid transformations interpreted from lesson C."""

from collections import Counter, deque
from functools import wraps
from itertools import product

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _checked(rule):
    @wraps(rule)
    def transform(grid):
        if not isinstance(grid, list) or not 1 <= len(grid) <= 30:
            return None
        if not isinstance(grid[0], list) or not 1 <= len(grid[0]) <= 30:
            return None
        if any(
            not isinstance(row, list)
            or len(row) != len(grid[0])
            or any(type(v) is not int or not 0 <= v <= 9 for v in row)
            for row in grid
        ):
            return None
        return rule(grid)

    return transform


def _cells(grid):
    return product(range(len(grid)), range(len(grid[0])))


def _inside(grid, r, c):
    return 0 <= r < len(grid) and 0 <= c < len(grid[0])


def _components(grid, colors=None):
    """Flood fill selected cells, or partition by color when no palette is supplied."""
    seen = set()
    for r, c in _cells(grid):
        if (r, c) in seen:
            continue
        palette = {grid[r][c]} if colors is None else colors
        if grid[r][c] not in palette:
            continue
        points = [(r, c)]
        seen.add((r, c))
        for i, j in points:
            for dr, dc in _DIRECTIONS:
                p = i + dr, j + dc
                if p not in seen and _inside(grid, *p) and grid[p[0]][p[1]] in palette:
                    seen.add(p)
                    points.append(p)
        yield points


def _bounds(points):
    rows, cols = zip(*points)
    return min(rows), min(cols), max(rows), max(cols)


@_checked
def invert_rows(grid):
    out = []
    for row in grid:
        signals = Counter(v for v in row if v in (4, 6, 8))
        if not signals:
            signals = Counter(v for v in row if v not in (0, 7))
        if not signals:
            return None
        signal = signals.most_common(1)[0][0]
        out.append([0 if v == signal else signal for v in row])
    return out


def _tile_search(tiles, anchor, height, width, fixed_r, fixed_c, border, best, budget):
    """Fit distinct rectangular tiles in reading order with the corner tile fixed."""
    counts = Counter(tiles)
    kinds = list(counts)
    area = height * width
    full = (1 << area) - 1
    board = [[None] * width for _ in range(height)]
    shapes = {}
    for tile in kinds + [anchor]:
        h, w = len(tile), len(tile[0])
        if h > height or w > width:
            return
        mask = sum(((1 << w) - 1) << (width * i) for i in range(h))
        edges = tile[0], tile[-1], tuple(row[0] for row in tile), tuple(row[-1] for row in tile)
        shapes[tile] = h, w, mask, tuple(all(v == border for v in edge) for edge in edges)

    def fits(tile, r, c):
        h, w, _, edges = shapes[tile]
        return (
            0 <= r <= height - h
            and 0 <= c <= width - w
            and (r or edges[0])
            and (r + h < height or edges[1])
            and (c or edges[2])
            and (c + w < width or edges[3])
        )

    if not fits(anchor, fixed_r, fixed_c):
        return

    def place(tile, r, c, erase=False):
        w = len(tile[0])
        for i, row in enumerate(tile, r):
            board[i][c : c + w] = [None] * w if erase else row

    def score(tile, r, c):
        h, w = len(tile), len(tile[0])
        matches = 0
        if r:
            matches += sum(board[r - 1][c + j] == v for j, v in enumerate(tile[0]))
        if r + h < height:
            matches += sum(board[r + h][c + j] == v for j, v in enumerate(tile[-1]))
        if c:
            matches += sum(board[r + i][c - 1] == row[0] for i, row in enumerate(tile))
        if c + w < width:
            matches += sum(board[r + i][c + w] == row[-1] for i, row in enumerate(tile))
        return matches

    # Half the sum of tile perimeters less half the outer perimeter gives the
    # total number of shared cell edges, an upper bound on the agreement score.
    upper = sum(len(t) + len(t[0]) for t in tiles + [anchor]) - height - width
    place(anchor, fixed_r, fixed_c)

    def visit(occupied, matches):
        if budget[0] <= 0 or best[0] >= upper:
            return
        if occupied == full:
            if matches > best[0]:
                best[:] = [matches, [row[:] for row in board]]
            return
        free = full ^ occupied
        pos = (free & -free).bit_length() - 1
        r, c = divmod(pos, width)
        options = []
        for idx, tile in enumerate(kinds):
            budget[0] -= 1
            if budget[0] < 0:
                return
            if counts[tile] and fits(tile, r, c):
                mask = shapes[tile][2] << pos
                if not mask & occupied:
                    options.append((-score(tile, r, c), idx, mask))
        for cost, idx, mask in sorted(options):
            if budget[0] <= 0 or best[0] >= upper:
                return
            tile = kinds[idx]
            counts[tile] -= 1
            place(tile, r, c)
            visit(occupied | mask, matches - cost)
            place(tile, r, c, erase=True)
            counts[tile] += 1

    visit(shapes[anchor][2] << (fixed_r * width + fixed_c), 0)


@_checked
def assemble_frame(grid):
    marks = {(r, c) for r, c in _cells(grid) if grid[r][c] == 4}
    if len(marks) != 3:
        return None
    top, left, bottom, right = _bounds(marks)
    if bottom - top != 1 or right - left != 1:
        return None
    mr, mc = (set(product((top, bottom), (left, right))) - marks).pop()
    border = grid[mr][mc]
    if border == 8:
        return None
    tiles = []
    anchor = None
    area = 0
    for points in _components(grid, set(range(10)) - {8, 4}):
        r, c, b, e = _bounds(points)
        if (b - r + 1) * (e - c + 1) != len(points):
            return None
        area += len(points)
        tile = tuple(tuple(row[c : e + 1]) for row in grid[r : b + 1])
        if (mr, mc) in points:
            anchor, ar, ac = tile, r, c
        else:
            tiles.append(tile)
    if anchor is None or len(tiles) > 80:
        return None
    best = [-1, None]
    budget = [60000]
    origin = None
    for height in range(1, len(grid) + 1):
        if area % height:
            continue
        width = area // height
        r = mr if mr == bottom else mr - height + 1
        c = mc if mc == right else mc - width + 1
        if not _inside(grid, r, c) or not _inside(grid, r + height - 1, c + width - 1):
            continue
        previous = best[0]
        _tile_search(tiles, anchor, height, width, ar - r, ac - c, border, best, budget)
        if best[0] > previous:
            origin = r, c
    if origin is None:
        return None
    r, c = origin
    out = [[8] * len(grid[0]) for _ in grid]
    for i, row in enumerate(best[1], r):
        out[i][c : c + len(row)] = row
    return out


@_checked
def pack_ones(grid):
    markers = [(r, c) for r, c in _cells(grid) if grid[r][c] == 8]
    if len(markers) != 1:
        return None
    r, c = markers[0]
    h, w = len(grid), len(grid[0])
    horizontal = c in (0, w - 1)
    if horizontal == (r in (0, h - 1)):
        return None
    reverse = (c if horizontal else r) != 0
    out = [[0] * w for _ in grid]
    for i in range(h if horizontal else w):
        line = [(i, j) if horizontal else (j, i) for j in range(w if horizontal else h)]
        if reverse:
            line.reverse()
        n = sum(grid[a][b] == 1 for a, b in line)
        values = [1] * n
        if line[0] == (r, c):
            values = [8] + values + [9] * n
        for (a, b), v in zip(line, values):
            out[a][b] = v
    return out


@_checked
def select_bars(grid):
    h, w = len(grid), len(grid[0])
    selectors, groups = [], {}
    for c in range(w):
        color = grid[0][c]
        if color:
            n = 1
            while n < h and grid[n][c] == color:
                n += 1
            selectors.append((color, n))
        cap = grid[-1][c]
        if cap:
            start = h - 1
            while start and grid[start - 1][c]:
                start -= 1
            if (
                h - start >= 3
                and grid[start][c] == cap
                and all(grid[i][c] != cap for i in range(start + 1, h - 1))
            ):
                groups.setdefault(cap, []).append((start, c))
    if not selectors or not groups:
        return None
    out = [row[:] for row in grid]
    for color, rank in selectors:
        bars = sorted(groups.get(color, ()))
        if rank > len(bars):
            return None
        start, c = bars[rank - 1]
        for r in range(start, h):
            out[r][c] = color
    return out


@_checked
def diagonal_stamps(grid):
    if not any(7 in row for row in grid):
        return None
    out = [row[:] for row in grid]
    found = False
    for color, ink, sign in ((5, 4, 1), (2, 3, -1)):
        for r, c in product(range(len(grid) - 1), range(len(grid[0]) - 1)):
            square = list(product((r, r + 1), (c, c + 1)))
            missing = [(a, b) for a, b in square if grid[a][b] != color]
            if len(missing) != 1:
                continue
            found = True
            i, j = missing[0]
            dr, dc = sign * (2 * (i - r) - 1), sign * (2 * (j - c) - 1)
            for a, b in square:
                if (a, b) == (i, j):
                    continue
                x, y = a + dr, b + dc
                if _inside(grid, x, y) and grid[x][y] == 7:
                    out[x][y] = ink
    return out if found else None


@_checked
def sort_heights(grid):
    h, w = len(grid), len(grid[0])
    mid = h // 2
    if h % 2 == 0 or 6 not in grid[mid]:
        return None
    bars, heights = [], []
    out = [row[:] for row in grid]
    for c in range(w):
        color = grid[mid][c]
        if color in (6, 8):
            continue
        start = end = mid
        while start and grid[start - 1][c] == color:
            start -= 1
        while end + 1 < h and grid[end + 1][c] == color:
            end += 1
        if (end - start) % 2:
            return None
        bars.append((c, color))
        heights.append(end - start + 1)
        for r in range(start, end + 1):
            out[r][c] = 8
    if not bars:
        return None
    for (c, color), size in zip(bars, sorted(heights)):
        for r in range(mid - size // 2, mid + size // 2 + 1):
            out[r][c] = color
    return out


@_checked
def marker_path(grid):
    n = len(grid)
    if n != len(grid[0]) or n < 2:
        return None
    counts = Counter(v for row in grid for v in row)
    if len(counts) != 2 or 1 not in counts.values():
        return None
    r, c = next((i, j) for i, j in _cells(grid) if counts[grid[i][j]] == 1)
    out = [row[:] for row in grid]
    for i in range(n):
        out[i][c] = 1
        if (i < c) == bool(r % 2):
            out[0][i] = 1
        else:
            out[-1][i] = 1
    out[r][c] = grid[r][c]
    return out


def _motion(grid, core):
    r0, c0, r1, c1 = _bounds(core)
    if len(core) != (r1 - r0 + 1) * (c1 - c0 + 1):
        return None
    r0, c0, r1, c1 = r0 - 1, c0 - 1, r1 + 1, c1 + 1
    if not _inside(grid, r0, c0) or not _inside(grid, r1, c1):
        return None
    rectangle = set(product(range(r0, r1 + 1), range(c0, c1 + 1)))
    rim = rectangle.difference(core)
    candidates = []
    for dr, dc in _DIRECTIONS:
        if dr:
            edge = [(r0 if dr < 0 else r1, c) for c in range(c0, c1 + 1)]
        else:
            edge = [(r, c0 if dc < 0 else c1) for r in range(r0, r1 + 1)]
        # A full strip may adjoin the zero frame or form its leading edge.
        if all(grid[r][c] == 0 for r, c in rim):
            strip = [(r + dr, c + dc) for r, c in edge]
        elif all(grid[r][c] == (9 if (r, c) in edge else 0) for r, c in rim):
            strip = edge
        else:
            continue
        if not all(_inside(grid, r, c) and grid[r][c] == 9 for r, c in strip):
            continue
        for distance in range(1, max(len(grid), len(grid[0]))):
            line = [(r + distance * dr, c + distance * dc) for r, c in strip]
            if not all(_inside(grid, r, c) for r, c in line):
                break
            colors = {grid[r][c] for r, c in line}
            if colors == {9}:
                candidates.append((dr, dc, distance, rectangle.union(strip)))
            if colors != {6}:
                break
    if len(candidates) != 1:
        return None
    dr, dc, distance, block = candidates[0]
    # In the rotated frame the down and right axes are (-dr,-dc) and (dc,-dr).
    fuel = sorted(
        ((r, c) for r, c in core if grid[r][c] == 5),
        key=lambda p: (-p[0] * dr - p[1] * dc, p[0] * dc - p[1] * dr),
    )
    steps = min(len(fuel), distance)
    spent = set(fuel[:steps])
    moved = {(r + steps * dr, c + steps * dc): (7 if (r, c) in spent else grid[r][c]) for r, c in block}
    return block, moved


@_checked
def slide_blocks(grid):
    vacated, new = set(), {}
    for core in _components(grid, {5, 7}):
        motion = _motion(grid, core)
        if motion is None:
            return None
        block, moved = motion
        if vacated.intersection(block) or any(p in new and new[p] != v for p, v in moved.items()):
            return None
        vacated.update(block)
        new.update(moved)
    if not new:
        return None
    out = [row[:] for row in grid]
    for r, c in vacated:
        out[r][c] = 6
    for (r, c), v in new.items():
        out[r][c] = v
    return out


@_checked
def alternate_regions(grid):
    if {v for row in grid for v in row} != {2, 7} or grid[-1][0] != 7:
        return None
    regions = list(_components(grid, {7}))
    labels = [[None] * len(grid[0]) for _ in grid]
    for k, region in enumerate(regions):
        for r, c in region:
            labels[r][c] = k
    adjacent = [set() for _ in regions]
    for lines in (labels, zip(*labels)):
        for line in lines:
            previous = None
            for k in line:
                if k is None:
                    continue
                if previous is not None and previous != k:
                    adjacent[previous].add(k)
                    adjacent[k].add(previous)
                previous = k
    start = labels[-1][0]
    colors = {start: 5}
    pending = deque([start])
    while pending:
        k = pending.popleft()
        for neighbor in adjacent[k]:
            if neighbor not in colors:
                colors[neighbor] = 8 - colors[k]
                pending.append(neighbor)
            elif colors[neighbor] == colors[k]:
                return None
    if len(colors) != len(regions):
        return None
    return [[2 if k is None else colors[k] for k in line] for line in labels]


def _arrow(grid, r, c):
    arms = [(dr, dc) for dr, dc in _DIRECTIONS if grid[r + dr][c + dc] == 1]
    if len(arms) != 3:
        return None
    dr, dc = next((a, b) for a, b in arms if (-a, -b) not in arms)
    target = r + 2 * dr, c + 2 * dc
    if not _inside(grid, *target):
        return None
    side1 = grid[r + dr + dc][c + dc - dr]
    side2 = grid[r + dr - dc][c + dc + dr]
    if side1 != side2 or side1 == 1:
        return None
    paint = side1 if grid[r][c] == 1 else grid[r][c]
    points = [(r, c)] + [(r + a, c + b) for a, b in arms]
    return points, side1, target, paint


@_checked
def arrow_transfers(grid):
    h, w = len(grid), len(grid[0])
    restored = [row[:] for row in grid]
    arrows, covered = [], set()
    for r, c in product(range(1, h - 1), range(1, w - 1)):
        arrow = _arrow(grid, r, c)
        if arrow is None:
            continue
        points, host, target, paint = arrow
        if covered.intersection(points):
            return None
        covered.update(points)
        arrows.append((target, paint))
        for i, j in points:
            restored[i][j] = host

    rotation = 0
    for points in _components(grid, {9}):
        if len(points) != 5 or covered.intersection(points):
            continue
        r, c, b, e = _bounds(points)
        if b - r != 2 or e - c != 2:
            continue
        for col, turn in ((c, 1), (e, -1)):
            if all(i == r or j == col for i, j in points):
                if rotation:
                    return None
                rotation = turn
                host = restored[r + 1][c + 1]
                for i, j in points:
                    restored[i][j] = host
    if not arrows and not rotation:
        return None

    regions = list(_components(restored))
    labels = {p: k for k, region in enumerate(regions) for p in region}
    transfers = {}
    for target, paint in arrows:
        k = labels[target]
        if k in transfers and transfers[k] != paint:
            return None
        transfers[k] = paint
    for k, paint in transfers.items():
        for r, c in regions[k]:
            restored[r][c] = paint
    if rotation == 1:
        return [list(row) for row in zip(*restored[::-1])]
    if rotation == -1:
        return [list(row) for row in zip(*restored)][::-1]
    return restored


RULES = {
    "03": invert_rows,
    "06": assemble_frame,
    "09": pack_ones,
    "12": select_bars,
    "15": diagonal_stamps,
    "18": sort_heights,
    "21": marker_path,
    "24": slide_blocks,
    "27": alternate_regions,
    "30": arrow_transfers,
}
