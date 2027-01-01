"""Grid transformations inferred from the English descriptions in set B."""

from collections import Counter, defaultdict

_SIDES = ((-1, 0), (1, 0), (0, -1), (0, 1))
_AROUND = _SIDES + ((-1, -1), (-1, 1), (1, -1), (1, 1))


def _cells(grid):
    for r, row in enumerate(grid):
        for c, color in enumerate(row):
            yield r, c, color


def _frequencies(grid):
    return Counter(color for row in grid for color in row).most_common()


def _bounds(points):
    rows, columns = zip(*points)
    return min(rows), min(columns), max(rows), max(columns)


def _components(points, offsets=_SIDES):
    """Yield components ordered by their first cell in reading order."""
    unseen = set(points)
    for first in sorted(unseen):
        if first not in unseen:
            continue
        unseen.remove(first)
        component = [first]
        for r, c in component:
            for dr, dc in offsets:
                neighbor = r + dr, c + dc
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    component.append(neighbor)
        yield component


def straighten_path(grid):
    counts = _frequencies(grid)
    if len(counts) < 2 or counts[0][1] == counts[1][1]:
        return None
    background = counts[0][0]
    path = {(r, c) for r, c, color in _cells(grid) if color != background}
    if not 2 <= len(path) <= 30:
        return None

    neighbors = {}
    ends = []
    for r, c in path:
        adjacent = {(r + dr, c + dc) for dr, dc in _SIDES} & path
        if len(adjacent) == 1:
            ends.append((r, c))
        elif len(adjacent) != 2:
            return None
        neighbors[r, c] = adjacent
    if len(ends) != 2:
        return None

    current = min(ends)
    output = []
    while path:
        path.remove(current)
        r, c = current
        output.append([grid[r][c]])
        if path:
            onward = neighbors[current] & path
            if len(onward) != 1:
                return None
            current = next(iter(onward))
    return output


def preserve_two(grid):
    counts = _frequencies(grid)
    if len(counts) < 2 or (len(counts) > 2 and counts[1][1] == counts[2][1]):
        return None
    keep = {counts[0][0], counts[1][0]}
    return [[color if color in keep else 7 for color in row] for row in grid]


def move_arrow_contents(grid):
    height, width = len(grid), len(grid[0])
    by_color = defaultdict(list)
    for r, c, color in _cells(grid):
        if color:
            by_color[color].append((r, c))

    moves = []
    for color, points in by_color.items():
        for arrow in _components(points, _AROUND):
            top, left, bottom, right = _bounds(arrow)
            if bottom - top < 2 or right - left < 2:
                continue
            tips = []
            for dr, dc in _SIDES:
                if dr:
                    side = top if dr < 0 else bottom
                    cells = [(r, c) for r, c in arrow if r == side]
                    lo, hi = left, right
                else:
                    side = left if dc < 0 else right
                    cells = [(r, c) for r, c in arrow if c == side]
                    lo, hi = top, bottom
                if len(cells) == 1:
                    r, c = cells[0]
                    along = c if dr else r
                    distance = abs(2 * along - lo - hi) / (hi - lo)
                    tips.append((distance, r, c, dr, dc))
            if not tips:
                continue
            contents = [
                (r, c, grid[r][c])
                for r in range(top, bottom + 1)
                for c in range(left, right + 1)
                if grid[r][c] not in (0, color)
            ]
            if contents:
                moves.append((min(tips, key=lambda tip: tip[0]), contents))
    if not moves:
        return None
    output = [row[:] for row in grid]
    for _, contents in moves:
        for r, c, _ in contents:
            output[r][c] = 0
    for (_, r, c, dr, dc), contents in moves:
        for _, _, color in contents:
            r, c = r + dr, c + dc
            if not (0 <= r < height and 0 <= c < width):
                break
            output[r][c] = color
    return output


def repeat_bottom_strip(grid):
    counts = _frequencies(grid)
    if len(counts) < 2 or counts[0][1] == counts[1][1]:
        return None
    background = counts[0][0]
    start = next(r for r, row in enumerate(grid) if any(x != background for x in row))
    period = len(grid) - start
    return [grid[start + (r - start) % period][:] for r in range(len(grid))]


def roll_balls(grid):
    height, width = len(grid), len(grid[0])
    if min(height, width) < 3:
        return None
    balls = []
    pivots = []
    output = [row[:] for row in grid]
    for r, c, color in _cells(grid):
        if color == 3:
            balls.append((r, c))
            output[r][c] = 8
        elif color == 7 and output[r][c] == 7:
            if r in (0, height - 1) or grid[r][c : c + 3] != [7, 7, 7]:
                return None
            pivots.append((r, c + 1))
            output[r][c : c + 3] = [8, 8, 8]
        elif color not in (0, 6, 7, 8):
            return None
    if not balls or not pivots:
        return None
    for r, c in pivots:
        for dr in (-1, 0, 1):
            output[r + dr][c] = 6

    for r, c in reversed(balls):
        if output[r][c] != 8:
            return None
        direction = 1 if 2 * c < width - 1 else -1
        dropped = False
        # Each move advances across a lane or descends to a strictly lower lane.
        for _ in range(width * (1 + height // 2)):
            if r + 2 < height and output[r + 1][c] == output[r + 2][c] == 8:
                r += 2
                direction *= -1
                dropped = True
            elif 0 <= c + direction < width and output[r][c + direction] == 8:
                c += direction
            else:
                if not dropped:
                    while 0 <= c - direction < width and output[r][c - direction] == 8:
                        c -= direction
                output[r][c] = 3
                break
        else:
            return None
    return output


def diamond_rings(grid):
    centers = [(r, c, color) for r, c, color in _cells(grid) if color != 7]
    if len(centers) != 1:
        return None
    r0, c0, color = centers[0]
    cycle = (3, 4, 0, 5, 2, 8, 9, 6, 1)
    start = cycle.index(color)
    return [
        [cycle[(start + abs(r - r0) + abs(c - c0)) % len(cycle)] for c in range(len(row))]
        for r, row in enumerate(grid)
    ]


def tile_board(grid):
    counts = _frequencies(grid)
    if len(counts) < 3 or counts[0][1] == counts[1][1] or counts[1][1] == counts[2][1]:
        return None
    background, solid = counts[0][0], counts[1][0]
    top, left, bottom, right = _bounds([(r, c) for r, c, x in _cells(grid) if x == solid])
    height, width = bottom - top + 1, right - left + 1
    if not (
        (height == len(grid) and (left == 0 or right == len(grid[0]) - 1))
        or (width == len(grid[0]) and (top == 0 or bottom == len(grid) - 1))
    ):
        return None
    board = [row[left : right + 1] for row in grid[top : bottom + 1]]
    outside = {
        (r, c)
        for r, c, color in _cells(grid)
        if color != background and not (top <= r <= bottom and left <= c <= right)
    }
    # Bit i corresponds to cell i in reading order on the cropped board.
    holes = sum(1 << (r * width + c) for r, c, color in _cells(board) if color == background)
    if not outside or len(outside) != holes.bit_count():
        return None
    tiles = []
    for piece in _components(outside):
        y, x, last_y, last_x = _bounds(piece)
        h, w = last_y - y + 1, last_x - x + 1
        if h * w != len(piece) or h > height or w > width:
            return None
        mask = sum(((1 << w) - 1) << (i * width) for i in range(h))
        colors = [row[x : last_x + 1] for row in grid[y : last_y + 1]]
        tiles.append((h, w, mask, colors))

    seen = set()
    placements = []

    def fill(empty, available):
        # Each level consumes one tile and at least one hole. The two sets
        # occupy disjoint input cells, so depth is at most half the grid area.
        if not empty:
            return not available
        state = empty, available
        if state in seen or len(seen) >= 25_000:
            return False
        seen.add(state)
        offset = (empty & -empty).bit_length() - 1
        r, c = divmod(offset, width)
        tried = set()
        choices = available
        while choices:
            bit = choices & -choices
            choices ^= bit
            i = bit.bit_length() - 1
            h, w, mask, _ = tiles[i]
            # Color has no bearing on where a rectangle fits.
            if (h, w) in tried or c + w > width or r + h > height:
                continue
            tried.add((h, w))
            here = mask << offset
            if empty & here != here:
                continue
            placements.append((r, c, i))
            if fill(empty ^ here, available ^ bit):
                return True
            placements.pop()
        return False

    if not fill(holes, (1 << len(tiles)) - 1):
        return None
    for r, c, i in placements:
        _, w, _, colors = tiles[i]
        for dr, row in enumerate(colors):
            board[r + dr][c : c + w] = row
    return board


def rotate_rings(grid):
    output = [row[:] for row in grid]
    found = False
    for r in range(1, len(grid) - 1):
        for c in range(1, len(grid[0]) - 1):
            if grid[r][c] != 7 or any(grid[r + dr][c + dc] == 7 for dr, dc in _AROUND):
                continue
            found = True
            for dr, dc in _AROUND:
                dy, dx = (-dc, dr) if dr and dc else (dc, -dr)
                output[r + dy][c + dx] = grid[r + dr][c + dc]
    return output if found else None


def place_stencils(grid):
    width = len(grid[0])
    candidates = []
    for divider in range(1, width - 3):
        stripe = grid[0][divider]
        if not stripe or any(row[divider] != stripe for row in grid):
            continue
        frame = [(r, c) for r, c, color in _cells(grid) if c > divider and color]
        if not frame:
            continue
        top, left, bottom, right = _bounds(frame)
        if bottom - top < 2 or right - left < 2:
            continue
        if any(not grid[r][c] for r in (top, bottom) for c in range(left, right + 1)):
            continue
        if any(not grid[r][c] for c in (left, right) for r in range(top, bottom + 1)):
            continue

        stencils = defaultdict(list)
        for r, c, color in _cells(grid):
            if c < divider and color:
                stencils[color].append((r, c))
        copies = []
        for color, shape in stencils.items():
            rows = [r for r in range(top + 1, bottom) if grid[r][left] == grid[r][right] == color]
            cols = [c for c in range(left + 1, right) if grid[top][c] == grid[bottom][c] == color]
            if rows and cols:
                copies.append((color, shape, rows, cols))
        if copies:
            candidates.append(
                (len(copies), (bottom - top) * (right - left), top, left, bottom, right, copies)
            )

    if not candidates:
        return None
    _, _, top, left, bottom, right, copies = max(candidates, key=lambda entry: entry[:2])
    output = [row[:] for row in grid]
    # First occurrence order is top to bottom. Draw higher shapes last.
    for color, shape, rows, cols in reversed(copies):
        y, x, last_y, last_x = _bounds(shape)
        cy, cx = (y + last_y) // 2, (x + last_x) // 2
        for r, c in shape:
            output[r][c] = 0
            for target_y in rows:
                for target_x in cols:
                    dy, dx = target_y + r - cy, target_x + c - cx
                    if top < dy < bottom and left < dx < right:
                        output[dy][dx] = color
    return output


def recolor_shapes(grid):
    if any(color not in (6, 7) for _, _, color in _cells(grid)):
        return None
    points = {(r, c) for r, c, color in _cells(grid) if color == 6}
    if not points:
        return None
    output = [row[:] for row in grid]
    for shape in _components(points):
        top, left, bottom, right = _bounds(shape)
        h, w = bottom - top + 1, right - left + 1
        size = len(shape)
        if size == 2:
            color = 9
        elif size == 3:
            color = 2 if min(h, w) == 1 else 4
        elif size == 4 and {h, w} == {2, 3}:
            pairs = Counter(r if h == 2 else c for r, c in shape)
            if set(pairs.values()) != {2}:
                return None
            color = 8
        elif size == 5 and h == w == 3 and all(r == top + 1 or c == left + 1 for r, c in shape):
            color = 3
        elif size == 6 and {h, w} == {2, 3}:
            color = 5
        else:
            return None
        for r, c in shape:
            output[r][c] = color
    return output


RULES = {
    "02": straighten_path,
    "05": preserve_two,
    "08": move_arrow_contents,
    "11": repeat_bottom_strip,
    "14": roll_balls,
    "17": diamond_rings,
    "20": tile_board,
    "23": rotate_rings,
    "26": place_stencils,
    "29": recolor_shapes,
}
