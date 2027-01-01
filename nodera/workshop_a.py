"""Grid transformations learned from paired examples."""

from collections import Counter
from itertools import product


def _regions(grid, background):
    """Yield the four-connected regions of each non-background color."""
    height, width = len(grid), len(grid[0])
    seen = set()
    for r, row in enumerate(grid):
        for c, color in enumerate(row):
            if color == background or (r, c) in seen:
                continue
            region = [(r, c)]
            seen.add((r, c))
            for y, x in region:
                for pt in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    i, j = pt
                    if 0 <= i < height and 0 <= j < width and grid[i][j] == color and pt not in seen:
                        region.append(pt)
                        seen.add(pt)
            yield color, region


def _separate(grid):
    """Slide each attached piece away from its stationary support to the border."""
    height, width = len(grid), len(grid[0])
    background, anchor = 7, 9
    out = [[background] * width for _ in grid]
    moved = False
    for color, region in _regions(grid, background):
        dy = dx = 0
        if color != anchor:
            directions = {
                (dr, dc)
                for r, c in region
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                if 0 <= r - dr < height and 0 <= c - dc < width and grid[r - dr][c - dc] == anchor
            }
            if len(directions) > 1:
                return None
            if directions:
                dr, dc = directions.pop()
                rows, cols = zip(*region)
                if dr:
                    dy = -min(rows) if dr < 0 else height - 1 - max(rows)
                if dc:
                    dx = -min(cols) if dc < 0 else width - 1 - max(cols)
                moved = True
        for r, c in region:
            out[r + dy][c + dx] = color
    return out if moved else None


def _reflect(grid):
    """Launch diagonal rays from elbows. The middle of a bar reflects and recolors a ray."""
    height, width = len(grid), len(grid[0])
    rays = []
    horizontal, vertical = {}, {}
    for color, region in _regions(grid, 0):
        if len(region) == 1:
            horizontal[region[0]] = vertical[region[0]] = color
            continue
        if len(region) != 3:
            return None
        rows, cols = zip(*region)
        if len(set(rows)) == 1:
            horizontal[rows[0], min(cols) + 1] = color
        elif len(set(cols)) == 1:
            vertical[min(rows) + 1, cols[0]] = color
        else:
            # The elbow has a neighbor in its row and another in its column.
            y, x = (next(v for v in axis if axis.count(v) == 2) for axis in (rows, cols))
            rays.append((y, x, 3 * y - sum(rows), 3 * x - sum(cols), color))
    if not rays:
        return None
    out = [row[:] for row in grid]
    visited = set()
    for r, c, dr, dc, color in rays:
        while True:
            r += dr
            c += dc
            if not (0 <= r < height and 0 <= c < width) or grid[r][c] != 0:
                break
            state = (r, c, dr, dc, color)
            if state in visited:
                break
            visited.add(state)
            if (r + dr, c) in horizontal:
                color = horizontal[r + dr, c]
                dr = -dr
            elif (r, c + dc) in vertical:
                color = vertical[r, c + dc]
                dc = -dc
            out[r][c] = color
    return out


def _repeat_band(grid):
    """Keep the top two rows and reproduce the top pattern in magenta below them."""
    if len(grid) < 2 or len(grid[0]) < 2:
        return None
    background = grid[1][-1]
    if any(cell != background for cell in grid[1][1:]):
        return None
    return [grid[0][:], grid[1][:], [background if value == background else 6 for value in grid[0]]]


def _extend_ring(grid):
    """Continue each spoke by a half turn and gather the inward tips around the center."""
    height, width = len(grid), len(grid[0])
    background = grid[0][0]
    points = [(r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v != background]
    if not points:
        return None
    rows, cols = zip(*points)
    side = max(rows) - min(rows) + 1
    tile, remainder = divmod(side, 3)
    if remainder or tile < 3 or tile % 2 == 0 or side != max(cols) - min(cols) + 1:
        return None
    cy, cx = min(rows) + side // 2, min(cols) + side // 2
    half = tile // 2
    base = Counter(grid[r][c] for r, c in points).most_common(1)[0][0]
    out = [row[:] for row in grid]
    offsets = range(-half, half + 1)
    for i, j in product(offsets, repeat=2):
        if grid[cy + i][cx + j] != background:
            return None
        out[cy + i][cx + j] = base
    for dr, dc in product((-1, 0, 1), repeat=2):
        if not (dr or dc):
            continue
        sy, sx = cy + dr * tile, cx + dc * tile
        out[cy + dr * half][cx + dc * half] = grid[sy - dr * half][sx - dc * half]
        for i, j in product(offsets, repeat=2):
            y, x = sy + dr * tile - i, sx + dc * tile - j
            if 0 <= y < height and 0 <= x < width:
                out[y][x] = grid[sy + i][sx + j]
    return out


def _translate(grid):
    """Each point color encodes a signed displacement."""
    shifts = {7: (-2, 0), 2: (0, -2), 9: (2, 0), 1: (0, 1)}
    height, width = len(grid), len(grid[0])
    background = 8
    out = [[background] * width for _ in grid]
    for r, row in enumerate(grid):
        for c, color in enumerate(row):
            if color == background:
                continue
            if color not in shifts:
                return None
            dr, dc = shifts[color]
            if 0 <= r + dr < height and 0 <= c + dc < width:
                out[r + dr][c + dc] = color
    return out


def _transpose(grid):
    return [list(row) for row in zip(*grid)]


def _detour(grid):
    """Trace from the edge, leaving one empty cell per marker before and beyond each bar."""
    starts = [(r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v == 3]
    if len(starts) != 1:
        return None
    row, col = starts[0]
    across = col in (0, len(grid[0]) - 1)
    if across:
        grid = _transpose(grid)
        row, col = col, row
    if row not in (0, len(grid) - 1):
        return None
    if row:
        grid = grid[::-1]
    width = len(grid[0])
    out = [[2 if v == 1 else v for v in strip] for strip in grid]
    pos = 0
    for y, strip in enumerate(grid):
        bar = [x for x, v in enumerate(strip) if v in (1, 2)]
        if not bar or not bar[0] <= col <= bar[-1]:
            continue
        margin = 1 + strip.count(1)
        turn = y - margin
        if bar[0] == 0:
            dest = bar[-1] + margin
        elif bar[-1] == width - 1:
            dest = bar[0] - margin
        else:
            return None
        if turn < pos or not 0 <= dest < width:
            return None
        for r in range(pos, turn):
            out[r][col] = 3
        for c in range(min(col, dest), max(col, dest) + 1):
            out[turn][c] = 3
        pos, col = turn + 1, dest
    for r in range(pos, len(grid)):
        out[r][col] = 3
    if row:
        out.reverse()
    return _transpose(out) if across else out


RULES = {
    "01": _separate,
    "04": _reflect,
    "07": _repeat_band,
    "10": _extend_ring,
    "13": _translate,
    "16": _detour,
}
