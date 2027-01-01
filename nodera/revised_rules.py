"""Transformations inferred from the geometry of the input alone."""

from collections import Counter


def _components(points):
    remaining = set(points)
    while remaining:
        region = [remaining.pop()]
        for r, c in region:
            for p in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if p in remaining:
                    remaining.remove(p)
                    region.append(p)
        yield region


def _strips(region, transpose):
    """Join identical spans on successive scan lines into rectangular pieces."""
    lines = {}
    for r, c in region:
        if transpose:
            r, c = c, r
        lines.setdefault(r, []).append(c)
    strips = {}
    for r, columns in sorted(lines.items()):
        columns.sort()
        start = end = columns[0]
        for c in columns[1:] + [None]:
            if c != end + 1:
                first = strips.pop((r - 1, start, end), r)
                strips[r, start, end] = first
                start = c
            end = c
    boxes = []
    for (last, left, right), first in strips.items():
        box = (first, left, last - first + 1, right - left + 1)
        if transpose:
            box = (box[1], box[0], box[3], box[2])
        boxes.append(box)
    return boxes


def _pieces(grid, background, marker):
    points = (
        (r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v not in (background, marker)
    )
    boxes = []
    for region in _components(points):
        # Touching tiles sometimes form a stepped boundary. Prefer a cut
        # into a few substantial rectangles to one that shaves off a sliver.
        choices = [_strips(region, transpose) for transpose in (False, True)]
        boxes.extend(
            min(
                choices,
                key=lambda parts: (
                    len(parts),
                    -min(min(h, w) for _, _, h, w in parts),
                    sum(h + w for _, _, h, w in parts),
                ),
            )
        )
    return sorted(boxes)


def _assemble(tiles, max_height, max_width):
    """Search for a framed tiling with minimal disagreement along its seams."""
    area = sum(len(tile) * len(tile[0]) for tile in tiles)
    frame = tiles[0][0][0]
    budget = 45000
    best_cost = 1
    best = None

    def pack(height, width):
        board = [[None] * width for _ in range(height)]

        def place(index, remaining, cost):
            nonlocal budget, best_cost, best
            if budget <= 0 or cost >= best_cost:
                return
            if not remaining:
                best = [row[:] for row in board]
                best_cost = cost
                return
            while board[index // width][index % width] is not None:
                index += 1
            r, c = divmod(index, width)
            options = []
            seen = set()
            for tile_id in remaining:
                if index == 0 and tile_id != 0:
                    continue
                tile = tiles[tile_id]
                if tile in seen:
                    continue
                seen.add(tile)
                budget -= 1
                h, w = len(tile), len(tile[0])
                if (
                    r + h > height
                    or c + w > width
                    or (r == 0 and any(x != frame for x in tile[0]))
                    or (r + h == height and any(x != frame for x in tile[-1]))
                    or (c == 0 and any(row[0] != frame for row in tile))
                    or (c + w == width and any(row[-1] != frame for row in tile))
                    or any(board[y][x] is not None for y in range(r, r + h) for x in range(c, c + w))
                ):
                    continue
                penalty = 0
                if r:
                    penalty += sum(board[r - 1][c + x] != v for x, v in enumerate(tile[0]))
                if c:
                    penalty += sum(
                        board[r + y][c - 1] != row[0]
                        for y, row in enumerate(tile)
                        if board[r + y][c - 1] is not None
                    )
                if c + w < width:
                    penalty += sum(
                        board[r + y][c + w] != row[-1]
                        for y, row in enumerate(tile)
                        if board[r + y][c + w] is not None
                    )
                options.append((penalty, tile_id))
            for penalty, tile_id in sorted(options):
                if budget <= 0 or cost + penalty >= best_cost:
                    break
                tile = tiles[tile_id]
                w = len(tile[0])
                for y, row in enumerate(tile, r):
                    board[y][c : c + w] = row
                place(index + w, [i for i in remaining if i != tile_id], cost + penalty)
                for y in range(r, r + len(tile)):
                    board[y][c : c + w] = [None] * w

        place(0, list(range(len(tiles))), 0)

    # Try seamless assemblies first. Interior shapes may also end right
    # at a cut, in which case a second pass allows mismatches.
    for limit in (1, area * 2 + 1):
        best_cost = limit
        for height in range(max(map(len, tiles)), max_height + 1):
            width, extra = divmod(area, height)
            if not extra and max(len(tile[0]) for tile in tiles) <= width <= max_width:
                pack(height, width)
        if best is not None or budget <= 0:
            break
    return best


def assemble_frame(grid):
    counts = Counter(x for row in grid for x in row)
    background = counts.most_common(1)[0][0]
    h, w = len(grid), len(grid[0])
    for marker, count in counts.items():
        if count != 3 or marker == background:
            continue
        marks = {(r, c) for r, row in enumerate(grid) for c, x in enumerate(row) if x == marker}
        top = min(r for r, c in marks)
        left = min(c for r, c in marks)
        missing = {(r, c) for r in (top, top + 1) for c in (left, left + 1)} - marks
        if len(missing) != 1:
            continue
        ((corner_r, corner_c),) = missing
        if grid[corner_r][corner_c] == background:
            continue
        # Work from the marked corner outwards, reflecting the entire scene
        # together, so the pieces keep their original orientation.
        dr = 1 if corner_r > top else -1
        dc = 1 if corner_c > left else -1
        aligned = [row[::dc] for row in grid[::dr]]
        r0 = corner_r if dr == 1 else h - 1 - corner_r
        c0 = corner_c if dc == 1 else w - 1 - corner_c
        boxes = _pieces(aligned, background, marker)
        if not 2 <= len(boxes) <= 24:
            continue
        boxes.sort(key=lambda box: box[:2] != (r0, c0))
        if boxes[0][:2] != (r0, c0):
            continue
        tiles = [
            tuple(tuple(row[c : c + width]) for row in aligned[r : r + height])
            for r, c, height, width in boxes
        ]
        picture = _assemble(tiles, h - r0, w - c0)
        if picture is not None:
            output = [[background] * w for _ in range(h)]
            for r, row in enumerate(picture, r0):
                output[r][c0 : c0 + len(row)] = row
            return [row[::dc] for row in output[::dr]]
    return None


def topple_dominoes(grid):
    height, width = len(grid), len(grid[0])
    if height < 2 or width < 2:
        return None
    dominoes = []
    for c, column in enumerate(zip(*grid)):
        color = column[-1]
        length = sum(x != 0 for x in column)
        if not length:
            continue
        if color not in (1, 2) or length < 2 or any(x != color for x in column[-length:]):
            return None
        if dominoes and c - dominoes[-1][0] < 2:
            return None
        dominoes.append((c, color, length))
    if not any(color == 1 for _, color, _ in dominoes):
        return None
    result = [row[:] for row in grid]
    reach = -1
    for c, color, length in dominoes:
        if color == 1 or c <= reach:
            for row in result[height - length : -1]:
                row[c] = 0
            reach = c + length
            for x in range(c, min(reach, width)):
                result[-1][x] = color
    return result


def sort_bars(grid):
    height, width = len(grid), len(grid[0])
    axis = height // 2
    if height < 3 or height % 2 == 0 or 6 not in grid[axis]:
        return None
    bars = []
    profiles = []
    for c, column in enumerate(zip(*grid)):
        color = column[axis]
        if color == 6:
            if any(x != 8 for r, x in enumerate(column) if r != axis):
                return None
            continue
        if color == 8:
            return None
        indices = [r for r, x in enumerate(column) if x != 8]
        top, bottom = indices[0], indices[-1]
        if any(x != color for x in column[top : bottom + 1]):
            return None
        if abs((axis - top) - (bottom - axis)) > 1:
            return None
        bars.append((c, color))
        # A single axis cell is a bar too. Keeping both offsets preserves
        # the original alignment even for bars of even height.
        profiles.append((axis - top, bottom - axis))
    if len(bars) < 2:
        return None
    result = [[8] * width for _ in range(height)]
    result[axis] = grid[axis][:]
    for (c, color), (above, below) in zip(bars, sorted(profiles, key=sum)):
        for r in range(axis - above, axis + below + 1):
            result[r][c] = color
    return result


def trace_path(grid):
    n = len(grid)
    if n < 3 or n != len(grid[0]):
        return None
    counts = Counter(x for row in grid for x in row)
    if len(counts) != 2 or counts.most_common(1)[0][1] != n * n - 1 or 1 in counts:
        return None
    r, c = next((r, c) for r, row in enumerate(grid) for c, x in enumerate(row) if counts[x] == 1)
    # Markers on the main diagonal connect the opposite pair of corners.
    top, bottom = (n - 1, 0) if r == c else (0, n - 1)
    result = [row[:] for row in grid]
    for row in result:
        row[c] = 1
    for row, end in ((result[0], top), (result[-1], bottom)):
        for x in range(min(c, end), max(c, end) + 1):
            row[x] = 1
    result[r][c] = grid[r][c]
    return result


def _turn_indicator(grid):
    """Find a separate right-angle mark without mistaking a large region for it."""
    maroon = ((r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v == 9)
    for region in _components(maroon):
        if len(region) != 5:
            continue
        r = min(y for y, x in region)
        for dc in (1, -1):
            c = min(x for y, x in region) if dc == 1 else max(x for y, x in region)
            angle = {(r + step, c) for step in range(3)} | {(r, c + step * dc) for step in range(3)}
            if set(region) == angle:
                return region, grid[r + 1][c + dc], dc
    return (), None, 0


def transfer_colors(grid):
    height, width = len(grid), len(grid[0])
    if min(height, width) < 3:
        return None

    def pixel(r, c):
        return grid[r][c] if 0 <= r < height and 0 <= c < width else None

    restored = [row[:] for row in grid]
    covered = set()
    transfers = {}
    for r in range(height):
        for c in range(width):
            for dr, dc in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                # The center can lie on the grid edge and may hold the paint
                # color. Only the two wings and tip must be blue.
                tip = r + dr, c + dc
                if pixel(*tip) != 1 or pixel(r - dr, c - dc) == 1:
                    continue
                wing_a = r + dc, c - dr
                wing_b = r - dc, c + dr
                if pixel(*wing_a) != 1 or pixel(*wing_b) != 1:
                    continue
                host = pixel(r + dr + dc, c + dc - dr)
                if host in (None, 1) or host != pixel(r + dr - dc, c + dc + dr):
                    continue
                target = r + 2 * dr, c + 2 * dc
                if pixel(*target) is None:
                    continue
                paint = host if grid[r][c] == 1 else grid[r][c]
                cells = {(r, c), tip, wing_a, wing_b}
                if covered & cells or transfers.get(target, paint) != paint:
                    return None
                covered.update(cells)
                transfers[target] = paint
                for y, x in cells:
                    restored[y][x] = host
    if not transfers or any(1 in row for row in restored):
        return None

    angle, filler, turn = _turn_indicator(grid)
    for y, x in angle:
        restored[y][x] = filler

    # Reconstruct every region before painting, so a transfer cannot leak
    # through a region whose new color matches a neighboring original one.
    colors = {}
    for r, row in enumerate(restored):
        for c, value in enumerate(row):
            colors.setdefault(value, []).append((r, c))
    result = [row[:] for row in restored]
    for points in colors.values():
        for region in _components(points):
            paints = {transfers[p] for p in region if p in transfers}
            if len(paints) > 1:
                return None
            if paints:
                paint = paints.pop()
                for r, c in region:
                    result[r][c] = paint
    if turn > 0:
        return [list(col) for col in zip(*result[::-1])]
    if turn < 0:
        return [list(col) for col in zip(*result)][::-1]
    return result


RULES = {
    "06": assemble_frame,
    "07": topple_dominoes,
    "18": sort_bars,
    "21": trace_path,
    "30": transfer_colors,
}
