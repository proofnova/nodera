"""Geometric transformations inferred from the paired examples."""

from collections import Counter, deque


def _palette(grid):
    return [col for col, _ in Counter(col for row in grid for col in row).most_common()]


def _groups(points, diagonal=False):
    """Connected components of a finite set of lattice points."""
    unseen = set(points)
    offsets = [
        (r, c) for r in range(-1, 2) for c in range(-1, 2) if abs(r) + abs(c) == 1 or diagonal and (r or c)
    ]
    parts = []
    while unseen:
        start = unseen.pop()
        part = {start}
        stack = [start]
        while stack:
            r, c = stack.pop()
            for dr, dc in offsets:
                q = r + dr, c + dc
                if q in unseen:
                    unseen.remove(q)
                    part.add(q)
                    stack.append(q)
        parts.append(part)
    return parts


def _box(points):
    rows, cols = zip(*points)
    return min(rows), min(cols), max(rows), max(cols)


def _striped_paths(grid):
    """Follow each entry point east and north, changing direction at walls."""
    h, w = len(grid), len(grid[0])
    land = grid[0][0]
    colors = _palette(grid)
    if len(colors) < 4 or land not in colors[:2]:
        return None
    legend = []
    for r in range(h - 1):
        for c in range(w - 1):
            value = grid[r][c]
            if value not in colors[:2] and all(grid[y][x] == value for y in (r, r + 1) for x in (c, c + 1)):
                legend.append((r, c, value))
    if len(legend) < 2:
        return None
    stripe = [color for r, _, color in legend if r == legend[0][0]]
    impact = legend[-1][2]
    canvas = [row[:] for row in grid]
    for r, c, _ in legend:
        for y in (r, r + 1):
            for x in (c, c + 1):
                canvas[y][x] = land
    for entry, row in enumerate(grid):
        if row[0] != stripe[0]:
            continue
        r, c = entry, 0
        dr, dc = 0, 1
        for index in range(h + w):
            canvas[r][c] = stripe[index % len(stripe)]
            if r + dr < 0 or c + dc >= w:
                break
            if canvas[r + dr][c + dc] in (land, impact):
                canvas[r + dr][c + dc] = impact
                dr, dc = -dc, -dr
                if r + dr < 0 or c + dc >= w or canvas[r + dr][c + dc] in (land, impact):
                    break
            r, c = r + dr, c + dc
    return canvas


def _swing_doors(grid):
    """Remove loose diagonals and close the gaps indicated by a sloped arm."""
    colors = _palette(grid)
    if len(colors) != 2:
        return None
    bg, ink = colors
    solid = {(r, c) for r, row in enumerate(grid) for c, value in enumerate(row) if value == ink}
    specks = {next(iter(part)) for part in _groups(solid) if len(part) == 1}
    slants = set()
    for r, c in specks:
        if any((r + a, c + b) in specks for a in (-1, 1) for b in (-1, 1)):
            slants.add((r, c))
            continue
        for dr in (-1, 1):
            for dc in (-1, 1):
                other = (r + dr, c + dc)
                if other in solid:
                    y, x = other
                    neighbors = [
                        (y + a, x + b)
                        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))
                        if (y + a, x + b) in solid
                    ]
                    if len(neighbors) == 1:
                        p, q = neighbors[0]
                        if (2 * p - y, 2 * q - x) not in solid:
                            slants.update(((r, c), other))
    walls = solid - slants
    result = [row[:] for row in grid]
    for r, c in slants:
        result[r][c] = bg
    for r, c in walls:
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if (r + 4 * dr, c + 4 * dc) not in walls:
                continue
            opening = [(r + i * dr, c + i * dc) for i in range(1, 4)]
            if any(q in walls for q in opening):
                continue
            if any(
                sum((r + i * (dr + s * dc), c + i * (dc + s * dr)) in slants for i in range(1, 4)) >= 2
                for s in (-1, 1)
            ):
                for y, x in opening:
                    result[y][x] = ink
    return result


def _streamers(grid):
    """Straighten each streamer around the outside of the obstacle ahead."""
    h, w = len(grid), len(grid[0])
    bg = _palette(grid)[0]
    parts = []
    for color in _palette(grid)[1:]:
        parts.extend(
            _groups(((r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v == color), True)
        )
    result = [row[:] for row in grid]
    for base in parts:
        if len(base) < 2:
            continue
        top, left, bottom, right = _box(base)
        if top == bottom and (left == 0 or right == w - 1):
            dr, dc = 0, 1 if left == 0 else -1
            end = (top, right if left == 0 else left)
        elif left == right and (top == 0 or bottom == h - 1):
            dr, dc = 1 if top == 0 else -1, 0
            end = (bottom if top == 0 else top, left)
        else:
            continue
        for sign in (-1, 1):
            sr, sc = dc * sign, dr * sign
            y, x = end[0] + sr, end[1] + sc
            rope = next((part for part in parts if (y, x) in part), None)
            if not rope or len(rope) < 2:
                continue

            def project(point):
                a, b = point[0] - y, point[1] - x
                return a * dr + b * dc, a * sr + b * sc

            if any(project(q)[0] > 0 or project(q)[1] < 0 for q in rope):
                continue
            candidates = []
            for piece in parts:
                if piece is rope or piece is base:
                    continue
                uv = [project(q) for q in piece]
                first = min(u for u, v in uv)
                if 0 < first < len(rope):
                    outline = {}
                    for u, v in uv:
                        outline[u] = max(outline.get(u, v + 1), v + 1)
                    if abs(outline[first]) <= first:
                        candidates.append((first, abs(outline[first]), outline))
            if not candidates:
                continue
            first, _, outline = min(candidates, key=lambda item: item[:2])
            ink = grid[y][x]
            for r, c in rope:
                result[r][c] = bg
            offset = 0
            for u in range(len(rope)):
                if u <= first:
                    offset = round(outline[first] * u / first)
                elif u in outline:
                    offset = outline[u]
                else:
                    offset -= 1
                r, c = y + u * dr + offset * sr, x + u * dc + offset * sc
                if not (0 <= r < h and 0 <= c < w):
                    break
                result[r][c] = ink
    return result


def _highlight_noise(grid):
    """Recover rectilinear fields by voting between long edges, then mark zero defects."""

    def cuts(lines):
        return (
            [0]
            + [i for i in range(1, len(lines)) if sum(a != b for a, b in zip(lines[i - 1], lines[i])) >= 5]
            + [len(lines)]
        )

    h, w = len(grid), len(grid[0])
    rows, cols = cuts(grid), cuts(list(zip(*grid)))
    result = [row[:] for row in grid]
    spots = set()
    for y0, y1 in zip(rows, rows[1:]):
        for x0, x1 in zip(cols, cols[1:]):
            values = [grid[y][x] for y in range(y0, y1) for x in range(x0, x1)]
            field = Counter(values).most_common(1)[0][0]
            for y in range(y0, y1):
                for x in range(x0, x1):
                    if field == 0:
                        result[y][x] = 0
                    elif grid[y][x] == 0:
                        spots.add((y, x))
    for r, c in spots:
        for y in range(max(0, r - 1), min(h, r + 2)):
            for x in range(max(0, c - 1), min(w, c + 2)):
                if (y, x) not in spots:
                    result[y][x] = 7
    return result


def _extend_ribbons(grid):
    """Repeat each short band leaving a lobed shape until it reaches the edge."""
    h, w = len(grid), len(grid[0])
    bg = _palette(grid)[0]
    result = [row[:] for row in grid]
    for shape in _groups((r, c) for r, row in enumerate(grid) for c, col in enumerate(row) if col == 1):
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tip = max(r * dr + c * dc for r, c in shape)
            edge = [(r, c) for r, c in shape if r * dr + c * dc == tip]
            samples = []
            for step in range(1, max(h, w) + 1):
                band = [(r + step * dr, c + step * dc) for r, c in edge]
                if not all(0 <= r < h and 0 <= c < w for r, c in band):
                    break
                values = [grid[r][c] for r, c in band]
                if any(v in (bg, 1) for v in values):
                    if samples:
                        for k in range(step, max(h, w) + 1):
                            for (r, c), color in zip(edge, samples[(k - 1) % len(samples)]):
                                y, x = r + k * dr, c + k * dc
                                if 0 <= y < h and 0 <= x < w:
                                    result[y][x] = color
                    break
                samples.append(values)
    return result


def _inlay_tiles(grid):
    """Match each loose tile's hole count to a printed number of dots."""
    bg = _palette(grid)[0]
    parts = _groups((r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v != bg)
    if len(parts) < 2:
        return None
    board = max(parts, key=len)
    y0, x0, y1, x1 = _box(board)
    tiles = {}
    size = 0
    for part in parts:
        if part is board:
            continue
        top, left, bottom, right = _box(part)
        if bottom - top != right - left or (size and size != right - left + 1):
            return None
        size = right - left + 1
        holes = _groups(
            (r, c) for r in range(top, bottom + 1) for c in range(left, right + 1) if grid[r][c] == bg
        )
        tiles[len(holes)] = [(r - top, c - left, grid[r][c]) for r, c in part]
    stride = size + 2
    if (y1 - y0 + 1) % stride or (x1 - x0 + 1) % stride:
        return None
    result = [row[x0 : x1 + 1] for row in grid[y0 : y1 + 1]]
    for y in range(0, len(result), stride):
        for x in range(0, len(result[0]), stride):
            dots = sum(result[r][c] == bg for r in range(y, y + stride) for c in range(x, x + stride))
            if dots not in tiles:
                return None
            for r in range(y + 1, y + stride - 1):
                for c in range(x + 1, x + stride - 1):
                    result[r][c] = result[y][x]
            for dr, dc, color in tiles[dots]:
                result[y + 1 + dr][x + 1 + dc] = color
    return result


def _transfer_stacks(grid):
    """Stack copies of the red-marked inventory on the green-marked pile."""
    bg = _palette(grid)[0]
    result = [row[:] for row in grid]
    markers = grid[-1]
    result[-1] = [bg] * len(markers)
    blocks = _groups((r, c) for r, row in enumerate(grid[:-1]) for c, col in enumerate(row) if col != bg)
    source = [part for part in blocks if markers[_box(part)[1]] == 2]
    sink = [part for part in blocks if markers[_box(part)[1]] == 3]
    if not sink:
        return None
    uppermost = min(sink, key=lambda part: min(part))
    top, _, bottom, _ = _box(uppermost)
    pitch = bottom - top + 2
    for count, block in enumerate(source, 1):
        for y, x in block:
            result[y][x] = 5
        for y, x in uppermost:
            if y - count * pitch >= 0:
                result[y - count * pitch][x] = grid[y][x]
    return result


def _concentric_regions(grid):
    """Read each region's diagonal palette and repeat it over successive inner rims."""
    colors = _palette(grid)
    if len(colors) < 2:
        return None
    bg, wall = colors[:2]
    points = {(r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v != wall}
    result = [row[:] for row in grid]
    offsets = [(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]
    for region in _groups(points):
        depth = {q: 0 for q in region if any((q[0] + dr, q[1] + dc) not in region for dr, dc in offsets)}
        queue = deque(depth)
        while queue:
            y, x = queue.popleft()
            for dy, dx in offsets:
                z = (y + dy, x + dx)
                if z in region and z not in depth:
                    depth[z] = depth[y, x] + 1
                    queue.append(z)
        marks = {depth[y, x]: grid[y][x] for y, x in region if grid[y][x] != bg}
        if marks:
            period = max(marks) + 1
            for (y, x), d in depth.items():
                result[y][x] = marks.get(d % period, bg)
    return result


RULES = {
    "02": _striped_paths,
    "05": _swing_doors,
    "08": _streamers,
    "11": _highlight_noise,
    "14": _extend_ribbons,
    "17": _inlay_tiles,
    "20": _transfer_stacks,
    "23": _concentric_regions,
}
