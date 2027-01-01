"""Interpret two kinds of pictorial legends."""

from collections import Counter, defaultdict


def _stamps(grid):
    """Read each two-color handle and stamp its cyan brush at matching dots."""
    height, width = len(grid), len(grid[0])
    brush = {(r, c) for r, row in enumerate(grid) for c, color in enumerate(row) if color == 8}
    legend = brush.copy()
    rules = {}
    while brush:
        cells = {brush.pop()}
        todo = list(cells)
        while todo:
            y, x = todo.pop()
            for r in range(y - 1, y + 2):
                for c in range(x - 1, x + 2):
                    if (r, c) in brush:
                        brush.remove((r, c))
                        cells.add((r, c))
                        todo.append((r, c))

        rows, cols = zip(*cells)
        top, bottom = min(rows), max(rows)
        left, right = min(cols), max(cols)
        mid_r, mid_c = (top + bottom) // 2, (left + right) // 2
        handles = []
        # The contact point can be a gap in a hollow or forked brush.
        for y, x, dy, dx in (
            (top, mid_c, -1, 0),
            (bottom, mid_c, 1, 0),
            (mid_r, left, 0, -1),
            (mid_r, right, 0, 1),
        ):
            if (dy and (right - left) % 2) or (dx and (bottom - top) % 2):
                continue
            a, b = y + dy, x + dx
            u, v = a + dy, b + dx
            if 0 <= u < height and 0 <= v < width:
                ink, source = grid[a][b], grid[u][v]
                if ink not in (0, 8) and source not in (0, 8):
                    handles.append((source, ink, (u, v), (a, b), y, x))
        if len(handles) != 1:
            return None
        source, ink, start, end, y, x = handles[0]
        if source in rules or start in legend or end in legend:
            return None
        legend.update((start, end))
        rules[source] = ink, [(r - y, c - x) for r, c in cells]

    if not rules:
        return None
    result = [[0] * width for _ in grid]
    targets = []
    for r, row in enumerate(grid):
        for c, color in enumerate(row):
            if (r, c) in legend:
                continue
            if color in rules:
                targets.append((r, c, color))
            else:
                result[r][c] = color
    for r, c, color in targets:
        ink, offsets = rules[color]
        for dr, dc in offsets:
            if 0 <= r + dr < height and 0 <= c + dc < width:
                result[r + dr][c + dc] = ink
    return result


def _tiles(grid):
    """Cut out the gray frame and replace its solid tiles with recolored motifs."""
    height, width = len(grid), len(grid[0])
    background = Counter(color for row in grid for color in row).most_common(1)[0][0]
    border = [(r, c) for r, row in enumerate(grid) for c, color in enumerate(row) if color == 5]
    if not border or background == 5:
        return None
    rows, cols = zip(*border)
    top, bottom = min(rows), max(rows)
    left, right = min(cols), max(cols)
    if (
        bottom - top < 2
        or right - left < 2
        or len(border) != 2 * (bottom - top + right - left)
        or any(r not in (top, bottom) and c not in (left, right) for r, c in border)
    ):
        return None

    outside = {
        (r, c)
        for r, row in enumerate(grid)
        for c, color in enumerate(row)
        if color != background and not (top <= r <= bottom and left <= c <= right)
    }
    mapping = {}
    for r in range(height - 2):
        for c in range(width - 3):
            if (r, c) not in outside:
                continue
            source, ink = grid[r][c], grid[r][c + 3]
            if source == ink or source == background or ink == background:
                continue
            arrow = [
                [source, source, ink, ink],
                [source, source, source, ink],
                [source, source, ink, ink],
            ]
            if all(grid[r + d][c : c + 4] == line for d, line in enumerate(arrow)):
                if source in mapping:
                    return None
                mapping[source] = ink
                outside.difference_update((r + y, c + x) for y in range(3) for x in range(4))

    if not mapping:
        return None
    pixels = defaultdict(list)
    for r, c in outside:
        pixels[grid[r][c]].append((r, c))
    if pixels.keys() != mapping.keys():
        return None
    motifs = {}
    for color, points in pixels.items():
        # Disconnected parts of the same color belong to the same motif.
        rows, cols = zip(*points)
        y, x = min(rows), min(cols)
        motifs[color] = {(r - y, c - x) for r, c in points}

    result = [row[left : right + 1] for row in grid[top : bottom + 1]]
    for r in range(top + 1, bottom):
        for c in range(left + 1, right):
            color = grid[r][c]
            if color == background:
                continue
            if color not in mapping:
                return None
            if grid[r - 1][c] == color or grid[r][c - 1] == color:
                continue
            w = h = 1
            while c + w < right and grid[r][c + w] == color:
                w += 1
            while r + h < bottom and grid[r + h][c] == color:
                h += 1
            motif = motifs[color]
            if any(y >= h or x >= w for y, x in motif):
                return None
            for y in range(h):
                for x in range(w):
                    if grid[r + y][c + x] != color:
                        return None
                    result[r - top + y][c - left + x] = mapping[color] if (y, x) in motif else background
    return result


RULES = {"37": _stamps, "52": _tiles}
