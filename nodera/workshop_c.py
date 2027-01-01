"""Geometric transformations on single grids."""

from collections import Counter, defaultdict
from itertools import groupby, pairwise

_ORTHOGONAL = ((0, 1), (1, 0), (0, -1), (-1, 0))
_AROUND = _ORTHOGONAL + ((1, 1), (1, -1), (-1, 1), (-1, -1))


def _neighbors(cell, steps=_AROUND):
    r, c = cell
    for dr, dc in steps:
        yield r + dr, c + dc


def _regions(cells, steps=_ORTHOGONAL):
    remaining = set(cells)
    while remaining:
        pending = [remaining.pop()]
        region = set(pending)
        while pending:
            for point in _neighbors(pending.pop(), steps):
                if point in remaining:
                    remaining.remove(point)
                    region.add(point)
                    pending.append(point)
        yield region


def _cells(grid):
    return {(r, c): color for r, row in enumerate(grid) for c, color in enumerate(row)}


def _join_pieces(grid):
    """Slide each right-hand piece onto its complementary left profile."""
    background = grid[0][0]
    bands = []
    for blank, rows in groupby(grid, key=lambda row: all(x == background for x in row)):
        if blank:
            continue
        left = []
        right = []
        for row in rows:
            first, last = row[0], row[-1]
            if first == last or background in (first, last):
                return None
            a, b = row.count(first), row.count(last)
            if row != [first] * a + [background] * (len(row) - a - b) + [last] * b:
                return None
            left.append(row[:a])
            right.append(row[-b:])
        bands.append((left, right))
    if not bands:
        return None
    total = sum(len(row) for pair in bands for part in pair for row in part)
    width, remainder = divmod(total, sum(len(left) for left, _ in bands))
    if remainder or width > len(grid[0]):
        return None
    by_profile = defaultdict(list)
    for _, right in reversed(bands):
        by_profile[tuple(map(len, right))].append(right)
    out = []
    for left, _ in bands:
        fits = by_profile[tuple(width - len(row) for row in left)]
        if not fits:
            return None
        right = fits.pop()
        out.extend(a + b + [background] * (len(grid[0]) - width) for a, b in zip(left, right))
    it = iter(out)
    return [next(it) if row[0] != background else row[:] for row in grid]


def _fill_circuits(grid):
    """Trace each colored lead across attached loops, keeping crossing leads separate."""
    values = _cells(grid)
    counts = Counter(values.values())
    background = counts.most_common(1)[0][0]
    sources = {}
    for point, color in values.items():
        if counts[color] != 1:
            continue
        adjacent = {values[q] for q in _neighbors(point) if q in values}
        if len(adjacent) == 1 and background not in adjacent:
            sources[point] = adjacent.pop()
    if not sources:
        return None
    leads = set(sources.values())
    sockets = defaultdict(list)
    interiors = []
    for area in _regions(p for p, x in values.items() if x == background):
        rim = {q for p in area for q in _neighbors(p, _ORTHOGONAL) if q in values and q not in area}
        colors = {values[q] for q in rim}
        if len(colors) != 1 or colors & leads:
            continue
        contacts = {q for p in rim for q in _neighbors(p) if values.get(q) in leads}
        for q in contacts:
            sockets[q].append(len(interiors))
        interiors.append((area, contacts))

    result = [row[:] for row in grid]
    for source, lead in sources.items():
        pending = [source]
        seen = {source}
        filled = set()
        while pending:
            p = pending.pop()
            options = set(_neighbors(p))
            # A wire can pass underneath a crossing wire for one cell.
            for crossing in tuple(options):
                if values.get(crossing) in leads and values[crossing] != lead:
                    options.update(_neighbors(crossing))
            for index in sockets[p]:
                if index in filled:
                    continue
                filled.add(index)
                inside, contacts = interiors[index]
                options.update(contacts)
                for r, c in inside:
                    result[r][c] = values[source]
            for q in options:
                if q not in seen and values.get(q) == lead:
                    seen.add(q)
                    pending.append(q)
    return result


def _rotate_bars(grid):
    """Cycle colors one bar to the right and heights one to the left."""
    background = grid[0][0]
    h = len(grid)
    bars = []
    for j, col in enumerate(zip(*grid)):
        color = col[-1]
        if color == background:
            if any(x != background for x in col):
                return None
            continue
        height = col.count(color)
        if col != (background,) * (h - height) + (color,) * height:
            return None
        bars.append((j, color, height))
    n = len(bars)
    if n < 2:
        return None
    result = [[background] * len(grid[0]) for _ in grid]
    for i, (j, _, _) in enumerate(bars):
        for row in range(h - bars[(i + 1) % n][2], h):
            result[row][j] = bars[i - 1][1]
    return result


def _expand_pattern(grid):
    """Infer a scaled copy's origin and pitch from an existing pair of squares."""
    values = _cells(grid)
    background = Counter(values.values()).most_common(1)[0][0]
    dots, blocks = {}, []
    for region in _regions(p for p, x in values.items() if x != background):
        r, c = min(region)
        color = values[r, c]
        if len(region) == 1:
            dots[r, c] = color
            continue
        side = max(i for i, j in region) - r + 1
        if not all(values.get((i, j)) == color for i in range(r, r + side) for j in range(c, c + side)):
            return None
        if len(region) != side * side:
            return None
        blocks.append((r, c, side, color))
    if len(blocks) != 2 or len(dots) < 2:
        return None
    (top, left, side, a), (bottom, right, size, b) = sorted(blocks)
    if side != size or top != bottom:
        return None
    axes = [sorted(set(axis)) for axis in zip(*dots)]
    spacing = min(y - x for axis in axes for x, y in pairwise(axis))
    pitch = right - left
    for axis, size in zip(axes, (len(grid), len(grid[0]))):
        if (axis[-1] - axis[0]) * pitch > (size - side) * spacing:
            return None
    for first, color in dots.items():
        if color != a or dots.get((first[0], first[1] + spacing)) != b:
            continue
        copy = {}
        for (i, j), color in dots.items():
            dr, rx = divmod((i - first[0]) * pitch, spacing)
            dc, ry = divmod((j - first[1]) * pitch, spacing)
            if rx or ry:
                break
            for r in range(top + dr, top + dr + side):
                for c in range(left + dc, left + dc + side):
                    copy[r, c] = color
        else:
            if all(values.get(p) in (background, x) and p not in dots for p, x in copy.items()):
                result = [row[:] for row in grid]
                for (i, j), color in copy.items():
                    result[i][j] = color
                return result
    return None


def _attract_points(grid):
    """Bring the nearest point onto the rectangle and the others up to its sides."""
    values = _cells(grid)
    palette = Counter(values.values())
    if len(palette) != 3:
        return None
    (background, _), (block, _), (dot, _) = palette.most_common()
    rows, cols = zip(*(p for p, x in values.items() if x == block))
    top, bottom, left, right = min(rows), max(rows), min(cols), max(cols)
    if palette[block] != (bottom - top + 1) * (right - left + 1):
        return None
    result = [[2 if x == block else background for x in row] for row in grid]
    targets = []
    for (r, c), color in values.items():
        if color != dot:
            continue
        i = min(bottom, max(top, r))
        j = min(right, max(left, c))
        if i != r and j != c:
            return None
        distance = abs(r - i) + abs(c - j)
        targets.append((distance, i, j, (r - i) // distance, (c - j) // distance))
    shortest = min(targets)[0]
    for distance, i, j, dr, dc in targets:
        if distance > shortest:
            i += dr
            j += dc
        result[i][j] = dot
    return result


def _combine_panels(grid):
    """Use the marked side of a divider for one pattern, the other side for the next."""
    h, w = len(grid), len(grid[0])
    frame = grid[0][0]
    dividers = [j for j in range(w) if all(row[j] == frame for row in grid)]
    if h < 3 or len(dividers) != 5 or dividers[0] != 0 or dividers[-1] != w - 1:
        return None
    if len({b - a for a, b in pairwise(dividers)}) != 1:
        return None
    starts = [j + 1 for j in dividers[:-1]]
    background = grid[1][starts[-1]]
    domain = {(r, c) for r in range(1, h - 1) for c in range(dividers[1] - 1)}
    ink = {p for p in domain if grid[p[0]][starts[0] + p[1]] != background}
    pieces = sorted(_regions(ink, _AROUND), key=len)
    if len(pieces) != 2 or len(pieces[0]) != 1:
        return None
    marker, line = pieces
    fields = list(_regions(domain - line))
    if len(fields) != 2:
        return None
    marked = next(field for field in fields if marker <= field)
    result = [row[:] for row in grid]
    for r, c in domain:
        a, b = grid[r][starts[1] + c], grid[r][starts[2] + c]
        if (r, c) in marked or ((r, c) in line and a != background):
            result[r][starts[3] + c] = a
        else:
            result[r][starts[3] + c] = b
    return result


RULES = {
    "03": _join_pieces,
    "06": _fill_circuits,
    "09": _rotate_bars,
    "12": _expand_pattern,
    "15": _attract_points,
    "18": _combine_panels,
}
