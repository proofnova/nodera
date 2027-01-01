"""Rules for counting, motion, growth, and filling shapes in color grids."""

from collections import Counter


def _background(grid):
    return Counter(v for row in grid for v in row).most_common(1)[0][0]


def _bounds(points):
    ys, xs = zip(*points)
    return min(ys), min(xs), max(ys) + 1, max(xs) + 1


def _parts(grid, skip):
    """Find orthogonally connected components of equal color."""
    seen = set()
    for i, row in enumerate(grid):
        for j, color in enumerate(row):
            if color in skip or (i, j) in seen:
                continue
            cells = {(i, j)}
            todo = [(i, j)]
            while todo:
                y, x = todo.pop()
                for r, c in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if (
                        0 <= r < len(grid)
                        and 0 <= c < len(row)
                        and grid[r][c] == color
                        and (r, c) not in cells
                    ):
                        cells.add((r, c))
                        todo.append((r, c))
            seen.update(cells)
            yield color, cells


def _hollow(cells):
    t, body_left, b, r = _bounds(cells)
    return (
        b - t >= 3
        and r - body_left >= 3
        and len(cells) == 2 * (b - t + r - body_left - 2)
        and all(y in (t, b - 1) or x in (body_left, r - 1) for y, x in cells)
    )


def _count_into_boxes(grid):
    """Place one dot per loose object, counted separately by frame color."""
    bg = _background(grid)
    frames = []
    counts = Counter()
    for color, cells in _parts(grid, {bg}):
        if _hollow(cells):
            frames.append((color, cells))
        else:
            counts[color] += 1
    if len(frames) < 2:
        return None
    out = [[bg] * len(row) for row in grid]
    for color, cells in frames:
        t, body_left, b, r = _bounds(cells)
        if r - 1 - 2 * counts[color] <= body_left:
            return None
        for y, x in cells:
            out[y][x] = color
        for k in range(1, counts[color] + 1):
            out[(t + b - 1) // 2][r - 1 - 2 * k] = color
    return out


def _slide_across(grid):
    """Blocks slide away from the border and clear their entire tracks."""
    if {v for row in grid for v in row} != {0, 5, 7}:
        return None
    h, w = len(grid), len(grid[0])
    out = [row[:] for row in grid]
    landings = set()
    for _, cells in _parts(grid, {5, 7}):
        t, body_left, b, r = _bounds(cells)
        if (b - t) * (r - body_left) != len(cells) or sum((t == 0, body_left == 0, b == h, r == w)) != 1:
            return None
        if t == 0 or b == h:
            dy, dx = (h - b if t == 0 else -t), 0
            for y in range(h):
                out[y][body_left:r] = [7] * (r - body_left)
        else:
            dy, dx = 0, (w - r if body_left == 0 else -body_left)
            for y in range(t, b):
                out[y] = [7] * w
        landings.update((y + dy, x + dx) for y, x in cells)
    for y, x in landings:
        out[y][x] = 0
    return out


def _transpose(grid):
    return [list(row) for row in zip(*grid)]


def _bands(grid):
    """Separate consecutive figures by blank scan lines, ignoring crop marks."""
    result = []
    for y, row in enumerate(grid):
        if any(v not in (0, 5) for v in row):
            if not result or result[-1][-1] + 1 != y:
                result.append([])
            result[-1].append(y)
    return result


def _next_periodic(seq):
    for p in range(1, len(seq) + 1):
        if seq[p:] == seq[:-p]:
            return seq[-p]
    return None


def _continue_sequence(grid):
    """Learn repeated edge growth and color transitions, then crop at the marks."""
    marks = [(y, x) for y, row in enumerate(grid) for x, v in enumerate(row) if v == 5]
    if not marks:
        return None
    horizontal = len(_bands(_transpose(grid))) > len(_bands(grid))
    if horizontal:
        grid = _transpose(grid)
        marks = [(x, y) for y, x in marks]
    top, left, bottom, right = _bounds(marks)
    bands = _bands(grid)
    if len(bands) < 3:
        return None
    reverse = bottom <= bands[0][0]
    if reverse:
        grid = grid[::-1]
        top, bottom = len(grid) - bottom, len(grid) - top
        bands = _bands(grid)
    if top <= bands[-1][-1]:
        return None
    edges, palettes, gaps = [], [], []
    recolor = {}
    old = {}
    end = 0
    for band in bands:
        shape = {(y - band[0], x): v for y in band for x, v in enumerate(grid[y]) if v}
        _, lo, height, hi = _bounds(shape)
        if old:
            if not old.keys() < shape.keys():
                return None
            for pos, val in old.items():
                if recolor.setdefault(val, shape[pos]) != shape[pos]:
                    return None
            _, lo0, h0, hi0 = _bounds(old)
            # Store each added pixel relative to its nearest expanding edge.
            addition = {}
            for y, x in shape.keys() - old.keys():
                at_right = 2 * x + 1 >= lo + hi
                dy = y - height if y >= h0 else y
                dx = x - (hi if at_right else lo)
                addition[dy, at_right, dx] = shape[y, x]
            palette = tuple(dict.fromkeys(addition[k] for k in sorted(addition)))
            layer = tuple(
                (dy, side, dx, palette.index(val)) for (dy, side, dx), val in sorted(addition.items())
            )
            edges.append((height - h0, lo - lo0, hi - hi0, layer))
            palettes.append(palette)
            gaps.append(band[0] - end)
        old = shape
        end = band[-1] + 1
    while end <= top:
        start = end + _next_periodic(gaps)
        gaps.append(start - end)
        dh, dl, dr, layer = _next_periodic(edges)
        palette = _next_periodic(palettes)
        height, lo, hi = height + dh, lo + dl, hi + dr
        if not 1 <= height <= len(grid) or lo < 0 or hi > len(grid[0]):
            return None
        if not set(shape.values()) <= recolor.keys():
            return None
        shape = {p: recolor[v] for p, v in shape.items()}
        for dy, side, dx, idx in layer:
            if idx >= len(palette):
                return None
            y = dy if dy >= 0 else dy + height
            x = dx + (hi if side else lo)
            shape[y, x] = palette[idx]
        edges.append((dh, dl, dr, layer))
        palettes.append(palette)
        end = start + height
    if start > top or end < bottom:
        return None
    out = [[shape.get((y - start, x), 0) for x in range(left, right)] for y in range(top, bottom)]
    if reverse:
        out = out[::-1]
    return _transpose(out) if horizontal else out


def _solid_core(cells):
    """Keep cells covered by a 2-by-2 patch, excluding narrow appendages."""
    body = set()
    for y, x in cells:
        patch = {(y, x), (y + 1, x), (y, x + 1), (y + 1, x + 1)}
        if patch <= cells:
            body.update(patch)
    return body


def _mark_facing_side(grid):
    """The gray wedge hits the facing side of a black body across the same rows."""
    bg = _background(grid)
    if bg in (0, 5):
        return None
    parts = list(_parts(grid, {bg}))
    wedges = [cells for color, cells in parts if color == 5]
    if len(wedges) != 1:
        return None
    top, left, bottom, right = _bounds(wedges[0])
    targets = []
    for color, cells in parts:
        if color != 0:
            continue
        body = _solid_core(cells)
        if not body or body == cells:
            continue
        t, body_left, b, r = _bounds(body)
        if (b - t) * (r - body_left) != len(body) or b <= top or t >= bottom:
            continue
        if r <= left:
            targets.append((left - r, cells, body, r - 1))
        elif body_left >= right:
            targets.append((body_left - right, cells, body, body_left))
    if not targets:
        return None
    _, cells, body, face = min(targets, key=lambda x: x[0])
    out = [row[:] for row in grid]
    for y, x in cells - body:
        out[y][x] = bg
    for y, x in body:
        if x == face:
            out[y][x] = 6
    return out


def _catch_blocks(grid):
    """Draw aligned red blocks up to the central tooth of each open comb."""
    bg = _background(grid)
    if bg in (0, 2):
        return None
    parts = list(_parts(grid, {bg}))
    blocks = [cells for c, cells in parts if c == 2]
    if not blocks:
        return None
    out = [[bg if v == 2 else v for v in row] for row in grid]
    found = False
    for color, cells in parts:
        if color == 2:
            continue
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            # Work in depth across the opening and position along the back.
            def project(points, dy=dy, dx=dx):
                return {(dy * y + dx * x, dx * y + dy * x) for y, x in points}

            local = project(cells)
            back, low, front, high = _bounds(local)
            if high - low <= front - back or front - back < 3:
                continue
            if {u for d, u in local if d == back} != set(range(low, high)):
                continue
            flanks = {u for d, u in local if d > back + 1}
            stub = {u for d, u in local if d == back + 1} - flanks
            if not stub or len(flanks) != 2 or not (min(flanks) < min(stub) <= max(stub) < max(flanks)):
                continue
            found = True
            near = back + 2
            hits = []
            for block in blocks:
                points = project(block)
                depths = {d for d, u in points}
                if min(depths) >= near and {u for d, u in points} == stub:
                    hits.append((min(depths), max(depths)))
            if hits:
                a, z = min(hits)
                for d in range(near, z + 1):
                    for u in stub:
                        out[dy * d + dx * u][dx * d + dy * u] = 2 if d - near <= z - a else 0
            break
    return out if found else None


def _stretch_inside(grid):
    """Stretch a swatch into a frame, preserving its edges and filled areas."""
    bg = _background(grid)
    parts = list(_parts(grid, {bg}))
    frames = [(color, cells) for color, cells in parts if _hollow(cells)]
    samples = [(color, cells) for color, cells in parts if not _hollow(cells)]
    if len(frames) != 1 or len(samples) != 1:
        return None
    border, frame = frames[0]
    ink, swatch = samples[0]
    t, body_left, b, r = _bounds(frame)
    y0, x0, y1, x1 = _bounds(swatch)
    out = [[bg] * len(row) for row in grid]
    for y, x in frame:
        out[y][x] = border

    def neighbors(i, size, source):
        q, rem = divmod(i * (source - 1), max(1, size - 1))
        return (q, q + 1) if rem else (q,)

    for y in range(t + 1, b - 1):
        rows = neighbors(y - t - 1, b - t - 2, y1 - y0)
        for x in range(body_left + 1, r - 1):
            cols = neighbors(x - body_left - 1, r - body_left - 2, x1 - x0)
            if all((y0 + i, x0 + j) in swatch for i in rows for j in cols):
                out[y][x] = ink
    return out


RULES = {
    "02": _count_into_boxes,
    "05": _slide_across,
    "08": _continue_sequence,
    "11": _mark_facing_side,
    "14": _catch_blocks,
    "17": _stretch_inside,
}
