"""Grid transformations inferred from the written lessons."""

from collections import Counter
from functools import wraps
from itertools import permutations, product
from math import isqrt


def _checked(function):
    @wraps(function)
    def transform(grid):
        if not isinstance(grid, list) or not 1 <= len(grid) <= 30:
            return None
        if not isinstance(grid[0], list) or not 1 <= len(grid[0]) <= 30:
            return None
        width = len(grid[0])
        for row in grid:
            if not isinstance(row, list) or len(row) != width:
                return None
            if any(type(value) is not int or not 0 <= value <= 9 for value in row):
                return None
        return function(grid)

    return transform


def _counts(grid):
    return Counter(value for row in grid for value in row)


def _components(grid, background, *, diagonal=False, same_color=False):
    height, width = len(grid), len(grid[0])
    directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    if diagonal:
        directions.extend([(-1, -1), (-1, 1), (1, -1), (1, 1)])
    remaining = {(r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v != background}
    for r, c in product(range(height), range(width)):
        if (r, c) not in remaining:
            continue
        remaining.remove((r, c))
        piece = {(r, c)}
        stack = [(r, c)]
        while stack:
            i, j = stack.pop()
            for di, dj in directions:
                neighbor = i + di, j + dj
                if neighbor not in remaining:
                    continue
                if same_color and grid[i + di][j + dj] != grid[r][c]:
                    continue
                remaining.remove(neighbor)
                piece.add(neighbor)
                stack.append(neighbor)
        yield piece


def _bounds(points):
    rows, cols = zip(*points)
    return min(rows), min(cols), max(rows), max(cols)


@_checked
def reflecting_ray(grid):
    height, width = len(grid), len(grid[0])
    starts = [(i, j) for i, row in enumerate(grid) for j, v in enumerate(row) if v == 3]
    if len(starts) != 2:
        return None
    headings = []
    for (i, j), (r, c) in permutations(starts):
        dr, dc = r - i, c - j
        if abs(dr) + abs(dc) == 1 and not (0 <= i - dr < height and 0 <= j - dc < width):
            headings.append((r, c, dr, dc))
    if len(headings) != 1:
        return None
    r, c, dr, dc = headings[0]
    result = [row[:] for row in grid]
    seen = set()
    while (r, c, dr, dc) not in seen:
        seen.add((r, c, dr, dc))
        i, j = r + dr, c + dc
        if not (0 <= i < height and 0 <= j < width):
            break
        if grid[i][j] == 8:
            slopes = {
                x * y
                for x, y in product((-1, 1), repeat=2)
                if 0 <= i + x < height and 0 <= j + y < width and grid[i + x][j + y] == 8
            }
            if len(slopes) != 1:
                return None
            slope = slopes.pop()
            dr, dc = slope * dc, slope * dr
        else:
            r, c = i, j
            if grid[r][c] == 7:
                result[r][c] = 3
    return result


@_checked
def insert_comb(grid):
    height, width = len(grid), len(grid[0])
    pins = {}
    for r, row in enumerate(grid):
        for c, color in enumerate(row):
            if color not in (0, 5):
                pins.setdefault(c, []).append((r, color))
    if not pins:
        return None
    first, last = min(pins), max(pins)
    frame_left = first - 2
    if frame_left <= 0:
        return None
    comb = [(r, c) for r, row in enumerate(grid) for c in range(frame_left) if row[c] == 5]
    if not comb:
        return None
    _, left, base, right = _bounds(comb)
    shift = first - left
    if (
        right + shift >= width
        or right + shift < last
        or not all(grid[base][c] == 5 for c in range(left, right + 1))
    ):
        return None

    # Locate the underside of the solid top border, above all the pins.
    first_color_row = min(cells[0][0] for cells in pins.values())
    border = [r for r in range(first_color_row) if all(grid[r][c] == 5 for c in range(frame_left, last + 1))]
    if not border:
        return None
    underside = border[0] + 1
    while underside in border:
        underside += 1
    tooth_tops = {}
    result = [row[:] for row in grid]
    for r, c in comb:
        result[r][c] = 0
        target = c + shift
        tooth_tops[target] = min(tooth_tops.get(target, height), r)
    for c, cells in pins.items():
        top = tooth_tops.get(c)
        if top is None or top < underside:
            return None
        color = cells[0][1]
        if any(value != color for _, value in cells):
            return None
        for r, _ in cells:
            result[r][c] = 0
        for r in range(underside, top):
            result[r][c] = color if r >= top - len(cells) else 5
    for r, c in comb:
        result[r][c + shift] = 5
    return result


@_checked
def topple_dominoes(grid):
    height, width = len(grid), len(grid[0])
    if any(value not in (0, 1, 2) for value in grid[0]) or any(row != grid[0] for row in grid):
        return None
    result = [row[:] for row in grid]
    next_hit = -1
    for c, value in enumerate(grid[0]):
        if not value:
            continue
        if c < next_hit:
            return None
        if value == 1 or c == next_hit:
            for row in result:
                row[c] = 0
            next_hit = c + height
            for j in range(c, min(width, next_hit)):
                result[-1][j] = value
    return result


def _lines(height, width, dr, dc):
    if dr:
        rows = range(height) if dr > 0 else range(height - 1, -1, -1)
        return [[(r, c) for r in rows] for c in range(width)]
    cols = range(width) if dc > 0 else range(width - 1, -1, -1)
    return [[(r, c) for c in cols] for r in range(height)]


@_checked
def extend_dots(grid):
    best_score = (0, 0)
    best_lines = []
    for dr, dc in ((0, 1), (-1, 0), (0, -1), (1, 0)):
        pairs = []
        unpaired = 0
        for line in _lines(len(grid), len(grid[0]), dr, dc):
            values = [grid[r][c] for r, c in line]
            if not any(values):
                continue
            if values[0] and values[0] in values[1:]:
                pairs.append((line, values, values.index(values[0], 1)))
            else:
                unpaired += 1
        score = len(pairs), -unpaired
        if score > best_score:
            best_score, best_lines = score, pairs
    if not best_lines:
        return None
    result = [row[:] for row in grid]
    for line, values, step in best_lines:
        color = values[0]
        dots = []
        for i in range(0, len(line), step):
            dots.append(line[i])
            if values[i] not in (0, color):
                color = values[i]
                break
        for r, c in dots:
            result[r][c] = color
    return result


@_checked
def nested_squares(grid):
    colors = [color for color, _ in _counts(grid).most_common() if color != 7]
    if not colors:
        return None
    size = 2 * len(colors) - 1
    return [[colors[min(r, c, size - 1 - r, size - 1 - c)] for c in range(size)] for r in range(size)]


@_checked
def tile_mask(grid):
    background = _counts(grid).most_common(1)[0][0]
    pieces = list(_components(grid, background, diagonal=True))
    if len(pieces) != 2:
        return None
    masks = [piece for piece in pieces if len({grid[r][c] for r, c in piece}) == 1]
    if len(masks) != 1:
        return None
    mask = masks[0]
    tile = next(piece for piece in pieces if piece is not mask)
    mr, mc, mb, me = _bounds(mask)
    tr, tc, tb, te = _bounds(tile)
    height, width = tb - tr + 1, te - tc + 1
    out_h, out_w = height * (mb - mr + 1), width * (me - mc + 1)
    if max(out_h, out_w) > 30:
        return None
    result = [[background] * out_w for _ in range(out_h)]
    for r, c in mask:
        for i, j in tile:
            result[(r - mr) * height + i - tr][(c - mc) * width + j - tc] = grid[i][j]
    return result


@_checked
def fit_piece(grid):
    width = len(grid[0])
    pieces = list(_components(grid, 7, diagonal=True, same_color=True))
    loose = [piece for piece in pieces if any(c == 0 for _, c in piece)]
    if len(loose) != 1:
        return None
    piece = loose[0]
    pr, pc, _, _ = _bounds(piece)
    i, j = next(iter(piece))
    color = grid[i][j]
    fits = []
    for target in pieces:
        if target is piece:
            continue
        i, j = next(iter(target))
        if grid[i][j] != color:
            continue
        top, left, bottom, right = _bounds(target)
        if right != width - 1:
            continue
        rect_width, remainder = divmod(len(piece) + len(target), bottom - top + 1)
        start = width - rect_width
        if remainder or start < 0 or left < start:
            continue
        missing = set(product(range(top, bottom + 1), range(start, width))) - target
        if not missing:
            continue
        mr, mc, _, _ = _bounds(missing)
        if {(r - pr + mr, c - pc + mc) for r, c in piece} != missing:
            continue
        if all(grid[r][c] == 7 or (r, c) in piece for r, c in missing):
            fits.append(missing)
    if len(fits) != 1:
        return None
    result = [row[:] for row in grid]
    for r, c in piece:
        result[r][c] = 7
    for r, c in fits[0]:
        result[r][c] = color
    return result


def _normalize(points):
    top, left, _, _ = _bounds(points)
    return frozenset((r - top, c - left) for r, c in points)


def _placements(piece, side, corner):
    shape = _normalize(piece)
    options = []
    for _ in range(4):
        _, _, bottom, right = _bounds(shape)
        if bottom >= side or right >= side:
            return []
        dr = side - 1 - bottom if corner >= 2 else 0
        dc = side - 1 - right if corner % 2 else 0
        placed = frozenset((r + dr, c + dc) for r, c in shape)
        if placed not in options:
            options.append(placed)
        shape = frozenset((c, bottom - r) for r, c in shape)
    return options


@_checked
def assemble_square(grid):
    pieces = list(_components(grid, 0))
    if len(pieces) != 4:
        return None
    area = sum(map(len, pieces))
    side = isqrt(area)
    if side * side != area:
        return None
    keys = []
    for index, piece in enumerate(pieces):
        for r, c in piece:
            square = ((r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1))
            if piece.issuperset(square):
                colors = [grid[i][j] for i, j in square]
                if len(set(colors)) == 4:
                    keys.append((index, colors))
    if len(keys) != 1:
        return None
    index, colors = keys[0]
    fixed = _normalize(pieces.pop(index))
    if any(r >= side or c >= side for r, c in fixed):
        return None
    choices = {
        (i, corner): [p for p in _placements(piece, side, corner) if fixed.isdisjoint(p)]
        for i, piece in enumerate(pieces)
        for corner in (1, 2, 3)
    }
    for i, j, k in permutations(range(3)):
        for a, b, d in product(choices[i, 1], choices[j, 2], choices[k, 3]):
            if not (a.isdisjoint(b) and a.isdisjoint(d) and b.isdisjoint(d)):
                continue
            # The disjoint pieces lie inside the square and have exactly its area.
            result = [[0] * side for _ in range(side)]
            for color, points in zip(colors, (fixed, a, b, d)):
                for r, c in points:
                    result[r][c] = color
            return result
    return None


@_checked
def fill_bands(grid):
    background = _counts(grid).most_common(1)[0][0]
    positions = {}
    for row in grid:
        for c, v in enumerate(row):
            if v != background:
                positions.setdefault(v, []).append(c)
    if not positions:
        return None
    bands = sorted((min(cols), max(cols), v) for v, cols in positions.items())
    result = [row[:] for row in grid]
    for i, (left, right, _) in enumerate(bands):
        if i and left <= bands[i - 1][1]:
            return None
        color = bands[(i + 1) % len(bands)][2]
        for row in result:
            for c in range(left, right + 1):
                if row[c] == background:
                    row[c] = color
    return result


@_checked
def fill_diagonals(grid):
    height, width = len(grid), len(grid[0])
    spans = {}
    for r, row in enumerate(grid):
        for c, value in enumerate(row):
            if value == 8 or (r > 0 and c + 1 < width and grid[r - 1][c + 1] != 8):
                continue
            i, j = r, c
            while i + 1 < height and j > 0 and grid[i + 1][j - 1] != 8:
                i, j = i + 1, j - 1
            axis = r + c
            for diff in range(r - c, i - j + 1):
                low, high = spans.get(diff, (axis, axis))
                spans[diff] = min(low, axis), max(high, axis)
    result = [row[:] for row in grid]
    for r, row in enumerate(grid):
        for c, v in enumerate(row):
            if v == 8 and r - c in spans:
                low, high = spans[r - c]
                if low < r + c < high:
                    result[r][c] = 2
    return result


RULES = {
    "01": reflecting_ray,
    "04": insert_comb,
    "07": topple_dominoes,
    "10": extend_dots,
    "13": nested_squares,
    "16": tile_mask,
    "19": fit_piece,
    "22": assemble_square,
    "25": fill_bands,
    "28": fill_diagonals,
}
