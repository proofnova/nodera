"""Geometry, component analysis and grid transformations."""

from collections import Counter, deque
from itertools import combinations
from math import isqrt

_ORTHO = ((-1, 0), (0, 1), (1, 0), (0, -1))
_DIAG = tuple((i, j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j)


def _cells(g):
    return {(i, j): v for i, r in enumerate(g) for j, v in enumerate(r)}


def _find(g, c):
    return {(i, j) for i, r in enumerate(g) for j, v in enumerate(r) if v == c}


def _bg(g):
    return Counter(v for r in g for v in r).most_common(1)[0][0]


def _box(points):
    rows, cols = zip(*points)
    return min(rows), min(cols), max(rows), max(cols)


def _copy(g):
    return [row[:] for row in g]


def _transpose(g):
    return [list(r) for r in zip(*g)]


def _rotate(g):
    return _transpose(g[::-1])


def _components(points, steps=_ORTHO):
    todo = set(points)
    while todo:
        start = min(todo)
        todo.remove(start)
        region = {start}
        stack = [start]
        while stack:
            r, c = stack.pop()
            for dr, dc in steps:
                p = r + dr, c + dc
                if p in todo:
                    todo.remove(p)
                    stack.append(p)
                    region.add(p)
        yield region


def _stripes(g):
    bg = _bg(g)
    marks = _find(g, 4)
    a, b, c, d = _box(marks)
    if a != c:
        if b != d:
            return None
        return _transpose(_stripes(_transpose(g)))
    out = _copy(g)
    # The leading stripe repeats every second line. Every third stripe recolors the entire scanline.
    for i, row in enumerate(out):
        for j in range(b, d + 1):
            row[j] = 4 if (i - a) % 2 == 0 else bg
        if abs(i - a) % 6 == 4:
            out[i] = [3 if v != bg else bg for v in row]
    return out


def _slide(g):
    a, b, c, d = _box(_find(g, 0))
    n = c - a + 1
    h, w = len(g), len(g[0])
    target = _box(_find(g, 2))[:2]
    # Search positions of the top left corner with the full square footprint clear.
    q = deque([(a, b)])
    dist = {(a, b): 0}
    while q:
        i, j = q.popleft()
        for di, dj in _ORTHO:
            r, s = i + di, j + dj
            if (r, s) in dist or not (0 <= r <= h - n and 0 <= s <= w - n):
                continue
            if all(3 not in row[s : s + n] for row in g[r : r + n]):
                dist[r, s] = dist[i, j] + 1
                q.append((r, s))
    a, b = target if target in dist else max(dist, key=dist.get)
    out = [[1 if v == 0 else v for v in row] for row in g]
    for i in range(a, a + n):
        out[i][b : b + n] = [0] * n
    return out


def _odd_panels(g):
    bars = [i for i, r in enumerate(g) if len(set(r)) == 1]
    cols = [i for i, r in enumerate(zip(*g)) if len(set(r)) == 1]
    out = []
    for a, b in zip(bars, bars[1:]):
        tiles = [[r[start : u + 1] for r in g[a:b]] for start, u in zip(cols, cols[1:])]
        out.extend(min(tiles, key=tiles.count))
    out.append(g[-1][: cols[1] + 1])
    return out


def _rings(g):
    size = 2 * (len(g) - 1)
    return [[g[min(i, j, size - 1 - i, size - 1 - j)][0] for j in range(size)] for i in range(size)]


def _relay(g):
    h, w = len(g), len(g[0])
    bg = _bg(g)
    cells = _cells(g)
    out = [[bg] * w for _ in g]
    targets = list(_components({k for k, v in cells.items() if v in (1, 3)}))
    path = _find(g, 2) | _find(g, 4)
    start = next(iter(_find(g, 4)))
    direction = next((di, dj) for di, dj in _ORTHO if (start[0] - di, start[1] - dj) in path)
    rays = deque([(start, direction)])
    while rays:
        (i, j), (di, dj) = rays.popleft()
        while 0 <= i < h and 0 <= j < w:
            obj = next((o for o in targets if (i, j) in o), None)
            if obj is not None:
                path.update(obj)
                targets.remove(obj)
                for r, s in sorted(obj):
                    if cells[r, s] == 3:
                        step = next(
                            (x, y)
                            for x, y in _ORTHO
                            if cells.get((r - x, s - y)) == 1 and (r + x, s + y) not in obj
                        )
                        rays.append(((r + step[0], s + step[1]), step))
                break
            if cells[i, j] in (1, 3):
                break
            path.add((i, j))
            i, j = i + di, j + dj
    for i, j in path:
        out[i][j] = 2
    return out


def _symbols(g):
    n = g[0].index(5)
    size = n * n
    out = [[0] * size for _ in range(size)]
    keys = {}
    for left in range(0, len(g[0]) - n + 1, n + 1):
        key = next((v for r in g[:n] for v in r[left : left + n] if v and v != 5), None)
        if key is None:
            continue
        color = next(v for r in g[2 * n + 2 :] for v in r[left : left + n] if v and v != 5)
        keys[key] = [(i, j, color) for i in range(n) for j in range(n) if g[i][left + j] == key]
    for i in range(n):
        for j in range(n):
            for left in range(0, len(g[0]) - n + 1, n + 1):
                k = g[n + 1 + i][left + j]
                for y, x, v in keys.get(k, ()):
                    out[n * i + y][n * j + x] = v
    return out


def _forms(points, flip=True):
    seen = set()
    for mirror in (1, -1) if flip else (1,):
        obj = {(r, mirror * c): v for (r, c), v in points.items()}
        for _ in range(4):
            a, b, _, _ = _box(obj)
            shape = {(i - a, j - b): v for (i, j), v in obj.items()}
            key = frozenset(shape.items())
            if key not in seen:
                seen.add(key)
                yield shape
            obj = {(j, -i): v for (i, j), v in obj.items()}


def _puzzle(g):
    cells = {p: v for p, v in _cells(g).items() if v}
    size = isqrt(len(cells))
    pieces = list(_components(cells, _DIAG))
    if len(pieces) != 4 or size * size != len(cells):
        return None
    # Each piece has an outside corner. Try rotations before reflections.
    for allow_flip in (False, True):
        choices = []
        for piece in pieces:
            placements = []
            for obj in _forms({p: cells[p] for p in piece}, allow_flip):
                _, _, end_r, end_c = _box(obj)
                for r in {0, size - 1 - end_r}:
                    for c in {0, size - 1 - end_c}:
                        placed = {(i + r, j + c): v for (i, j), v in obj.items()}
                        if 5 not in placed.values() or placed.get((0, 0)) == 5:
                            placements.append(placed)
            choices.append(placements)
        choices.sort(key=len)

        def fill(placed, levels):
            if not levels:
                return [[placed[i, j] for j in range(size)] for i in range(size)]
            for obj in levels[0]:
                if placed.keys().isdisjoint(obj):
                    sol = fill(placed | obj, levels[1:])
                    if sol:
                        return sol
            return None

        out = fill({}, choices)
        if out:
            return out
    return None


def _pack(g):
    h, w = len(g), len(g[0])
    bg = _bg(g)
    out = [[bg] * w for _ in g]
    frames = []
    for i in range(h - 4):
        for j in range(w - 4):
            border = g[i][j]
            if border not in (8, 2):
                continue
            if all(
                g[i + y][j + x] == (g[i + 2][j + 2] if 0 < y < 4 and 0 < x < 4 else border)
                for x in range(5)
                for y in range(5)
            ):
                frames.append((i, j, border))
    for color in (8, 2):
        used = [0] * h
        for i, j, b in sorted(frames, key=lambda t: t[1], reverse=color == 2):
            if b != color:
                continue
            left = max(used[i : i + 5])
            x = left if color == 8 else w - 5 - left
            for y in range(i, i + 5):
                out[y][x : x + 5] = g[y][j : j + 5]
                used[y] = left + 5
    return out


def _diagonals(g):
    out = _copy(g)
    hits = set()
    for (i, j), (r, c) in combinations(sorted(_find(g, 1)), 2):
        if abs(c - j) != r - i:
            continue
        step = 1 if c > j else -1
        for k in range(r - i + 1):
            a, b = i + k, j + k * step
            if g[a][b] == 6:
                hits.add((a, b, step))
            else:
                out[a][b] = 1
    for a, b, step in hits:
        for i in range(len(g)):
            j = b - (i - a) * step
            if 0 <= j < len(g[0]):
                out[i][j] = 6
    return out


def _circuits(g):
    cells = _cells(g)
    (bg, _), (wire, _) = Counter(cells.values()).most_common(2)
    r, c = next(
        (i, j)
        for (i, j), v in cells.items()
        if v == wire and all(cells.get((i + di, j + dj)) == wire for di, dj in _DIAG)
    )
    out = _copy(g)
    branches = {p for p, v in cells.items() if v != bg and max(abs(p[0] - r), abs(p[1] - c)) > 1}
    for obj in _components(branches):
        color = Counter(cells[p] for p in obj if cells[p] != wire).most_common(1)[0][0]
        for i, j in obj:
            if g[i][j] == wire:
                out[i][j] = color
    out[r][c] = Counter(v for v in cells.values() if v not in (wire, bg)).most_common(1)[0][0]
    return out


def _inlay(g):
    cells = _cells(g)
    parts = list(_components(p for p, v in cells.items() if v))
    frame = max(parts, key=len)
    a, b, u, v = _box(frame)
    scale = min(isqrt(len(o)) for o in parts if len(o) >= 4 and len(o) == isqrt(len(o)) ** 2)
    frame_color = cells[min(frame)]
    shapes = {}
    for obj in parts:
        if obj == frame or len(obj) % scale**2:
            continue
        top, left, _, _ = _box(obj)
        small = {((r - top) // scale, (c - left) // scale): 1 for r, c in obj}
        if len(small) * scale**2 != len(obj):
            continue
        for variant in _forms(small):
            shapes[frozenset(variant)] = cells[min(obj)]
    out = [[frame_color] * (scale * (v - b + 1)) for _ in range(scale * (u - a + 1))]
    gaps = {(i, j) for i in range(a, u + 1) for j in range(b, v + 1)} - frame
    for hole in _components(gaps):
        top, left, _, _ = _box(hole)
        ink = shapes[frozenset((i - top, j - left) for i, j in hole)]
        for r, c in hole:
            for i in range((r - a) * scale, (r - a + 1) * scale):
                out[i][(c - b) * scale : (c - b + 1) * scale] = [ink] * scale
    return out


def _orient(g):
    outside = [g[0], [r[-1] for r in g], g[-1], [r[0] for r in g]]
    sides = {
        Counter(row).most_common(1)[0][0]: index
        for index, row in enumerate(outside)
        if Counter(row).most_common(1)[0][1] >= len(row) - 2
    }
    obj = max(
        (
            o
            for o in _components(p for p, v in _cells(g).items() if v)
            if all(0 < i < len(g) - 1 and 0 < j < len(g[0]) - 1 for i, j in o)
        ),
        key=len,
    )
    a, b, c, d = _box(obj)
    for _ in range(4):
        for flip in (False, True):
            block = [r[b : d + 1] for r in g[a : c + 1]]
            if flip:
                block = block[::-1]
            edges = [block[0], [r[-1] for r in block], block[-1], [r[0] for r in block]]
            if all(edges[i].count(v) >= len(edges[i]) - 1 for v, i in sides.items()):
                return [
                    r[int(3 in sides.values()) : len(r) - int(1 in sides.values())]
                    for r in block[int(0 in sides.values()) : len(block) - int(2 in sides.values())]
                ]
        g = _rotate(g)
        a, b, c, d = b, len(g[0]) - 1 - c, d, len(g[0]) - 1 - a
    return None


def _relocate(g):
    bg = _bg(g)
    marks = _cells(g)
    walls = {p for p in marks if bg not in g[p[0]] or all(row[p[1]] != bg for row in g)}
    out = [[v if (i, j) in walls else bg for j, v in enumerate(row)] for i, row in enumerate(g)]
    targets = []
    objects = []
    for part in _components({p for p, v in marks.items() if p not in walls and v != bg}, _DIAG):
        if all(marks[p] == 9 for p in part):
            targets.append(part)
        elif any(marks[p] == 8 for p in part):
            objects.append({p: marks[p] for p in part})
    # Carry the colored tabs with each shape. Each tab must face its matching wall.
    for obj in objects:
        candidates = []
        for form in _forms(obj):
            anchor = {p for p, v in form.items() if v == 9}
            for target in targets:
                a, b = min(target)
                x, y = min(anchor)
                shifted = {(i + a - x, j + b - y): v for (i, j), v in form.items()}
                if {p for p, v in shifted.items() if v == 9} != target:
                    continue
                if any(p not in marks or p in walls for p in shifted):
                    continue
                ok = True
                for (i, j), v in shifted.items():
                    if v in (8, 9):
                        continue
                    found = False
                    for di, dj in _ORTHO:
                        if shifted.get((i - di, j - dj)) not in (8, 9):
                            continue
                        r, c = i + di, j + dj
                        while (r, c) in marks and (r, c) not in walls and (r, c) not in shifted:
                            r, c = r + di, c + dj
                        if (r, c) in walls and marks[r, c] == v:
                            found = True
                    if not found:
                        ok = False
                if ok:
                    candidates.append((shifted, target))
        if not candidates:
            return None
        placed, target = candidates[0]
        targets.remove(target)
        for (i, j), val in placed.items():
            out[i][j] = val
    return out


def _trim(g):
    a, b, c, d = _box(p for p, v in _cells(g).items() if v)
    return [r[b : d + 1] for r in g[a : c + 1]]


def _stamps(g):
    bars = [x for x, col in enumerate(zip(*g)) if set(col) == {6}]
    right = bars[-1] if len(bars) > 1 else len(g[0])
    out = [row[bars[0] + 1 : right] for row in g]
    for panel in [[r[: bars[0]] for r in g], [r[right + 1 :] for r in g]]:
        if not panel[0]:
            continue
        top = next(i for i, r in enumerate(panel) if any(r))
        end = next(i for i in range(top, len(panel)) if not any(panel[i]))
        stamp = _trim(panel[top:end])
        shape = _trim(panel[end:-8])
        pos = next(k for k, v in enumerate(panel[-7]) if v != 6)
        y, x = next(iter(_find([r[pos:] for r in panel[-7:-4]], 4)))
        dir_y, dir_x = next(p for p in _find([r[pos:] for r in panel[-3:]], 7) if p != (1, 1))
        turns = _ORTHO.index((dir_y - 1, dir_x - 1))
        for _ in range(turns):
            shape = _rotate(shape)
        colors = set(v for row in stamp for v in row)
        origin_y = (len(out) - len(shape) * len(stamp)) * y // 2
        origin_x = (len(out[0]) - len(shape[0]) * len(stamp[0])) * x // 2
        for (r, c), val in _cells(shape).items():
            if not val:
                continue
            for (i, j), color in _cells(stamp).items():
                out[origin_y + r * len(stamp) + i][origin_x + c * len(stamp[0]) + j] = sum(colors) - color
    return out


def _reflect(g):
    turns = {}
    for j in range(0, len(g[0]), 6):
        for s, d in ((j + 1, -1), (j + 4, 1)):
            if g[1][s]:
                turns[g[1][s]] = d
    board = g[6:]
    h, w = len(board), len(board[0])
    out = _copy(board)
    a, b, c, _ = _box(_find(board, 8))
    k = c - a + 1
    visited = set()
    for t in range(4):
        i, j = a, b
        while (i, j, t) not in visited:
            visited.add((i, j, t))
            di, dj = _ORTHO[t]
            nr, nc = i + di, j + dj
            if nr < 0 or nc < 0 or nr + k > h or nc + k > w:
                break
            wall = next(
                (board[r][s] for r in range(nr, nr + k) for s in range(nc, nc + k) if board[r][s] in turns),
                None,
            )
            if wall is not None:
                t = (t + turns[wall]) % 4
                continue
            i, j = nr, nc
            for r in range(i, i + k):
                out[r][j : j + k] = [8] * k
    return out


def _plume(g):
    bg = _bg(g)
    wall = Counter(v for row in g for v in row if v != bg).most_common(1)[0][0]
    # Rotate the vessel until the interior opens downwards.
    for turns in range(4):
        a, b, y, x = _box(_find(g, wall))
        edges = {p for p, v in _cells(g).items() if v != wall and p[0] <= y and b <= p[1] <= x}
        pockets = [
            o
            for o in _components(edges)
            if all(i > a and (j > b or b == 0) and (j < x or x == len(g[0]) - 1) for i, j in o)
            and any(i == y for i, j in o)
        ]
        if pockets:
            pocket = max(pockets, key=len)
            head = min(i for i, j in pocket)
            seed = next(
                (g[i][j] for i, j in sorted(pocket) if g[i][j] != bg),
                None,
            )
            if seed is not None:
                break
        g = _rotate(g)
    else:
        return None
    out = _copy(g)
    inside = [j for i, j in pocket if i == y]
    left, right = min(inside), max(inside)

    def period(column):
        return next((k for k in range(1, y + 1) if g[y - k][column] != wall), 1)

    pl = period(left - 1) if left else 1
    pr = period(right + 1) if right + 1 < len(g[0]) else 1
    blocked = set()
    for i in range(head, len(g)):
        if i <= y:
            cols = sorted(j for r, j in pocket if r == i)
        else:
            start = left - (i - y + pl - 1) // pl
            r = right + (i - y + pr - 1) // pr
            cols = range(max(0, start), min(len(g[0]), r + 1))
        for j in cols:
            if g[i][j] not in (bg, seed):
                blocked.add(j)
            if j not in blocked:
                out[i][j] = seed
    for _ in range((-turns) % 4):
        out = _rotate(out)
    return out


def _beams(g):
    cells = _cells(g)
    (bg, _), (wall, _) = Counter(cells.values()).most_common(2)
    out = _copy(g)
    beams = []

    def trace(sources, direction):
        dr, dc = direction
        speed = max(abs(dr), abs(dc))
        tracks = []
        for n in range(max(len(g), len(g[0])) + 1):
            y = (n * abs(dr) // speed) * (1 if dr >= 0 else -1)
            x = (n * abs(dc) // speed) * (1 if dc >= 0 else -1)
            step = {(i + y, j + x): v for (i, j), v in sources.items() if cells.get((i + y, j + x)) == bg}
            if not step:
                break
            tracks.append(step)
        if tracks:
            beams.append((tracks, direction))

    inks = sorted(set(cells.values()) - {bg, wall})
    for color in inks:
        a, b, c, d = _box(_find(g, color))
        for i in range(a - 1, c + 2):
            for j in range(b - 1, d + 2):
                if cells.get((i, j)) == bg:
                    trace({(i, j): color}, ((i > c) - (i < a), (j > d) - (j < b)))
    # Treat a lone corner gap in an otherwise axial field as a chipped frame.
    if len(inks) > 1 and sum(bool(di * dj) for _, (di, dj) in beams) == 1:
        beams = [beam for beam in beams if 0 in beam[1]]

    def paint(track):
        for step in track:
            for (i, j), val in step.items():
                out[i][j] = val

    # Merge the nearest crossing first. The direction sum gives the outgoing slope.
    while len(beams) > 1:
        clash = None
        for first_index, u in combinations(range(len(beams)), 2):
            first, (di, dj) = beams[first_index]
            second, (dr, dc) = beams[u]
            if (di, dj) == (dr, dc):
                continue
            for t, f in enumerate(first):
                for s, z in enumerate(second):
                    if f.keys() & z.keys():
                        end = t, s
                    elif (
                        di * dj * dr * dc
                        and (di == dr or dj == dc)
                        and any((i + (di - dr) // 2, j + (dj - dc) // 2) in z for i, j in f)
                    ):
                        end = t + 1, s + 1
                    else:
                        continue
                    option = (t + s, first_index, u, *end)
                    if min(end) > 0 and (clash is None or option < clash):
                        clash = option
        if clash is None:
            break
        _, first_index, u, t, s = clash
        second, (dr, dc) = beams.pop(u)
        first, (di, dj) = beams.pop(first_index)
        paint(first[:t])
        paint(second[:s])
        if (di + dr, dj + dc) != (0, 0):
            y, x = di + dr, dj + dc
            if not x or not y:
                y, x = (y > 0) - (y < 0), (x > 0) - (x < 0)
            trace(first[t - 1] | second[s - 1], (y, x))
    for track, _ in beams:
        paint(track)
    return out


def _follow(g):
    bg = _bg(g)
    bars = [j for j, r in enumerate(zip(*g)) if len(set(r)) == 1 and r[0] != bg]
    grid = [r[: bars[0]] for r in g] if bars else g
    points = {p for p, v in _cells(grid).items() if v != bg}
    arrow = max(_components(points, _DIAG), key=len)
    color = grid[min(arrow)[0]][min(arrow)[1]]
    for heading, (di, dj) in enumerate(_ORTHO):
        edge = max(i * di + j * dj for i, j in arrow)
        tips = [(i, j) for i, j in arrow if i * di + j * dj == edge]
        if len(tips) == 1 and sum((i - tips[0][0]) * dj - (j - tips[0][1]) * di for i, j in arrow) == 0:
            tip = tips[0]
            break
    else:
        return None
    # Follow collinear dots, turning only when the forward run ends.
    remaining = points - arrow
    shape = {(i - tip[0], j - tip[1]) for i, j in arrow}
    while remaining:
        r, c = tip
        candidates = []
        for i, j in remaining:
            if i != r and j != c:
                continue
            direction = _ORTHO.index(((i > r) - (i < r), (j > c) - (j < c)))
            if (direction - heading) % 4 == 2:
                continue
            candidates.append((direction != heading, abs(i - r) + abs(j - c), direction, (i, j)))
        if not candidates:
            break
        _, _, direction, tip = min(candidates)
        for _ in range((direction - heading) % 4):
            shape = {(j, -i) for i, j in shape}
        heading = direction
        remaining.remove(tip)
    out = [[bg] * len(grid[0]) for _ in grid]
    for i, j in shape:
        out[tip[0] + i][tip[1] + j] = color
    return out


RULES = {
    "03": _stripes,
    "06": _slide,
    "09": _odd_panels,
    "12": _rings,
    "15": _follow,
    "18": _relay,
    "21": _symbols,
    "24": _relocate,
    "27": _puzzle,
    "30": _circuits,
    "33": _inlay,
    "36": _stamps,
    "39": _pack,
    "42": _plume,
    "45": _diagonals,
    "48": _beams,
    "51": _reflect,
    "54": _orient,
}
