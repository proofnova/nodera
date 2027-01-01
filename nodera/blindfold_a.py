"""Grid transformations inferred from demonstrations."""

from collections import Counter
from math import gcd

_DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def _cells(grid):
    return {(i, j): c for i, row in enumerate(grid) for j, c in enumerate(row)}


def _mode(values):
    return Counter(values).most_common(1)[0][0]


def _bbox(points):
    rows, cols = zip(*points)
    return min(rows), min(cols), max(rows), max(cols)


def _groups(points, diagonal=False):
    unseen = set(points)
    steps = _DIRECTIONS + ((1, 1), (1, -1), (-1, 1), (-1, -1)) if diagonal else _DIRECTIONS
    while unseen:
        queue = [unseen.pop()]
        for r, c in queue:
            for dr, dc in steps:
                p = (r + dr, c + dc)
                if p in unseen:
                    unseen.remove(p)
                    queue.append(p)
        yield set(queue)


def _crop(grid, bounds):
    t, col0, b, r = bounds
    return [row[col0 : r + 1] for row in grid[t : b + 1]]


def _assemble(grid):
    """Join matching red sockets by translation, keeping the central block fixed."""
    h, w = len(grid), len(grid[0])
    pixels = _cells(grid)
    markers = {p for p, v in pixels.items() if v == 2}
    bodies = list(_groups(p for p, v in pixels.items() if v not in (0, 2)))
    if not bodies or len(bodies) > len(markers) // 2 + 1 or len(bodies) > 30:
        return None
    ports = []
    for body in bodies:
        contacts = {}
        for y, x in body:
            for dy, dx in _DIRECTIONS:
                p = (y + dy, x + dx)
                if p in markers:
                    contacts.setdefault(p, set()).add((dy, dx))
        ports.append(contacts)
    root = max(range(len(bodies)), key=lambda i: sum(pixels[p] == 4 for p in bodies[i]))
    budget = 40000

    def attach(fixed, free, remaining):
        nonlocal budget
        if not remaining:
            return fixed if not free else None
        if not free or budget <= 0:
            return None
        # Choose the socket with fewest possible mates.
        choices = []
        for (y, x), directions in free.items():
            matches = set()
            for k in remaining:
                for (u, v), senses in ports[k].items():
                    if any((-dy, -dx) in senses for dy, dx in directions):
                        matches.add((k, y - u, x - v))
            if not matches:
                return None
            if not choices or len(matches) < len(choices):
                choices = sorted(matches)
        for k, dy, dx in choices:
            budget -= 1
            if budget < 0:
                return None
            body = {(y + dy, x + dx): pixels[y, x] for y, x in bodies[k]}
            plugs = {(y + dy, x + dx): d for (y, x), d in ports[k].items()}
            if any(not (0 <= i < h and 0 <= j < w) for i, j in body.keys() | plugs.keys()):
                continue
            if body.keys() & fixed.keys() or (plugs.keys() & fixed.keys()) - free.keys():
                continue
            joined = free.keys() & plugs.keys()
            if any(not any((-a, -b) in plugs[p] for a, b in free[p]) for p in joined):
                continue
            pending = {p: d for p, d in (free | plugs).items() if p not in joined}
            result = attach(fixed | body | dict.fromkeys(plugs, 2), pending, remaining - {k})
            if result is not None:
                return result
        return None

    start = {p: pixels[p] for p in bodies[root]} | dict.fromkeys(ports[root], 2)
    solution = attach(start, ports[root], set(range(len(bodies))) - {root})
    if solution is None:
        return None
    return [[solution.get((i, j), 0) for j in range(w)] for i in range(h)]


def _frames(grid):
    """Solid rectangular borders with a different dominant color inside."""
    h, w = len(grid), len(grid[0])
    # Precompute lengths of constant horizontal and vertical runs.
    across = [[1] * w for _ in grid]
    down = [[1] * w for _ in grid]
    for i in reversed(range(h)):
        for j in reversed(range(w)):
            if i + 1 < h and grid[i + 1][j] == grid[i][j]:
                down[i][j] += down[i + 1][j]
            if j + 1 < w and grid[i][j + 1] == grid[i][j]:
                across[i][j] += across[i][j + 1]
    for t in range(h - 2):
        for col0 in range(w - 2):
            color = grid[t][col0]
            for b in range(t + 2, t + down[t][col0]):
                for r in range(col0 + 2, col0 + min(across[t][col0], across[b][col0])):
                    if down[t][r] <= b - t:
                        continue
                    if all(
                        grid[i][j] == color
                        for i, j in ((t + 1, col0 + 1), (t + 1, r - 1), (b - 1, col0 + 1), (b - 1, r - 1))
                    ):
                        continue
                    interior = Counter(grid[i][j] for i in range(t + 1, b) for j in range(col0 + 1, r))
                    base, count = interior.most_common(1)[0]
                    if base != color and count * 2 >= interior.total():
                        yield (t, col0, b, r), base


def _transfer_motif(grid):
    """Look up the design around each reference marker and reproduce it at bare markers."""
    examples = []
    for bounds, base in _frames(grid):
        patch = _crop(grid, bounds)
        ink = {
            (i, j): color
            for (i, j), color in _cells(patch).items()
            if 0 < i < len(patch) - 1 and 0 < j < len(patch[0]) - 1 and color != base
        }
        if ink:
            examples.append((bounds, patch, ink))
    examples.sort(key=lambda item: len(item[1]) * len(item[1][0]), reverse=True)
    for (t, col0, b, r), target, dots in examples:
        if len(set(dots.values())) != 1:
            continue
        marker = next(iter(dots.values()))
        for (u, v, y, x), _, source in examples:
            if not (u > b or y < t or v > r or x < col0) or len(set(source.values())) < 2:
                continue
            anchors = [p for p, c in source.items() if c == marker]
            if not anchors:
                continue
            # An offset of the stamp must occur with the same ink at every anchor.
            pattern = {}
            for (i, j), color in source.items():
                if color == marker:
                    continue
                a, m = min(anchors, key=lambda p: (p[0] - i) ** 2 + (p[1] - j) ** 2)
                di, dj = i - a, j - m
                if all(source.get((s + di, q + dj)) == color for s, q in anchors):
                    pattern[di, dj] = color
            if not pattern:
                continue
            for i, j in dots:
                for (di, dj), color in pattern.items():
                    if 0 < i + di < len(target) - 1 and 0 < j + dj < len(target[0]) - 1:
                        target[i + di][j + dj] = color
            return target
    return None


def _uncover(grid):
    """Reconstruct the outlines hidden behind a solid rectangular window."""
    pixels = _cells(grid)
    bg = _mode([*grid[0], *grid[-1], *(row[0] for row in grid), *(row[-1] for row in grid)])
    frames = [(box, base) for box, base in _frames(grid) if grid[box[0]][box[1]] != bg]
    if not frames:
        return None
    (t, col0, b, r), base = max(frames, key=lambda x: (x[0][2] - x[0][0]) * (x[0][3] - x[0][1]))
    visible = {p for p, v in pixels.items() if v != bg and not (t <= p[0] <= b and col0 <= p[1] <= r)}
    result = [[base] * (r - col0 - 1) for _ in range(b - t - 1)]
    # Two disjoint fragments of the same outline share their palette.
    groups = []
    for part in _groups(visible):
        palette = {pixels[p] for p in part}
        for other in groups[:]:
            if any(pixels[p] in palette for p in other):
                groups.remove(other)
                part |= other
                palette.update(pixels[p] for p in other)
        groups.append(part)
    for part in groups:
        top, left, bottom, right = _bbox(part)
        by_parity = [[pixels[i, j] for i, j in part if (i + j) % 2 == phase] for phase in range(2)]
        colors = [_mode(group or [pixels[p] for p in part]) for group in by_parity]
        # The visible vertical edge supplies the pattern on the opposite edge.
        # Continue it around the hidden corner, alternating along the other side.
        for row in (top, bottom):
            for col in (left, right):
                mirror = row, left + right - col
                if (
                    t < row < b
                    and col0 < col < r
                    and mirror in part
                    and colors[(row + col) % 2] != pixels[mirror]
                ):
                    colors.reverse()
        for i in range(max(top, t + 1), min(bottom + 1, b)):
            for j in range(max(left, col0 + 1), min(right + 1, r)):
                if i in (top, bottom) or j in (left, right):
                    result[i - t - 1][j - col0 - 1] = colors[(i + j) % 2]
    return result


def _regularize(sequence):
    """Infer the shortest repeated sequence that accounts for the observed samples."""
    n = len(sequence)
    choices = []
    for period in range(1, n // 2 + 1):
        motif = [_mode(sequence[start::period]) for start in range(period)]
        clean = [motif[i % period] for i in range(n)]
        changed = sum(u != v for u, v in zip(sequence, clean))
        choices.append((3 * changed + period, period, clean))
    return min(choices)[2] if choices else list(sequence)


def _repair_strips(grid):
    result = [row[:] for row in grid]
    pixels = _cells(grid)
    bg = _mode([*grid[0], *grid[-1], *(row[0] for row in grid), *(row[-1] for row in grid)])
    for color in set(pixels.values()) - {bg}:
        for group in _groups(p for p, v in pixels.items() if v == color):
            t, col0, b, r = _bbox(group)
            if b - t < 2 or r - col0 < 2 or len(group) != 2 * (b - t + r - col0):
                continue
            if any(i not in (t, b) and j not in (col0, r) for i, j in group):
                continue
            if b - t <= r - col0:
                for i in range(t + 1, b):
                    result[i][col0 + 1 : r] = _regularize(grid[i][col0 + 1 : r])
            else:
                for j in range(col0 + 1, r):
                    line = _regularize([grid[i][j] for i in range(t + 1, b)])
                    for i, color_value in enumerate(line, t + 1):
                        result[i][j] = color_value
    return result


def _paint_outline(grid):
    """Associate the enclosed areas of the unpainted figure with their colored counterparts."""
    pixels = _cells(grid)
    background = _mode(pixels.values())
    objects = list(_groups((p for p, v in pixels.items() if v != background), diagonal=True))
    if len(objects) < 2:
        return None
    reference = max(objects, key=lambda part: (len({pixels[p] for p in part}), len(part)))
    outline = max((part for part in objects if part != reference), key=len)
    border = _mode(pixels[p] for p in outline)
    t, col0, b, r = _bbox(outline)
    result = [
        [border if (i, j) in outline else background for j in range(col0, r + 1)] for i in range(t, b + 1)
    ]
    holes = [
        region
        for region in _groups(
            (i, j) for i in range(t, b + 1) for j in range(col0, r + 1) if (i, j) not in outline
        )
        if not any(i in (t, b) or j in (col0, r) for i, j in region)
    ]
    swatches = []
    for ink in sorted({pixels[p] for p in reference} - {border}):
        for region in _groups(p for p in reference if pixels[p] == ink):
            swatches.append((region, ink))
    if not swatches or not holes:
        return None

    def center(region, box):
        y, x, bottom, right = box
        return (
            (sum(i for i, j in region) / len(region) - y + 0.5) / (bottom - y + 1),
            (sum(j for i, j in region) / len(region) - x + 0.5) / (right - x + 1),
        )

    # Match relative centers so that the panels can differ in scale and shape.
    target_centers = [center(region, (t, col0, b, r)) for region in holes]
    ref_box = _bbox(reference)
    src_centers = [center(region, ref_box) for region, _ in swatches]
    costs = sorted(
        ((y - u) ** 2 + (x - v) ** 2, i, j)
        for i, (y, x) in enumerate(target_centers)
        for j, (u, v) in enumerate(src_centers)
    )
    assignment = {}
    used = set()
    for _, i, j in costs:
        if i not in assignment and j not in used:
            assignment[i] = j
            used.add(j)
    for _, i, j in costs:
        assignment.setdefault(i, j)
    for i, region in enumerate(holes):
        for row, col in region:
            result[row - t][col - col0] = swatches[assignment[i]][1]
    return result


def _count_panes(grid):
    """Count rectangular partitions under noise and overlapping outlines."""
    pixels = _cells(grid)
    bg = _mode(pixels.values())
    layers = {v: {p for p, c in pixels.items() if c == v} for v in sorted(set(pixels.values()) - {bg})}
    if len(layers) < 2:
        return None

    def isolated(layer):
        return sum(all((i + di, j + dj) not in layer for di, dj in _DIRECTIONS) for i, j in layer)

    noise = max(layers, key=lambda c: isolated(layers[c]))
    del layers[noise]

    def panes(layer, top, left, bottom, right):
        # A real divider cannot have a blank gap. A crossing line of another
        # color can mask some of the evidence, especially at the endpoints.
        cuts = []
        for axis, a, b, u, v in ((0, top, bottom, left, right), (1, left, right, top, bottom)):
            for pos in range(a + 2, b - 1):
                segment = [(pos, i) if not axis else (i, pos) for i in range(u + 1, v)]
                if not segment or any(pixels[p] == bg for p in segment):
                    continue
                support = sum(p in layer for p in segment)
                if 2 * support >= len(segment):
                    cuts.append((support / len(segment), support, axis, pos))
        if not cuts:
            return 1
        _, _, axis, pos = max(cuts)
        if axis:
            return panes(layer, top, left, bottom, pos) + panes(layer, top, pos, bottom, right)
        return panes(layer, top, left, pos, right) + panes(layer, pos, left, bottom, right)

    counts = sorted((panes(layer, *_bbox(layer)), color) for color, layer in layers.items())
    width = counts[-1][0]
    if width > 30:
        return None
    return [[color] * count + [noise] * (width - count) for count, color in counts]


def _stamp_symbols(grid):
    """Replace sparse map points by full-size copies of the symbol, swapping its anchor color."""
    pixels = _cells(grid)
    bg = _mode(pixels.values())
    groups = list(_groups((p for p, v in pixels.items() if v != bg), diagonal=True))
    if not groups:
        return None
    shape = max(groups, key=len)
    ink = _mode(pixels[p] for p in shape)
    points = {p: v for p, v in pixels.items() if v != bg and p not in shape}
    anchors = [p for p, v in points.items() if v == ink]
    if len(anchors) != 1 or len(points) < 2:
        return None
    y, x = anchors[0]
    step = gcd(*(offset for i, j in points for offset in (i - y, j - x)))
    secondary = _mode(v for v in points.values() if v != ink)
    top, left, bottom, right = _bbox(shape)
    result = [[bg] * len(grid[0]) for _ in grid]
    for (i, j), color in points.items():
        row = ((i - y) // step) * (bottom - top + 1)
        col = ((j - x) // step) * (right - left + 1)
        for u, v in shape:
            if 0 <= u + row < len(grid) and 0 <= v + col < len(grid[0]):
                result[u + row][v + col] = secondary if color == ink else ink
    return result


def _route_symbols(grid):
    """Follow crossed wires between the two banks of three-cell symbols."""
    pixels = _cells(grid)
    wire = {8, 5}
    mask = 9
    bg = _mode(pixels.values())
    devices = {}
    for group in _groups((p for p, v in pixels.items() if v not in wire | {bg, mask}), diagonal=True):
        t, col0, b, r = _bbox(group)
        if b - t == r - col0 == 2:
            devices[t + 1, col0 + 1] = _mode(pixels[p] for p in group)
    if not devices:
        return None

    def contact_score(dy, dx):
        return sum(pixels.get((i + sign * dy, j + sign * dx)) in wire for i, j in devices for sign in (-2, 2))

    transpose = contact_score(0, 1) > contact_score(1, 0)
    if transpose:
        pixels = {(j, i): v for (i, j), v in pixels.items()}
        devices = {(j, i): v for (i, j), v in devices.items()}
    tracks = {p for p, v in pixels.items() if v in wire}
    if not tracks:
        return None
    first, _, last, _ = _bbox(tracks)
    # In each occluded rectangle, join collinear wires entering opposite faces.
    turns = {}
    for hidden in _groups(p for p, v in pixels.items() if v == mask):
        t, col0, b, r = _bbox(hidden)
        for y in range(t, b + 1):
            if (y, col0 - 1) in tracks and (y, r + 1) in tracks:
                tracks.update((y, x) for x in range(col0, r + 1))
        for x in range(col0, r + 1):
            if (t - 1, x) in tracks and (b + 1, x) in tracks:
                tracks.update((y, x) for y in range(t, b + 1))
        # If two outstanding stubs enter the cover, their connection bends inside.
        stubs = []
        for y, x in hidden - tracks:
            for dy, dx in _DIRECTIONS:
                tip = y - dy, x - dx
                if tip in tracks and tip not in hidden and (y - 2 * dy, x - 2 * dx) in tracks:
                    stubs.append((*tip, dy, dx))
        if len(stubs) == 2:
            for near, (y, x, dy, dx) in zip(stubs, reversed(stubs)):
                turns[near] = y, x, -dy, -dx

    def follow(y, x, dy):
        dx = 0
        seen = set()
        while (y, x, dy, dx) not in seen:
            seen.add((y, x, dy, dx))
            if (y == last and dy == 1) or (y == first and dy == -1):
                return x
            if (y, x, dy, dx) in turns:
                y, x, dy, dx = turns[y, x, dy, dx]
                continue
            for a, b in ((dy, dx), (dx, -dy), (-dx, dy)):
                if (y + a, x + b) in tracks:
                    y, x, dy, dx = y + a, x + b, a, b
                    break
            else:
                break
        return None

    upper = {x for y, x in tracks if y == first}
    lower = {x for y, x in tracks if y == last}
    pairs = {}
    for col in sorted(upper):
        dest = follow(first, col, 1)
        if dest in lower and dest not in pairs.values():
            pairs[col] = dest
    for col in sorted(lower - set(pairs.values())):
        origin = follow(last, col, -1)
        if origin in upper and origin not in pairs:
            pairs[origin] = col
    if len(upper) == len(lower) == len(pairs) + 1:
        pairs[(upper - pairs.keys()).pop()] = (lower - set(pairs.values())).pop()
    for start, end in pairs.items():
        src, dst = (first - 2, start), (last + 2, end)
        shade = devices.get(src, devices.get(dst))
        if shade is None:
            continue
        for (i, j), diamond in ((src, True), (dst, False)):
            for dr in range(-1, 2):
                for dc in range(-1, 2):
                    p = i + dr, j + dc
                    if p in pixels:
                        pixels[p] = shade if (abs(dr) + abs(dc) == 1) == diamond else bg
    return [
        [pixels[j, i] if transpose else pixels[i, j] for j in range(len(row))] for i, row in enumerate(grid)
    ]


RULES = {
    "01": _assemble,
    "04": _transfer_motif,
    "07": _uncover,
    "10": _repair_strips,
    "13": _paint_outline,
    "16": _count_panes,
    "19": _stamp_symbols,
    "22": _route_symbols,
}
