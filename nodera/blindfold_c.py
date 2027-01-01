"""Grid algorithms based on geometry, object correspondences, and local analogies."""

from collections import Counter, defaultdict
from itertools import islice
from math import gcd


def _background(grid):
    return Counter(value for row in grid for value in row).most_common(1)[0][0]


def _masks(grid, background):
    masks = defaultdict(set)
    for i, row in enumerate(grid):
        for j, value in enumerate(row):
            if value != background:
                masks[value].add((i, j))
    return masks


def _box(points):
    rows, cols = zip(*points)
    return min(rows), min(cols), max(rows) + 1, max(cols) + 1


def _neighbors(i, j, diagonal=True):
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            if (di or dj) and (diagonal or not di * dj):
                yield i + di, j + dj


def _components(points, diagonal=True):
    pending = set(points)
    for start in sorted(pending):
        if start not in pending:
            continue
        pending.remove(start)
        stack = [start]
        component = {start}
        while stack:
            for p in _neighbors(*stack.pop(), diagonal):
                if p in pending:
                    pending.remove(p)
                    component.add(p)
                    stack.append(p)
        yield component


def _outline_reachable(grid):
    """Trace the outside of the floor accessible from the start marker."""
    h, w = len(grid), len(grid[0])
    floor = {(i, j) for i, row in enumerate(grid) for j, x in enumerate(row) if x != 1}
    region = next((s for s in _components(floor, False) if any(grid[i][j] == 6 for i, j in s)), None)
    if not region:
        return None
    blocked = {(i, j) for i in range(h) for j in range(w)} - floor
    output = [[8] * w for _ in range(h)]
    for wall in _components(blocked):
        if any(p in region for q in wall for p in _neighbors(*q)):
            for i, j in wall:
                output[i][j] = 1

    # Flood the complement from just outside the board, leaving internal islands alone.
    exterior = set()
    complement = {(i, j) for i in range(-1, h + 1) for j in range(-1, w + 1)} - region
    for component in _components(complement):
        if (-1, -1) in component:
            exterior = component
            break
    for i, j in region:
        if grid[i][j] == 6:
            output[i][j] = 6
        elif any(p in exterior for p in _neighbors(i, j)):
            output[i][j] = 7
    return output


def _unit_pixels(grid, points):
    """Remove integer magnification using the common divisor of all run boundaries."""
    top, left, bottom, right = _box(points)
    scale = gcd(bottom - top, right - left)
    for i, j in points:
        if (i - 1, j) not in points or grid[i - 1][j] != grid[i][j]:
            scale = gcd(scale, i - top)
        if (i, j - 1) not in points or grid[i][j - 1] != grid[i][j]:
            scale = gcd(scale, j - left)
        if (i + 1, j) not in points:
            scale = gcd(scale, i - top + 1)
        if (i, j + 1) not in points:
            scale = gcd(scale, j - left + 1)
    pixels = {((i - top) // scale, (j - left) // scale): grid[i][j] for i, j in points}
    return top, left, scale, pixels


def _exchange_motifs(grid):
    """Exchange the two motifs at every scale, aligning their shared colored core."""
    bg = _background(grid)
    foreground = set().union(*_masks(grid, bg).values())
    pieces = [_unit_pixels(grid, group) for group in _components(foreground)]
    motifs = []
    for _, _, _, pixels in pieces:
        if pixels not in motifs:
            motifs.append(pixels)
    if len(motifs) != 2:
        return None
    a, b = motifs
    votes = Counter((i - r, j - c) for (i, j), x in a.items() for (r, c), y in b.items() if x == y)
    if not votes:
        return None

    def score(offset):
        dy, dx = offset
        overlap = sum((r + dy, c + dx) in a for r, c in b)
        return votes[offset], overlap, -abs(dy) - abs(dx), offset

    dy, dx = max(votes, key=score)
    h, w = len(grid), len(grid[0])
    output = [[bg] * w for _ in range(h)]
    for top, left, scale, pixels in pieces:
        if pixels == a:
            replacement, sy, sx = b, dy, dx
        else:
            replacement, sy, sx = a, -dy, -dx
        for (row, col), value in replacement.items():
            y, x = top + (row + sy) * scale, left + (col + sx) * scale
            for i in range(max(0, y), min(h, y + scale)):
                for j in range(max(0, x), min(w, x + scale)):
                    output[i][j] = value
    return output


def _sort_tiles(grid):
    """Stack hollow tiles at left and solid tiles at right in reading order."""
    bg = _background(grid)
    tiles = []
    for mask in _masks(grid, bg).values():
        for points in _components(mask, False):
            i, j, end_i, end_j = _box(points)
            side = end_i - i
            if side == end_j - j and side >= 3:
                tiles.append((i, j, side, len(points) == side * side))
    if not tiles:
        return None
    side = max(t[2] for t in tiles)
    columns = [[], []]
    for i, j, n, solid in sorted(tiles):
        if n == side:
            columns[solid].append([row[j : j + n] for row in grid[i : i + n]])
    height = max(map(len, columns)) * side
    if height > 30 or 2 * side > 30:
        return None
    output = [[bg] * (2 * side) for _ in range(height)]
    for col, tiles in enumerate(columns):
        for pos, tile in enumerate(tiles):
            for i, line in enumerate(tile):
                output[side * pos + i][col * side : (col + 1) * side] = line
    return output


def _mirror_cleanup(grid):
    """Keep only cells having a partner across the best vertical reflection axis."""
    bg = _background(grid)
    output = [[bg] * len(grid[0]) for _ in grid]
    for mask in _masks(grid, bg).values():
        for points in _components(mask):
            _, left, _, right = _box(points)
            votes = Counter()
            rows = defaultdict(list)
            for i, j in points:
                rows[i].append(j)
            for cols in rows.values():
                votes.update(u + v for u in cols for v in cols)
            axis = max(votes, key=lambda a: (votes[a], -abs(a - (left + right - 1)), -a))
            for i, j in points:
                if (i, axis - j) in points:
                    output[i][j] = grid[i][j]
    return output


def _perforate_tiles(grid):
    """Cut each small symbol out of the solid tile with its color, retaining a margin."""
    bg = _background(grid)
    masks = _masks(grid, bg)
    squares = []
    for value, mask in masks.items():
        for points in _components(mask, False):
            i, j, end_i, end_j = _box(points)
            n = end_i - i
            if n == end_j - j and n >= 3 and n * n == len(points):
                squares.append((n, i, j, value, points))
    if not squares:
        return None
    side = max(s[0] for s in squares)
    tiles = [s for s in squares if s[0] == side]
    blocks = set().union(*(points for _, _, _, _, points in tiles))
    top, left, bottom, right = _box(blocks)
    top, left = top - 1, left - 1
    h, w = bottom + 1 - top, right + 1 - left
    if h > 30 or w > 30:
        return None
    output = [[bg] * w for _ in range(h)]
    for _, i, j, value, points in tiles:
        for r, c in points:
            output[r - top][c - left] = value
        motif = masks[value] - blocks
        if motif:
            y, x, y1, x1 = _box(motif)
            oy = i - top + (side - (y1 - y)) // 2
            ox = j - left + (side - (x1 - x)) // 2
            for r, c in motif:
                if 0 < oy + r - y < h - 1 and 0 < ox + c - x < w - 1:
                    output[oy + r - y][ox + c - x] = bg
    return output


def _join_strips(a, b, bg):
    """Match a suffix against a prefix on the strips' common horizontal midline."""
    ha, hb = len(a), len(b)
    wa, wb = len(a[0]), len(b[0])
    h = max(ha, hb)
    ya, yb = (h - ha) // 2, (h - hb) // 2
    for overlap in range(min(wa, wb), 0, -1):
        xa = wa - overlap
        matches = 0
        for y in range(max(ya, yb), min(ya + ha, yb + hb)):
            suffix = a[y - ya][xa:]
            if suffix != b[y - yb][:overlap]:
                break
            matches += sum(x != bg for x in suffix)
        else:
            if matches and xa + wb <= 30:
                merged = [[bg] * (xa + wb) for _ in range(h)]
                for i, row in enumerate(a):
                    merged[ya + i][:wa] = row
                for i, row in enumerate(b):
                    merged[yb + i][xa:] = row
                return matches, overlap, merged
    return None


def _assemble_strips(grid):
    """Stitch fragments together at the largest exact shared end patterns."""
    bg = _background(grid)
    strips = []
    for points in _components(set().union(*_masks(grid, bg).values())):
        top, left, bottom, right = _box(points)
        strips.append([row[left:right] for row in grid[top:bottom]])
    if not strips or len(strips) > 20:
        return None
    while len(strips) > 1:
        best = None
        for i, a in enumerate(strips):
            for j, b in enumerate(strips):
                if i == j:
                    continue
                joined = _join_strips(a, b, bg)
                if joined is not None:
                    matches, width, merged = joined
                    if best is None or (matches, width) > best[:2]:
                        best = matches, width, i, j, merged
        if best is None:
            return None
        _, _, i, j, merged = best
        strips = [s for k, s in enumerate(strips) if k not in (i, j)] + [merged]
    return strips[0]


def _fit_key(grid):
    """Fit one end of a two-color key exactly into the socket on the board edge."""
    bg = _background(grid)
    masks = _masks(grid, bg)
    if len(masks) != 3:
        return None
    h, w = len(grid), len(grid[0])
    for shell, fixed in masks.items():
        top, left, bottom, right = _box(fixed)
        if top and left and bottom < h and right < w:
            continue
        gap = {(i, j) for i in range(top, bottom) for j in range(left, right)} - fixed
        if not gap:
            continue
        gy, gx = min(gap)
        a, b = (x for x in masks if x != shell)
        swap = {a: b, b: a}
        for end in (a, b):
            if len(masks[end]) != len(gap):
                continue
            for reflected in (False, True):
                key = {(-i if reflected else i, j): c for c in (a, b) for i, j in masks[c]}
                for _ in range(4):
                    y, x = min(p for p, c in key.items() if c == end)
                    translated = {(i - y + gy, j - x + gx): c for (i, j), c in key.items()}
                    if all(translated.get(p) == end for p in gap) and all(
                        0 <= i < h and 0 <= j < w and (i, j) not in fixed for i, j in translated
                    ):
                        output = [[bg] * w for _ in range(h)]
                        for i, j in fixed:
                            output[i][j] = shell
                        for (i, j), color in translated.items():
                            output[i][j] = swap[color] if reflected else color
                        return output
                    key = {(-j, i): c for (i, j), c in key.items()}
    return None


def _frames(grid):
    """Enumerate uniform rectangular borders using the run lengths of their four sides."""
    h, w = len(grid), len(grid[0])
    across = [[1] * w for _ in range(h)]
    down = [[1] * w for _ in range(h)]
    for i in reversed(range(h)):
        for j in reversed(range(w)):
            color = grid[i][j]
            if j + 1 < w and grid[i][j + 1] == color:
                across[i][j] += across[i][j + 1]
            if i + 1 < h and grid[i + 1][j] == color:
                down[i][j] += down[i + 1][j]
            if color:
                for bottom in range(i + 2, i + down[i][j]):
                    width = min(across[i][j], across[bottom][j])
                    for right in range(j + 2, j + width):
                        if down[i][right] > bottom - i:
                            yield i, j, bottom, right, color


def _panel_pairs(grid):
    """Find two framed pairs of equally sized panels, with one empty panel."""
    frames = sorted(islice(_frames(grid), 3001))
    if len(frames) > 3000:
        return None
    sizes = defaultdict(list)
    for frame in frames:
        i, j, y, x, color = frame
        sizes[y - i, x - j, color].append(frame)
    for group in sizes.values():
        if len(group) != 4:
            continue
        contents = [[row[j + 1 : x] for row in grid[i + 1 : y]] for i, j, y, x, _ in group]
        empty = [k for k, panel in enumerate(contents) if not any(map(any, panel))]
        if len(empty) != 1:
            continue
        blank = empty[0]
        pairs = {}
        for top, left, bottom, right, color in frames:
            inside = tuple(
                k
                for k, (i, j, y, x, _) in enumerate(group)
                if top < i and left < j and bottom > y and right > x
            )
            if len(inside) == 2:
                area = (bottom - top) * (right - left)
                pairs[inside] = max(pairs.get(inside, (0, 0)), (area, color))
        for pair, (_, new_color) in pairs.items():
            if blank not in pair:
                continue
            other = tuple(k for k in range(4) if k not in pair)
            if other not in pairs:
                continue
            _, old_color = pairs[other]
            missing = pair.index(blank)
            source = contents[other[1 - missing]]
            target = contents[other[missing]]
            query = contents[pair[1 - missing]]
            return source, target, query, old_color, new_color
    return None


def _panel_variants(panel, ink):
    """Simple geometric relations a complete pair of panels can demonstrate."""
    h, w = len(panel), len(panel[0])
    marks = {(i, j) for i in range(h) for j in range(w) if panel[i][j]}
    if not marks:
        return
    rotated = panel
    for _ in range(4):
        yield rotated
        yield [line[::-1] for line in rotated]
        rotated = [list(line) for line in zip(*rotated[::-1])]

    def add(cells):
        return [
            [x or (ink if (i, j) in cells else 0) for j, x in enumerate(row)] for i, row in enumerate(panel)
        ]

    # Link points on a shared line, or project their lines to the edge.
    for directions in (((0, 1), (1, 0)), ((1, 1), (1, -1)), ((0, 1),), ((1, 0),)):
        links, rays = set(), set()
        for di, dj in directions:
            lines = defaultdict(list)
            for i in range(h):
                for j in range(w):
                    lines[i * dj - j * di].append((i, j))
            for line in lines.values():
                hits = [k for k, p in enumerate(line) if p in marks]
                if hits:
                    links.update(line[hits[0] : hits[-1] + 1])
                    rays.update(line)
        yield add(links)
        yield add(rays)
    top, left, bottom, right = _box(marks)
    box = {(i, j) for i in range(top, bottom) for j in range(left, right)}
    yield add(box)
    yield add({(i, j) for i, j in box if i in (top, bottom - 1) or j in (left, right - 1)})
    for diagonal in (False, True):
        yield add({p for i, j in marks for p in _neighbors(i, j, diagonal)})
        yield [
            [x if any(p not in marks for p in _neighbors(i, j, diagonal)) else 0 for j, x in enumerate(row)]
            for i, row in enumerate(panel)
        ]
    holes = set()
    spaces = {(i, j) for i in range(h) for j in range(w)} - marks
    for region in _components(spaces, False):
        if all(0 < i < h - 1 and 0 < j < w - 1 for i, j in region):
            holes.update(region)
    yield add(holes)


def _complete_analogy(grid):
    """Transfer the relationship of one framed pair to the incomplete pair."""
    groups = _panel_pairs(grid)
    if groups is None:
        return None
    source, target, query, old_ink, new_ink = groups

    # The enclosing border names the drawing color for each pair.
    def recolor(panel):
        return [[new_ink if x == old_ink else x for x in line] for line in panel]

    source, target = recolor(source), recolor(target)
    for a, b in ((source, target), (target, source)):
        changes = defaultdict(set)
        for ra, rb in zip(a, b):
            for xa, xb in zip(ra, rb):
                changes[xa].add(xb)
        if all(len(values) == 1 for values in changes.values()):
            mapping = {x: next(iter(values)) for x, values in changes.items()}
            return [[mapping.get(x, x) for x in row] for row in query]
        for candidate, answer in zip(_panel_variants(a, new_ink), _panel_variants(query, new_ink)):
            if candidate == b:
                return answer
    return None


RULES = {
    "03": _outline_reachable,
    "06": _complete_analogy,
    "09": _exchange_motifs,
    "12": _sort_tiles,
    "15": _assemble_strips,
    "18": _fit_key,
    "21": _mirror_cleanup,
    "24": _perforate_tiles,
}
