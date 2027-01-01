"""Fit small pixel programs to demonstrations with unchanged grid dimensions.

Each leaf copies a color from the input (possibly a contextual color) or
paints a literal. A split tests a geometric property, a color or a count.
Training sets are represented by bit masks, so an exact two-leaf search is
cheap even for very sparse edits. More complex programs use bounded greedy
splits. No property of the query participates in fitting or ranking.
"""

from collections import Counter
from dataclasses import dataclass
from itertools import chain

Grid = list[list[int]]
_VOID = 10
_DIRECTIONS = ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, 1), (-1, 1), (1, -1))


@dataclass(slots=True)
class _Column:
    data: bytes
    kind: str
    cost: int


class _Features:
    """Columns have the same order and semantics for every input."""

    def __init__(self, grid: Grid):
        self.h, self.w = len(grid), len(grid[0])
        self.pixels = bytes(chain.from_iterable(grid))
        self.size = len(self.pixels)
        self.indices = range(self.size)
        self.columns: list[_Column] = []
        counts = Counter(self.pixels)
        self.bg = min(counts, key=lambda c: (-counts[c], c))
        self.add(self.pixels, "color", 0)
        self.add((c != self.bg for c in self.pixels), "flag", 1)
        self.palette(counts)
        self.position()
        self.lines()
        self.rays()
        self.components(False, False)
        self.components(True, False)
        self.components(False, True)

    def add(self, values, kind="count", cost=4):
        self.columns.append(_Column(bytes(values), kind, cost))

    def palette(self, counts):
        p, bg = self.pixels, self.bg
        fg = [c for c in counts if c != bg]
        common = sorted(fg, key=lambda c: (-counts[c], c))
        rare = sorted(fg, key=lambda c: (counts[c], c))
        for c in (bg, (common or [_VOID])[0], (rare or [_VOID])[0]):
            self.add([c] * self.size, "copy", 2 if c == bg else 3)
            self.add((v == c for v in p), "flag", 3)
        self.add((min(255, counts[c]) for c in p), cost=5)
        self.add([len(counts)] * self.size, cost=8)

        # Bounding boxes can join disconnected endpoints and broken outlines.
        w = self.w
        by_color = {c: [] for c in counts}
        for i, c in enumerate(p):
            by_color[c].append(i)

        def box(indices):
            xs = [i % w for i in indices]
            return min(xs), indices[0] // w, max(xs), indices[-1] // w

        boxes = {c: box(by_color[c]) for c in fg}
        inside = bytearray([_VOID]) * self.size
        edge = inside.copy()
        corner = inside.copy()
        for c in sorted(fg, key=lambda c: -len(by_color[c])):
            left, top, right, bottom = boxes[c]
            for y in range(top, bottom + 1):
                for x in range(left, right + 1):
                    i = y * w + x
                    inside[i] = c
                    if x in (left, right) or y in (top, bottom):
                        edge[i] = c
                    if x in (left, right) and y in (top, bottom):
                        corner[i] = c
        for values in (inside, edge, corner):
            self.add(values, "color", 5)
            self.add((c != _VOID for c in values), "flag", 4)

    def position(self):
        h, w, p = self.h, self.w, self.pixels
        xs = [i % w for i in self.indices]
        ys = [i // w for i in self.indices]
        border = [min(x, y, w - 1 - x, h - 1 - y) for x, y in zip(xs, ys)]
        self.add((v == 0 for v in border), "flag", 2)
        self.add(border, cost=6)
        for coords, length in ((xs, w), (ys, h)):
            self.add((v == 0 for v in coords), "flag", 3)
            self.add((v == length - 1 for v in coords), "flag", 3)
            self.add((v * 2 == length - 1 for v in coords), "flag", 4)
            self.add((v % 2 for v in coords), "flag", 5)
            self.add(coords, cost=10)
            self.add((length - v - 1 for v in coords), cost=10)
        self.add(((x + y) % 2 for x, y in zip(xs, ys)), "flag", 4)
        self.add((x == y for x, y in zip(xs, ys)), "flag", 5)
        self.add((x + y == w - 1 for x, y in zip(xs, ys)), "flag", 5)
        # These are also useful as paint sources for completing symmetries.
        for transformed in (
            (p[y * w + w - 1 - x] for x, y in zip(xs, ys)),
            (p[(h - 1 - y) * w + x] for x, y in zip(xs, ys)),
            reversed(p),
            (p[x * w + y] if h == w else _VOID for x, y in zip(xs, ys)),
            (p[(h - 1 - y) + w * (w - 1 - x)] if h == w else _VOID for x, y in zip(xs, ys)),
        ):
            self.add(transformed, "color", 4)

    def lines(self):
        w, h, bg, p = self.w, self.h, self.bg, self.pixels
        for length, step, starts in ((w, 1, range(0, self.size, w)), (h, w, range(w))):
            fields = [bytearray(self.size) for _ in range(7)]
            for start in starts:
                line = range(start, start + step * length, step)
                freq = Counter(p[i] for i in line if p[i] != bg)
                total = sum(freq.values())
                most = max(freq, key=freq.get, default=_VOID)
                least = min(freq, key=freq.get, default=_VOID)
                for i in line:
                    fields[0][i] = total
                    fields[1][i] = len(freq)
                    fields[2][i] = most
                    fields[3][i] = least
                    fields[4][i] = freq[p[i]]
                    fields[5][i] = p[line[0]]
                    fields[6][i] = p[line[-1]]
            for j, values in enumerate(fields):
                self.add(values, "count" if j in (0, 1, 4) else "color", 4)
            self.add((v > 0 for v in fields[0]), "flag", 2)
            self.add((v == length for v in fields[0]), "flag", 3)

    def rays(self):
        p, w, bg, size = self.pixels, self.w, self.bg, self.size
        adjacent, visible, distances = [], [], []
        for d, (dy, dx) in enumerate(_DIRECTIONS):
            delta = dy * w + dx
            near = bytearray([_VOID]) * size
            far, ray, other = near.copy(), near.copy(), near.copy()
            dist, run = bytearray(size), bytearray(size)
            for i in reversed(self.indices) if delta > 0 else self.indices:
                j = i + delta
                if not (0 <= j < size and 0 <= i % w + dx < w):
                    continue
                near[i] = p[j]
                far[i] = near[j]
                if p[j] != bg:
                    ray[i] = p[j]
                    dist[i] = 1
                elif ray[j] != _VOID:
                    ray[i] = ray[j]
                    dist[i] = dist[j] + 1
                if p[i] == p[j]:
                    run[i] = run[j] + 1
                    other[i] = other[j]
                else:
                    other[i] = p[j]
            adjacent.append(near)
            visible.append(ray)
            distances.append(dist)
            extra = int(d >= 4)
            for values, cost in ((near, 2), (far, 6), (ray, 3), (other, 5)):
                self.add(values, "color", cost + extra)
            self.add((x == y for x, y in zip(near, p)), "flag", 3 + extra)
            self.add((x != _VOID and x != bg for x in near), "flag", 2 + extra)
            self.add((x != _VOID for x in ray), "flag", 2 + extra)
            self.add(run, cost=5 + extra)
            self.add(dist, cost=6 + extra)
        for j in range(0, 8, 2):
            for field in (adjacent, visible):
                a, b = field[j : j + 2]
                both = [x not in (bg, _VOID) and y not in (bg, _VOID) for x, y in zip(a, b)]
                same = [ok and x == y for ok, x, y in zip(both, a, b)]
                self.add(same, "flag", 3)
                self.add(both, "flag", 3)
                # Connect matching endpoints without overwriting other marks.
                self.add((ok and c == bg for ok, c in zip(same, p)), "flag", 3)
            self.add((x == y and x != 0 for x, y in zip(*distances[j : j + 2])), "flag", 5)
        for group in (range(4), range(8), range(4, 8)):
            counts = [bytearray(size) for _ in range(7)]
            colors = [bytearray([_VOID]) * size for _ in range(5)]
            for i, c in enumerate(p):
                neighbors = [adjacent[j][i] for j in group]
                marked = [v for v in neighbors if v != _VOID and v != bg]
                counts[0][i] = len(marked)
                counts[1][i] = neighbors.count(c)
                counts[2][i] = len(set(marked))
                if marked:
                    colors[0][i] = max(marked, key=marked.count)
                    colors[1][i] = min(marked, key=marked.count)
                    colors[4][i] = marked[0]
                active = [j for j in group if distances[j][i]]
                counts[3][i] = len(active)
                counts[4][i] = len({visible[j][i] for j in active})
                if active:
                    closest = min(active, key=lambda j: distances[j][i])
                    colors[2][i] = visible[closest][i]
                    counts[5][i] = distances[closest][i]
                for j in group:
                    v = visible[j][i]
                    if j % 2 == 0 and v != _VOID and v == visible[j + 1][i]:
                        counts[6][i] += 1
                        colors[3][i] = v
            for values in counts:
                self.add(values, cost=3)
            for values in colors:
                self.add(values, "color", 3)
            self.add((c == bg and v > 0 for c, v in zip(p, counts[0])), "flag", 3)
            for k in (0, 3, 6):
                self.add((v > 0 for v in counts[k]), "flag", 2)

    def components(self, diagonal, mixed):
        p, w, bg = self.pixels, self.w, self.bg
        done = bytearray(self.size)
        fields = [bytearray(self.size) for _ in range(11)]
        directions = _DIRECTIONS if diagonal else _DIRECTIONS[:4]
        sizes = []
        for seed, c in enumerate(p):
            if done[seed]:
                continue
            done[seed] = 1
            part = [seed]
            border = False
            boundary = []
            left, right = self.w, -1
            top, bottom = self.h, -1
            for i in part:
                y, x = divmod(i, w)
                left, right = min(x, left), max(x, right)
                top, bottom = min(y, top), max(y, bottom)
                for dy, dx in directions:
                    j = i + dy * w + dx
                    if not (0 <= j < self.size and 0 <= x + dx < w):
                        border = True
                    elif c == p[j] or (mixed and c != bg and p[j] != bg):
                        if not done[j]:
                            done[j] = 1
                            part.append(j)
                    else:
                        boundary.append(p[j])
            freq = Counter(boundary)
            around = max(freq, key=freq.get, default=_VOID)
            width, height = right - left + 1, bottom - top + 1
            area = min(255, len(part))
            if c != bg:
                sizes.append(area)
            for i in part:
                y, x = divmod(i, w)
                fields[0][i] = area
                fields[1][i] = width
                fields[2][i] = height
                fields[3][i] = border
                fields[4][i] = width * height == len(part)
                fields[5][i] = width == height
                fields[6][i] = around
                fields[7][i] = len(freq)
                fields[8][i] = x in (left, right) or y in (top, bottom)
                fields[9][i] = x in (left, right) and y in (top, bottom)
                fields[10][i] = 2 * x == left + right and 2 * y == top + bottom
        extra = int(diagonal or mixed)
        for j, values in enumerate(fields):
            kind = "color" if j == 6 else "count" if j in (0, 1, 2, 7) else "flag"
            self.add(values, kind, 3 + extra if j in (0, 3, 6) else 5 + extra)
        for area in (min(sizes, default=0), max(sizes, default=0)):
            self.add((k == area and c != bg for k, c in zip(fields[0], p)), "flag", 4 + extra)


@dataclass(frozen=True, slots=True)
class _Test:
    column: int
    value: int
    threshold: bool = False


# A leaf is a column index, or -(c+1) for literal color c.
_Tree = int | tuple[_Test, "_Tree", "_Tree"]
_Tests = list[tuple[int, int, _Test]]
_Actions = list[tuple[int, int, int]]


def _apply(tree: _Tree, columns: list[_Column], i: int) -> int:
    while isinstance(tree, tuple):
        test, yes, no = tree
        v = columns[test.column].data[i]
        branch = v <= test.value if test.threshold else v == test.value
        tree = yes if branch else no
    return columns[tree].data[i] if tree >= 0 else -1 - tree


def _matches(column: bytes, value: int) -> int:
    # Parse one ASCII binary digit per pixel to keep bit operations compact.
    return int(column.translate(b"0" * value + b"1" + b"0" * (255 - value)), 2)


def _candidates(features: list[_Features], target: bytes) -> tuple[_Tests, _Actions]:
    tests = []
    actions = [(2, _matches(target, c), -1 - c) for c in sorted(set(target))]
    expected = int.from_bytes(target, "little")
    for j, group in enumerate(zip(*(f.columns for f in features))):
        col = group[0]
        data = b"".join(g.data for g in group)
        if col.kind in ("color", "copy"):
            diff = (int.from_bytes(data, "little") ^ expected).to_bytes(len(data), "little")
            hit = _matches(diff, 0)
            if hit:
                actions.append((col.cost, hit, j))
        if col.kind == "copy":
            continue
        vals = sorted(set(data))
        if len(vals) < 2:
            continue
        if col.kind == "flag":
            tests.append((col.cost, _matches(data, 1), _Test(j, 1)))
            continue
        prefix = 0
        for k, v in enumerate(vals):
            mask = _matches(data, v)
            if col.kind == "color":
                cost = col.cost + 1
            else:
                cost = col.cost + int(v > 2)
            if len(vals) <= 16 or k < 5 or k + 4 >= len(vals):
                tests.append((cost, mask, _Test(j, v)))
            prefix |= mask
            if col.kind == "count" and 0 < k < len(vals) - 2:
                if len(vals) <= 16 or k % max(1, len(vals) // 8) == 0:
                    tests.append((cost + 1, prefix, _Test(j, v, True)))
    return tests, actions


def _weighted(tests, actions, columns, full, style):
    """Vary the cost of color literals versus transferable color sources."""
    weighted = []
    for cost, mask, test in tests:
        kind = columns[test.column].kind
        if style == "relative" and kind == "color" and test.value != _VOID:
            cost += 4
        if style == "local" and kind == "count":
            cost += 2
        weighted.append((cost, mask, test))
    unique = {}
    for cost, mask, test in sorted(weighted, key=lambda item: item[0]):
        unique.setdefault(min(mask, full ^ mask), (cost, mask, test))
    choices = []
    for cost, mask, source in actions:
        if style == "relative" and source < 0:
            cost += 4
        elif style == "literal" and source > 0:
            cost += 2
        elif style == "local" and source > 0 and columns[source].kind == "copy":
            cost += 2
        choices.append((cost, mask, source))
    return list(unique.values()), sorted(choices, key=lambda item: item[0])


def _stump(tests, misses):
    """Find a cheap exact split by separating the errors of two leaves."""
    pairs = []
    for i, (a, ma, sa) in enumerate(misses):
        for b, mb, sb in misses[:i]:
            if not ma & mb:
                pairs.append((a + b, ma, sa, mb, sb))
    best = None
    limit = 1000
    for cost, ma, sa, mb, sb in sorted(pairs, key=lambda item: item[0])[:12]:
        for price, mask, test in tests:
            score = price + cost
            if score >= limit:
                break
            if not ma & mask and mb & mask == mb:
                best = (test, sa, sb)
            elif not mb & mask and ma & mask == ma:
                best = (test, sb, sa)
            else:
                continue
            limit = score
            break
    return best


def _fit(tests: _Tests, actions: _Actions, full: int, style: str) -> _Tree | None:
    """Bound the tree size and work independently of machine speed."""
    remaining = 12
    budget = min(32000, 40000000 // full.bit_length())

    def grow(rows: int, depth: int):
        nonlocal budget, remaining
        misses = []
        seen = set()
        for cost, mask, source in actions:
            miss = rows ^ (mask & rows)
            if not miss:
                return source
            if miss != rows and miss not in seen:
                misses.append((cost, miss, source))
                seen.add(miss)
        if not misses or depth >= 10 or remaining <= 0 or budget < len(tests):
            return None
        budget -= len(tests)
        remaining -= 1
        answer = _stump(tests, misses)
        if answer is not None:
            return answer

        # Pick a binary label for Gini gain. Sparse edits benefit from asking
        # "must this cell change?" before attempting to assign a paint color.
        if style == "literal":
            eligible = [m for m in misses if m[2] < 0]
        elif style == "local":
            eligible = [m for m in misses if m[2] == 0]
        else:
            eligible = []
        pivot = min(eligible or misses, key=lambda m: m[1].bit_count())[1]
        n, positive = rows.bit_count(), pivot.bit_count()
        best_score = -1.0
        split = None
        for cost, mask, test in tests:
            yes = rows & mask
            count = yes.bit_count()
            if not 0 < count < n:
                continue
            delta = n * (pivot & yes).bit_count() - positive * count
            score = delta**2 / (count * (n - count) * (5 + cost))
            if score > best_score:
                best_score, split = score, (test, yes)
        if split is None:
            return None
        test, yes = split
        left = grow(yes, depth + 1)
        if left is None:
            return None
        right = grow(rows ^ yes, depth + 1)
        return None if right is None else (test, left, right)

    return grow(full, 0)


def _size(tree: _Tree) -> int:
    if isinstance(tree, int):
        return 0
    return 1 + _size(tree[1]) + _size(tree[2])


def proposals(demos: list[tuple[Grid, Grid]], query: Grid) -> list[dict]:
    """Return at most three distinct, demonstration-exact cell programs."""
    if not demos or any(len(x) != len(y) or len(x[0]) != len(y[0]) for x, y in demos):
        return []
    if len(demos) > 64 or sum(len(x) * len(x[0]) for x, _ in demos) > 9000:
        return []
    features = [_Features(x) for x, _ in demos]
    target = bytes(v for _, y in demos for row in y for v in row)
    full = (1 << len(target)) - 1
    tests, actions = _candidates(features, target)
    programs = []
    for style in ("local", "relative", "literal"):
        splits, leaves = _weighted(tests, actions, features[0].columns, full, style)
        tree = _fit(splits, leaves, full, style)
        if tree is None:
            continue
        if any(tree == t for _, t in programs):
            continue
        if bytes(_apply(tree, f.columns, i) for f in features for i in f.indices) == target:
            programs.append((style, tree))
    if not programs:
        return []
    f = _Features(query)
    result = []
    for style, tree in sorted(programs, key=lambda item: _size(item[1])):
        values = [_apply(tree, f.columns, i) for i in f.indices]
        if _VOID in values:
            continue
        output = [values[i : i + f.w] for i in range(0, f.size, f.w)]
        if all(output != item["output"] for item in result):
            result.append({"rule": "cells/" + style, "output": output})
    return result
