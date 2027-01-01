"""Local grid transformations inferred from the example pairs in packet B."""

from collections import Counter
from functools import cache

_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
_NEAR = tuple((dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)


def _colors(grid):
    return Counter(c for row in grid for c in row)


def _cells(grid, color):
    return {(y, x) for y, row in enumerate(grid) for x, c in enumerate(row) if c == color}


def _parts(cells):
    left = set(cells)
    groups = []
    while left:
        component = [left.pop()]
        for y, x in component:
            for dy, dx in _SIDES:
                q = (y + dy, x + dx)
                if q in left:
                    left.remove(q)
                    component.append(q)
        groups.append(set(component))
    return groups


def _box(points):
    ys, xs = zip(*points)
    return min(ys), min(xs), max(ys) + 1, max(xs) + 1


def _transpose(grid):
    return [list(row) for row in zip(*grid)]


def _walk_channel(grid):
    """Read the two swatch legends and bounce each incoming ray between banks."""
    h, w = len(grid), len(grid[0])
    wall = grid[0][0]
    colors = _colors(grid)
    del colors[wall]
    if not colors:
        return None
    channel = colors.most_common(1)[0][0]
    marks = {(y, x) for y, row in enumerate(grid) for x, c in enumerate(row) if c not in (wall, channel)}
    swatches = sorted(_box(part) for part in _parts(marks) if len(part) > 1)
    if len(swatches) < 2:
        return None
    cycle = [grid[y][x] for y, x, _, _ in swatches if y == swatches[0][0]]
    my, mx = swatches[-1][:2]
    marker = grid[my][mx]
    result = [row[:] for row in grid]
    for y, x in marks:
        result[y][x] = wall
    for sy in range(h):
        if grid[sy][0] != cycle[0]:
            continue
        y, x = sy, 0
        dy, dx = 0, 1
        for step in range(h + w):
            result[y][x] = cycle[step % len(cycle)]
            ny, nx = y + dy, x + dx
            if ny < 0 or nx >= w:
                break
            if grid[ny][nx] == wall:
                result[ny][nx] = marker
                dy, dx = -dx, -dy
                ny, nx = y + dy, x + dx
                if ny < 0 or nx >= w or grid[ny][nx] == wall:
                    break
            y, x = ny, nx
    return result


def _straighten(grid):
    """Straighten the hinged diagonals spanning breaks, discarding loose diagonals."""
    colors = _colors(grid).most_common()
    if len(colors) != 2:
        return None
    bg, ink = colors[0][0], colors[1][0]
    points = _cells(grid, ink)
    loose = {(y, x) for y, x in points if all((y + a, x + b) not in points for a, b in _SIDES)}
    erase, add = set(), set()
    for y, x in points:
        for dy in (-1, 1):
            for dx in (-1, 1):
                tail = []
                a, b = y + dy, x + dx
                while (a, b) in loose:
                    tail.append((a, b))
                    a, b = a + dy, b + dx
                if (y, x) in loose and len(tail) >= 2:
                    erase.update(tail)
                    erase.add((y, x))
                    continue
                if (y + dy, x + dx) not in points or (y + 2 * dy, x + 2 * dx) not in points:
                    continue
                for dr, dc in ((dy, 0), (0, dx)):
                    if (y - dr, x - dc) not in points:
                        continue
                    gap = []
                    a, b = y + dr, x + dc
                    while 0 <= a < len(grid) and 0 <= b < len(grid[0]) and (a, b) not in points:
                        gap.append((a, b))
                        a, b = a + dr, b + dc
                    if (a, b) not in points or len(gap) < 3:
                        continue
                    # A hinged arm can brush a nearby wall at its free end.
                    arm = {(y + dy * k, x + dx * k) for k in range(1, len(gap))}
                    if not arm <= points or not arm & loose:
                        continue
                    add.update(gap)
                    for i, j in arm:
                        if sum((i + s, j + t) in points for s, t in _SIDES) < 2:
                            erase.add((i, j))
    result = [row[:] for row in grid]
    for y, x in erase:
        result[y][x] = bg
    for y, x in add:
        result[y][x] = ink
    return result


def _swing(grid):
    """Uncoil the strand from the tip of its post, wrapping around the far object."""
    result = _swing_vertical(grid)
    if result is not None:
        return result
    result = _swing_vertical(_transpose(grid))
    return _transpose(result) if result is not None else None


def _swing_vertical(grid):
    h, w = len(grid), len(grid[0])
    counts = _colors(grid)
    bg = counts.most_common(1)[0][0]
    pieces = {c: _cells(grid, c) for c in counts if c != bg}
    if len(pieces) != 3:
        return None
    for post, cells in sorted(pieces.items(), key=lambda item: -len(item[1])):
        top, left, bottom, right = _box(cells)
        if right - left != 1 or (top != 0 and bottom != h) or bottom - top != len(cells):
            continue
        dy = 1 if top == 0 else -1
        start = bottom - 1 if dy == 1 else top
        for side in (-1, 1):
            anchor = left + side
            if not 0 <= anchor < w:
                continue
            strand = grid[start][anchor]
            if strand in (bg, post):
                continue
            target = next(c for c in pieces if c not in (strand, post))
            if not all((y - start) * dy > 0 for y, _ in pieces[target]):
                continue
            outline = {}
            for y, x in pieces[target]:
                if y not in outline or side * x > side * outline[y]:
                    outline[y] = x
            first = min(outline, key=lambda y: (y - start) * dy)
            result = [row[:] for row in grid]
            for y, x in pieces[strand]:
                result[y][x] = bg
            x = anchor
            for i in range(len(pieces[strand])):
                y = start + dy * i
                if not 0 <= y < h:
                    break
                if y in outline:
                    x = outline[y] + side
                elif i and (first - y) * dy > 0:
                    goal = outline[first] + side
                    x += (goal > x) - (goal < x)
                elif i:
                    x -= side
                if not 0 <= x < w:
                    break
                result[y][x] = strand
            return result
    return None


def _repair_panels(grid):
    """Infer a clean rectangular partition, remove stray ink and outline missing ink."""
    h, w = len(grid), len(grid[0])
    if set(_colors(grid)) != {0, 1}:
        return None

    # Supported boundaries avoid cutting around an isolated bad pixel.
    def cuts(rows):
        return [i for i in range(1, len(rows)) if sum(a != b for a, b in zip(rows[i - 1], rows[i])) >= 2]

    ys, xs = cuts(grid), cuts(list(zip(*grid)))
    sums = [[0] * (w + 1) for _ in range(h + 1)]
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            sums[i + 1][j + 1] = sums[i][j + 1] + sums[i + 1][j] - sums[i][j] + v

    @cache
    def partition(y, x, r, c):
        ones = sums[r][c] - sums[y][c] - sums[r][x] + sums[y][x]
        zeros = (r - y) * (c - x) - ones
        # Splitting a block costs the equivalent of two mismatched pixels.
        cost = min(ones, zeros)
        blocks = ((y, x, r, c, int(ones > zeros)),)
        if cost > 2:
            for k in ys:
                if y < k < r:
                    left, a = partition(y, x, k, c)
                    if left + 2 >= cost:
                        continue
                    right, b = partition(k, x, r, c)
                    if left + right + 2 < cost:
                        cost, blocks = left + right + 2, a + b
            for k in xs:
                if x < k < c:
                    left, a = partition(y, x, r, k)
                    if left + 2 >= cost:
                        continue
                    right, b = partition(y, k, r, c)
                    if left + right + 2 < cost:
                        cost, blocks = left + right + 2, a + b
        return cost, blocks

    _, blocks = partition(0, 0, h, w)
    partition.cache_clear()
    holes = set()
    result = [[0] * w for _ in grid]
    for y, x, r, c, color in blocks:
        if color:
            for i in range(y, r):
                for j in range(x, c):
                    result[i][j] = grid[i][j]
                    if grid[i][j] == 0:
                        holes.add((i, j))
    for y, x in holes:
        for dy, dx in _NEAR:
            i, j = y + dy, x + dx
            if 0 <= i < h and 0 <= j < w and (i, j) not in holes:
                result[i][j] = 7
    return result


def _extend_beam(grid):
    """Repeat the shorter of two emitters' beam samples until it reaches the edge."""
    h, w = len(grid), len(grid[0])
    colors = _colors(grid)
    bg = colors.most_common(1)[0][0]
    emitters = []
    for color in colors:
        if color == bg:
            continue
        pieces = _parts(_cells(grid, color))
        if len(pieces) == 2 and len(pieces[0]) == len(pieces[1]):
            emitters.append((len(pieces[0]), color, pieces))
    if not emitters:
        return None
    _, body, pieces = max(emitters)
    beams = []
    for piece in pieces:
        top, left, bottom, right = _box(piece)
        for dy, dx in _SIDES:
            # Read one transverse section per step, with the origin on the nozzle.
            ends = []
            for y, x in sorted(piece):
                if top <= y + dy < bottom and left <= x + dx < right:
                    continue
                if 0 <= y + dy < h and 0 <= x + dx < w and grid[y + dy][x + dx] not in (body, bg):
                    ends.append((y, x))
            if not ends:
                continue
            pattern = []
            for d in range(1, max(h, w) + 1):
                section = [(y + d * dy, x + d * dx) for y, x in ends]
                if not all(0 <= i < h and 0 <= j < w and grid[i][j] not in (body, bg) for i, j in section):
                    break
                pattern.append([grid[i][j] for i, j in section])
            beams.append((len(ends) * len(pattern), dy, dx, ends, pattern))
    if not beams:
        return None
    _, dy, dx, ends, pattern = min(beams)
    result = [row[:] for row in grid]
    for d in range(1, max(h, w) + 1):
        for (y, x), color in zip(ends, pattern[(d - 1) % len(pattern)]):
            i, j = y + d * dy, x + d * dx
            if 0 <= i < h and 0 <= j < w:
                result[i][j] = color
    return result


def _inlay(grid):
    """A tile's dots count the enclosed spaces of the matching loose piece."""
    bg = _colors(grid).most_common(1)[0][0]
    solid = {(y, x) for y, row in enumerate(grid) for x, v in enumerate(row) if v != bg}
    if not solid:
        return None
    base = max(_parts(solid), key=len)
    top, left, bottom, right = _box(base)
    pieces = {}
    for color in _colors(grid):
        if color == bg:
            continue
        for piece in _parts(_cells(grid, color) - base):
            y, x, r, c = _box(piece)
            voids = {(i, j) for i in range(y, r) for j in range(x, c) if (i, j) not in piece}
            count = sum(all(y < i < r - 1 and x < j < c - 1 for i, j in gap) for gap in _parts(voids))
            pieces[count] = (color, r - y, c - x, [(i - y, j - x) for i, j in piece])
    if not pieces:
        return None
    _, ph, pw, _ = next(iter(pieces.values()))
    th, tw = ph + 2, pw + 2
    if (bottom - top) % th or (right - left) % tw:
        return None
    result = [row[left:right] for row in grid[top:bottom]]
    for y in range(0, len(result), th):
        for x in range(0, len(result[0]), tw):
            tile = result[y][x]
            dots = sum(row[x : x + tw].count(bg) for row in result[y : y + th])
            if dots not in pieces:
                return None
            color, height, width, mask = pieces[dots]
            if (height, width) != (ph, pw):
                return None
            for i in range(y, y + th):
                result[i][x : x + tw] = [tile] * tw
            for i, j in mask:
                result[y + 1 + i][x + 1 + j] = color
    return result


def _combine_stacks(grid):
    """Gray out the red-labeled stack and add its count to the green-labeled one."""
    for transposed in (False, True):
        view = _transpose(grid) if transposed else grid
        for reverse in (False, True):
            aligned = view[::-1] if reverse else view
            if not {2, 3} <= set(aligned[-1]):
                continue
            result = _combine_upwards(aligned)
            if result is not None:
                if reverse:
                    result.reverse()
                return _transpose(result) if transposed else result
    return None


def _combine_upwards(grid):
    bg = _colors(grid).most_common(1)[0][0]
    source, dest = ({j for j, v in enumerate(grid[-1]) if v == code} for code in (2, 3))
    if not source or not dest:
        return None

    def tokens(columns):
        cells = {(i, j) for i, row in enumerate(grid[:-1]) for j in columns if row[j] != bg}
        return sorted(_parts(cells), key=lambda part: min(part))

    debit, credit = tokens(source), tokens(dest)
    if not debit or not credit:
        return None
    step = len(grid) - 1 - min(credit[-1])[0]
    if len(credit) > 1:
        step = min(credit[-1])[0] - min(credit[-2])[0]
    result = [row[:] for row in grid]
    for j in source | dest:
        result[-1][j] = bg
    for k, part in enumerate(debit, 1):
        for i, j in part:
            result[i][j] = 5
        for i, j in credit[0]:
            if i >= k * step:
                result[i - k * step][j] = grid[i][j]
    return result


def _ring_fill(grid):
    """Read each compartment's seed sequence and repeat it on nested contours."""
    common = _colors(grid).most_common(2)
    if len(common) < 2:
        return None
    (bg, _), (wall, _) = common
    result = [row[:] for row in grid]
    free = {(y, x) for y, row in enumerate(grid) for x, color in enumerate(row) if color != wall}
    for region in _parts(free):
        layers, palette = [], []
        while region:
            rim = {(y, x) for y, x in region if any((y + dy, x + dx) not in region for dy, dx in _NEAR)}
            seeds = [grid[y][x] for y, x in sorted(rim) if grid[y][x] != bg]
            if seeds:
                palette += [bg] * (len(layers) - len(palette)) + [seeds[0]]
            layers.append(rim)
            region -= rim
        if palette:
            for level, rim in enumerate(layers):
                for y, x in rim:
                    result[y][x] = palette[level % len(palette)]
    return result


RULES = {
    "02": _walk_channel,
    "05": _straighten,
    "08": _swing,
    "11": _repair_panels,
    "14": _extend_beam,
    "17": _inlay,
    "20": _combine_stacks,
    "23": _ring_fill,
}
