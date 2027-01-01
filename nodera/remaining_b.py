"""Geometric grid transformations inferred from paired examples."""

from collections import Counter, deque


def _points(grid):
    for r, row in enumerate(grid):
        for c, v in enumerate(row):
            yield r, c, v


def _bg(grid):
    return Counter(v for _, _, v in _points(grid)).most_common(1)[0][0]


def _bounds(cells):
    rows, cols = zip(*cells)
    return min(rows), min(cols), max(rows), max(cols)


def _components(points, diagonal=False):
    pool = set(points)
    groups = []
    for start in sorted(pool):
        if start not in pool:
            continue
        todo = [start]
        pool.remove(start)
        for r, c in todo:
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    p = (r + dr, c + dc)
                    if (diagonal or not dr * dc) and p in pool:
                        todo.append(p)
                        pool.remove(p)
        groups.append(todo)
    return groups


def _copy(grid):
    return [row[:] for row in grid]


def _pulse(grid):
    out = _copy(grid)
    wall = max(range(len(grid[0])), key=lambda j: sum(row[j] != 0 for row in grid))
    for r, row in enumerate(grid):
        direction = 1 if any(row[:wall]) else -1
        colors = Counter(v for i, v in enumerate(row) if v and (i - wall) * direction < 0)
        for v, n in colors.items():
            for c in range(wall + direction, len(row) if direction > 0 else -1, n * direction):
                out[r][c] = v
    return out


def _flow(grid):
    out = _copy(grid)
    streams = {c for c, v in enumerate(grid[0]) if v == 6}
    w = len(grid[0])
    for r in range(len(grid)):
        following = set()
        for c in streams:
            out[r][c] = 6
            if r + 1 == len(grid):
                continue
            if grid[r + 1][c] != 2:
                following.add(c)
                continue
            for direction in (-1, 1):
                x = c
                while 0 <= x < w and grid[r][x] != 2:
                    out[r][x] = 6
                    if grid[r + 1][x] != 2:
                        following.add(x)
                        break
                    x += direction
        streams = following
    return out


def _launch(grid):
    out = _copy(grid)
    bg = _bg(grid)
    points = {(r, c) for r, c, v in _points(grid) if v != bg}
    arrows = _components(points, True)
    # The tip is the cell closest to the centroid. Coincident hits change color.
    destinations = Counter()
    for arrow in arrows:
        if len(arrow) != 3:
            continue
        a, b = min(arrow, key=lambda p: sum((p[0] - r) ** 2 + (p[1] - c) ** 2 for r, c in arrow))
        dr = sum(a - r for r, c in arrow)
        dc = sum(b - c for r, c in arrow)
        step = max(abs(dr), abs(dc))
        if step:
            destinations[a + 5 * dr // step, b + 5 * dc // step] += 1
    for (r, c), n in destinations.items():
        if 0 <= r < len(grid) and 0 <= c < len(grid[0]):
            cells = next((g for g in arrows if (r, c) in g), [(r, c)])
            for y, x in cells:
                out[y][x] = 9 if n == 1 else 1
    return out


def _tally(grid):
    top, left, bottom, right = _bounds((r, c) for r, c, v in _points(grid) if v == 0)
    out = [row[left : right + 1] for row in grid[top : bottom + 1]]
    for row in out:
        if not row[1]:
            continue
        groups = _components(
            (
                (r, c)
                for r, c, v in _points(grid)
                if v == row[1] and not (top <= r <= bottom and left <= c <= right)
            ),
            True,
        )
        for j in range(len(groups)):
            if 2 * j + 1 < len(row):
                row[2 * j + 1] = row[1]
    return out


def _mirror(grid):
    out = _copy(grid)
    bg = _bg(grid)
    for obj in _components(((r, c) for r, c, v in _points(grid) if v != bg), True):
        axis = [(r, c) for r, c in obj if grid[r][c] == 2]
        if not axis:
            continue
        t, left, b, h = _bounds(axis)
        for r, c in obj:
            y = 2 * t - r if t == b else r
            x = 2 * left - c if left == h else c
            if 0 <= y < len(grid) and 0 <= x < len(grid[0]):
                out[y][x] = grid[r][c]
    return out


def _slide(grid):
    out = _copy(grid)
    h, w = len(grid), len(grid[0])
    directions = {}

    def sign(a):
        return (a > 0) - (a < 0)

    # Infer each enclosure’s direction from the tip and tail centroids.
    for block in _components((r, c) for r, c, v in _points(grid) if v):
        tips = [(r, c) for r, c in block if grid[r][c] == 2]
        if not tips:
            continue
        t, left, b, x = _bounds(block)
        wall = grid[t][left]
        tail = [(r, c) for r, c in block if grid[r][c] not in (2, wall)]
        directions[wall] = tuple(
            sign(sum(p[i] for p in tips) * len(tail) - sum(p[i] for p in tail) * len(tips)) for i in (0, 1)
        )
    for r, c, v in _points(grid):
        if v != 4:
            continue
        left = next((u for u in reversed(grid[r][:c]) if u not in (0, 4)), None)
        if left not in directions:
            continue
        dr, dc = directions[left]
        if not (dr or dc):
            continue
        out[r][c] = 0
        while 0 <= r + dr < h and 0 <= c + dc < w and grid[r + dr][c + dc] == 0:
            r += dr
            c += dc
        out[r][c] = 4
    return out


def _quadrants(grid):
    out = _copy(grid)
    mid = len(grid) // 2
    template = [(r, c, v) for r, row in enumerate(grid[:mid]) for c, v in enumerate(row[:mid]) if v != 4]
    top, source_left, bottom, _ = _bounds((r, c) for r, c, v in template if v == 2)
    size = bottom - top + 1
    for block in _components((r, c) for r, c, v in _points(grid) if v == 2):
        t, left, b, x = _bounds(block)
        if (t, left) == (top, source_left):
            continue
        n = b - t + 1
        for r, c, v in template:
            for i in range((r - top) * n // size, (r - top + 1) * n // size):
                for j in range((c - source_left) * n // size, (c - source_left + 1) * n // size):
                    y = b - i if t > mid else t + i
                    z = x - j if left > mid else left + j
                    if 0 <= y < len(grid) and 0 <= z < len(grid[0]):
                        out[y][z] = v
    return out


def _tiles(grid):
    out = _copy(grid)
    tiles = {
        (r // 4, c // 4): tuple(tuple(row[c : c + 3]) for row in grid[r : r + 3])
        for r in range(1, len(grid), 4)
        for c in range(1, len(grid[0]), 4)
    }
    normal, rare = (v for v, _ in Counter(tiles.values()).most_common(2))
    ink = next(iter(set(sum(rare, ())) - set(sum(normal, ()))))
    mask = {(r, c) for r, c, v in _points(rare) if v == ink}
    seeds = {p for p, tile in tiles.items() if tile == rare}
    options = [{(r + i, c + j) for i, j in mask} for r, c in tiles]
    completed = next(cells for cells in options if seeds <= cells <= tiles.keys())
    for r, c in completed:
        for i, j, v in _points(rare):
            out[4 * r + 1 + i][4 * c + 1 + j] = v
    return out


def _bingo(grid):
    out = _copy(grid)

    def block(r, c):
        return tuple(tuple(row[c + 1 : c + 4]) for row in grid[r + 1 : r + 4])

    choices = {block(0, c) for c in range(1, len(grid[0]) - 4, 5)}
    marked = set()
    for i, r in enumerate(range(7, len(grid) - 6, 5)):
        for j, c in enumerate(range(1, len(grid[0]) - 4, 5)):
            if block(r, c) not in choices:
                continue
            marked.add((i, j))
            for y in range(r, r + 5):
                for x in range(c, c + 5):
                    if grid[y][x] == 8:
                        out[y][x] = 3
    won = any(max(Counter(k).values(), default=0) == 4 for k in zip(*marked)) or any(
        all((i, j) in marked for i, j in zip(range(4), cols)) for cols in (range(4), range(3, -1, -1))
    )
    for r, row in enumerate(out):
        if r >= len(grid) - 2 or (r < 5 and won):
            out[r] = [v if v != 8 else (3 if won else 2) for v in row]
    return out


def _stamps(grid):
    h, w = len(grid), len(grid[0])
    out = [[0] * w for _ in grid]

    def pigment(v, y, x):
        edge_y = y in (0, 3)
        edge_x = x in (0, 3)
        if v == 2 and (edge_y or edge_x):
            return 4
        if v == 3 and edge_y != edge_x:
            return 1
        if v == 5 and y // 2 == x // 2:
            return 6
        if v == 8 and edge_y == edge_x:
            return 7
        return 0

    for r, c, v in _points(grid):
        if v not in (2, 3, 5, 8):
            continue
        if (
            r >= 4
            and c >= 4
            and all(
                not (ink := pigment(v, y, x)) or grid[r - 4 + y][c - 4 + x] == ink
                for y in range(4)
                for x in range(4)
            )
        ):
            continue
        for y in range(min(4, h - r)):
            for x in range(min(4, w - c)):
                out[r + y][c + x] = pigment(v, y, x)
    return out


def _lengths(grid):
    bg = _bg(grid)
    out = [[bg] * len(row) for row in grid]
    lines = _components(((r, c) for r, c, v in _points(grid) if v != bg), True)
    line = next((obj for obj in lines if len(obj) > 1), None)
    if line is None:
        return None
    dr, dc = (line[1][0] - line[0][0], line[1][1] - line[0][1])
    lines.sort(key=lambda obj: dr * obj[0][1] - dc * obj[0][0])
    height = len(lines[len(lines) // 2])
    if len({dr * obj[0][0] + dc * obj[0][1] for obj in lines}) > 1:
        dr, dc = -dr, -dc
    for obj in lines:
        y, x = min(obj, key=lambda p: dr * p[0] + dc * p[1])
        for i in range(height):
            if 0 <= y + i * dr < len(grid) and 0 <= x + i * dc < len(grid[0]):
                out[y + i * dr][x + i * dc] = grid[y][x]
    return out


def _nesting(grid):
    bg = _bg(grid)
    objects = _components((r, c) for r, c, v in _points(grid) if v != bg)
    if not objects or len(objects) > 30:
        return None
    first_r, first_c = objects[0][0]
    ink = grid[first_r][first_c]
    boxes = list(map(_bounds, objects))
    inside = [
        {j for j, (u, a, v, z) in enumerate(boxes) if t < u and left < a and b > v and h > z}
        for t, left, b, h in boxes
    ]

    # Each box side is a variable. Nesting and clear gaps impose two-cell
    # minimum separations. Aligned leaves share a coordinate.
    def dimension(axis):
        edges = []
        for i, box in enumerate(boxes):
            edges.append((2 * i, 2 * i + 1, 0))
            for j, other in enumerate(boxes):
                if j in inside[i]:
                    edges.extend([(2 * i, 2 * j, 2), (2 * j + 1, 2 * i + 1, 2)])
                elif box[axis + 2] < other[axis]:
                    edges.append((2 * i + 1, 2 * j, 2))
                elif not inside[i] and not inside[j] and box[axis] <= other[axis + 2]:
                    edges.append((2 * i, 2 * j, 0))
        dist = [0] * (2 * len(boxes))
        for _ in dist:
            changed = False
            for start, end, cost in edges:
                if dist[end] < dist[start] + cost:
                    dist[end] = dist[start] + cost
                    changed = True
            if not changed:
                break
        return dist

    ys, xs = dimension(0), dimension(1)

    def margin(coords):
        return int(any(not sub and coords[2 * i] == max(coords) for i, sub in enumerate(inside)))

    width, height = max(xs) + 1 + margin(xs), max(ys) + 1 + margin(ys)
    if max(width, height) > 30:
        return None
    out = [[bg] * width for _ in range(height)]
    for i in range(0, len(ys), 2):
        for r in range(ys[i], ys[i + 1] + 1):
            for c in range(xs[i], xs[i + 1] + 1):
                if r in ys[i : i + 2] or c in xs[i : i + 2]:
                    out[r][c] = ink
    return out


def _ornaments(grid):
    out = _copy(grid)
    bg = _bg(grid)
    groups = _components(((r, c) for r, c, v in _points(grid) if v not in (bg, 0)), True)
    motif = max(groups, key=len)

    def pixel(r, c):
        if 0 <= r < len(grid) and 0 <= c < len(grid[0]):
            return grid[r][c]
        return bg

    def orientations():
        for r, c, v in _points(grid):
            for dr in (-1, 1):
                for dc in (-1, 1):
                    if all(pixel(r + dr * i, c) == pixel(r, c + dc * i) == 0 for i in (2, 3)):
                        yield r, c, dr, dc

    r, c, dr, dc = max(
        orientations(), key=lambda a: sum(abs(y - a[0]) + abs(x - a[1]) <= 2 for y, x in motif)
    )
    shape = [((y - r) * dr, (x - c) * dc) for y, x in motif]
    depth = max(y for y, x in shape if y == x)
    for r, c, dr, dc in orientations():
        if pixel(r, c) != 0 or pixel(r + dr, c) != 0 or pixel(r, c + dc) != 0:
            continue
        color = pixel(r + depth * dr, c + depth * dc)
        if color in (bg, 0):
            continue
        for i, j in shape:
            y, x = r + i * dr, c + j * dc
            if 0 <= y < len(grid) and 0 <= x < len(grid[0]):
                out[y][x] = color
    return out


def _beams(grid):
    out = _copy(grid)
    h, w = len(grid), len(grid[0])
    bg = _bg(grid)
    parts = _components((r, c) for r, c, v in _points(grid) if v != bg)
    bars = []
    for obj in parts:
        if len(obj) <= 1:
            continue
        t, left, b, x = _bounds(obj)
        lanes = [[(r, c) for c in range(left, x + 1)] for r in range(t, b + 1)]
        if b - t > x - left:
            lanes = list(zip(*lanes))

        def key(a):
            return tuple(tuple(grid[i][j] for i, j in lane) for lane in a)

        # Index both lanes in a shared orientation before comparing marks.
        pair = min((lanes, lanes[::-1], [a[::-1] for a in lanes], [a[::-1] for a in lanes[::-1]]), key=key)
        bars.append(pair)

    def ray(bar, side, j):
        r, c = bar[side][j]
        y, x = bar[1 - side][j]
        dr, dc = r - y, c - x
        while True:
            r += dr
            c += dc
            if not (0 <= r < h and 0 <= c < w):
                return
            yield r, c

    marks = {p[0] for p in parts if len(p) == 1}
    signals = {}
    for bar in bars:
        for side, lane in enumerate(bar):
            horizontal = lane[0][0] == lane[-1][0]
            for j in range(len(lane)):
                for r, c in ray(bar, side, j):
                    if grid[r][c] == bg:
                        continue
                    if (r, c) in marks and (r in (0, h - 1) if horizontal else c in (0, w - 1)):
                        signals[side, j] = grid[r][c]
                    break
    for bar in bars:
        for (side, j), color in signals.items():
            for r, c in ray(bar, side, j):
                out[r][c] = color
    return out


def _windows(grid):
    out = _copy(grid)
    wall = grid[0].index(5)
    objects = _components((r, c) for r, c, v in _points(grid) if v == 0)
    for obj in objects:
        for r, c in obj:
            out[r][c] = 6
    for obj in objects:
        top, left, bottom, right = _bounds(obj)
        move = wall - 1 - right
        for r, c in obj:
            out[r][c + move] = 0
        gaps = _components(
            (r, c) for r in range(top, bottom + 1) for c in range(left, right + 1) if grid[r][c] == 6
        )
        for gap in gaps:
            t, gap_left, b, x = _bounds(gap)
            if t == top or b == bottom or gap_left == left or x != right - 1:
                continue
            for r, c in gap:
                if c == right - 1:
                    for j in range(wall + 1, len(grid[0])):
                        out[r][j] = 2
    return out


def _route(grid):
    bg = _bg(grid)
    groups = {
        v: _components(((r, c) for r, c, p in _points(grid) if p == v), True)
        for v in set(sum(grid, [])) - {bg}
    }

    def squares(objs):
        return all(
            (b - t) == (x - left) and len(obj) == (b - t + 1) ** 2
            for obj in objs
            for t, left, b, x in [_bounds(obj)]
        )

    endpoints = next(objs for objs in groups.values() if len(objs) == 2 and squares(objs))
    nodes = next(objs for objs in groups.values() if objs is not endpoints and squares(objs))
    edges = next(objs for objs in groups.values() if objs is not nodes and objs is not endpoints)
    boxes = endpoints + nodes
    # Treat each connected stroke as one edge, regardless of its thickness.
    owner = {pos: k for k, box in enumerate(boxes) for pos in box}
    graph = [[] for _ in boxes]
    for line in edges:
        touch = sorted(
            {
                owner[r + i, c + j]
                for r, c in line
                for i in (-1, 0, 1)
                for j in (-1, 0, 1)
                if (r + i, c + j) in owner
            }
        )
        for i in touch:
            for j in touch:
                if i != j:
                    graph[i].append((j, line))
    queue = deque([0])
    pred = {0: None}
    while queue:
        u = queue.popleft()
        for v, line in graph[u]:
            if v in pred:
                continue
            pred[v] = u, line
            queue.append(v)
    if 1 not in pred:
        return None
    out = _copy(grid)
    v = 1
    while v:
        v, line = pred[v]
        for r, c in line:
            out[r][c] = 5
        if v:
            for r, c in boxes[v]:
                out[r][c] = 3
    return out


def _corridors(grid):
    out = _copy(grid)
    bg = _bg(grid)
    h, w = len(grid), len(grid[0])

    def pixel(r, c):
        return grid[r][c] if 0 <= r < h and 0 <= c < w else None

    def gate(r, c, dr, dc):
        a = pixel(r + dc, c - dr)
        return a not in (None, bg) and a == pixel(r - dc, c + dr)

    for i in range(1, h - 1):
        entrance = next((j for j in range(1, w) if any(grid[k][j] != bg for k in (i - 1, i, i + 1))), None)
        if entrance is None or pixel(i, entrance) != bg or not gate(i, entrance, 0, 1):
            continue
        out[i][0] = bg
        r, c, dr, dc = i, 0, 0, 1
        seen = set()
        while (r, c, dr, dc) not in seen:
            seen.add((r, c, dr, dc))
            if pixel(r + dr, c + dc) == bg:
                r += dr
                c += dc
                continue
            turn = next(
                (
                    (a, b)
                    for a, b in ((dc, -dr), (-dc, dr))
                    if pixel(r + a, c + b) == bg and gate(r + a, c + b, a, b)
                ),
                None,
            )
            if turn is None:
                break
            dr, dc = turn
        out[r][c] = grid[i][0]
    return out


def _repair(grid):
    h, w = len(grid), len(grid[0])
    out = _copy(grid)
    directions = ((-1, 0), (1, 0), (0, -1), (0, 1))

    def at(r, c):
        return out[r][c] if 0 <= r < h and 0 <= c < w else 0

    def inside(r, c):
        return 0 <= r < h and 0 <= c < w

    # Recover the colors at red bends before redirecting yellow-marked arms.
    red = set()
    for r, c, v in _points(grid):
        if v != 2:
            continue
        color = next((at(r + i, c + j) for i, j in directions if at(r + i, c + j) not in (0, 2, 4)), 0)
        red.add(color)
        out[r][c] = color
    forced = {}
    extensions = set()
    for r, c, v in _points(grid):
        if v != 4:
            continue
        dr, dc = next(
            (i, j) for i, j in directions if at(r + i, c + j) and at(r + i, c + j) == at(r + 2 * i, c + 2 * j)
        )
        dy, dx = dr, dc
        color = at(r + dr, c + dc)
        y, x = r + 2 * dr, c + 2 * dc
        for _ in range(h * w):
            if not inside(y, x) or at(y, x) not in (0, color):
                break
            out[y][x] = 0
            if grid[y][x] == 2:
                turn = next(((j, i) for j, i in ((dc, -dr), (-dc, dr)) if at(y + j, x + i) == color), None)
                if turn:
                    dr, dc = turn
            y += dr
            x += dc
        y, x = r, c
        while inside(y, x):
            if at(y, x) not in (0, color, 4):
                forced[frozenset((at(y, x), color))] = color
            extensions.add((y, x))
            out[y][x] = color
            y -= dy
            x -= dx
    # Missing crossings follow the layer order at another crossing of the pair.
    ambiguous = []
    for r, c, v in _points(out):
        a, b = at(r - 1, c), at(r, c - 1)
        vertical = a and a == at(r + 1, c)
        horizontal = b and b == at(r, c + 1)
        if vertical and horizontal and a != b:
            pair = frozenset((a, b))
            if not v:
                ambiguous.append((r, c, a, b))
            elif pair & red and (r, c) not in extensions:
                out[r][c] = b if v == a else a
                forced[pair] = out[r][c]
            else:
                forced[pair] = v
        elif not v:
            if vertical and not any(at(r - 1, c + d) == at(r + 1, c + d) == a for d in (-1, 1)):
                out[r][c] = a
            elif horizontal and not any(at(r + d, c - 1) == at(r + d, c + 1) == b for d in (-1, 1)):
                out[r][c] = b
    for r, c, a, b in ambiguous:
        out[r][c] = forced.get(frozenset((a, b)), a)
    return out


RULES = {
    "02": _pulse,
    "05": _nesting,
    "08": _flow,
    "11": _launch,
    "14": _ornaments,
    "17": _tally,
    "20": _beams,
    "23": _windows,
    "26": _route,
    "29": _mirror,
    "32": _slide,
    "35": _corridors,
    "38": _quadrants,
    "41": _tiles,
    "44": _bingo,
    "47": _stamps,
    "50": _lengths,
    "53": _repair,
}
