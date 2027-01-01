"""Independent synthetic tasks. No corpus, solver, or prediction dependencies."""

from __future__ import annotations

import hashlib
from itertools import product
from random import Random

FAMILIES = ("shadow", "border", "overlap", "detour")

Grid = list[list[int]]
Pair = dict[str, Grid]
Task = dict[str, list[Pair]]


def _blank(height: int, width: int, background: int) -> Grid:
    return [[background] * width for _ in range(height)]


def _dimensions(rng: Random, heights: range, widths: range) -> list[tuple[int, int]]:
    # Both queries always have dimensions unseen in the demonstrations.
    return rng.sample(list(product(heights, widths)), 5)


def _shadow(rng: Random) -> list[Pair]:
    background, ink, shade = rng.sample(range(10), 3)
    dy, dx = rng.choice((-1, 1)), rng.choice((-1, 1))
    copies_y, copies_x = rng.randint(2, 4), rng.randint(2, 4)
    pairs = []
    for h, w in _dimensions(rng, range(3, 8), range(3, 8)):
        source = _blank(h, w, background)
        cells = list(product(range(h), range(w)))
        # Keep at least one wrapped destination clear of original ink.
        edge = [(r, c) for r, c in cells if r + dy in (-1, h) or c + dx in (-1, w)]
        y, x = rng.choice(edge)
        cells.remove((y, x))
        cells.remove(((y + dy) % h, (x + dx) % w))
        source[y][x] = ink
        for r, c in rng.sample(cells, rng.randint(1, h * w // 3 - 1)):
            source[r][c] = ink
        tile = [row[:] for row in source]
        for r, c in product(range(h), range(w)):
            if source[r][c] == ink:
                i, j = (r + dy) % h, (c + dx) % w
                if source[i][j] == background:
                    tile[i][j] = shade
        result = [tile[r % h] * copies_x for r in range(h * copies_y)]
        pairs.append({"input": source, "output": result})
    return pairs


def _border(rng: Random) -> list[Pair]:
    background, ink = rng.sample(range(10), 2)
    pairs = []
    for h, w in _dimensions(rng, range(2, 5), range(2, 5)):
        source = _blank(h, w, background)
        cells = list(product(range(h), range(w)))
        rim = [(r, c) for r, c in cells if r in (0, h - 1) or c in (0, w - 1)]
        chosen = rng.sample(rim, 2)
        others = [p for p in cells if p not in chosen]
        chosen += rng.sample(others, rng.randint(0, h * w // 2 - 1))
        for r, c in chosen:
            source[r][c] = ink
        result = _blank(h * (h + 2), w * (w + 2), background)
        for r, c in chosen:
            y, x = (r + 1) * h, (c + 1) * w
            for i in range(h):
                result[y + i][x : x + w] = [ink] * w
            # Each exposed side produces a stamp. A corner has two sides.
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                if 0 <= r + dr < h and 0 <= c + dc < w:
                    continue
                u, v = y + dr * h, x + dc * w
                for i, row in enumerate(source):
                    result[u + i][v : v + w] = row
        pairs.append({"input": source, "output": result})
    return pairs


def _overlap(rng: Random) -> list[Pair]:
    background, ink, shared, single = rng.sample(range(10), 4)
    flip_y, flip_x = rng.choice(((True, False), (False, True), (True, True)))
    pairs = []
    for h, w in _dimensions(rng, range(5, 14), range(5, 14)):
        source = _blank(h, w, background)
        result = _blank(h, w, background)
        # Choose some complete and some broken pairs, ensuring both labels
        # occur even in a small grid. Fixed points are optional overlaps.
        twins = []
        for r, c in product(range(h), range(w)):
            mate = (h - 1 - r if flip_y else r, w - 1 - c if flip_x else c)
            if (r, c) < mate:
                twins.append(((r, c), mate))
            elif (r, c) == mate and rng.randrange(3) == 0:
                source[r][c] = ink
                result[r][c] = shared
        rng.shuffle(twins)
        together = rng.randint(1, len(twins) // 3)
        apart = rng.randint(2, len(twins) // 2)
        for a, b in twins[:together]:
            for r, c in (a, b):
                source[r][c] = ink
                result[r][c] = shared
        for pair in twins[together : together + apart]:
            r, c = rng.choice(pair)
            source[r][c] = ink
            result[r][c] = single
        pairs.append({"input": source, "output": result})
    return pairs


def _detour(rng: Random) -> list[Pair]:
    background, path, wall = rng.sample(range(10), 3)
    vertical, reverse = rng.choice(list(product((False, True), repeat=2)))
    pairs = []
    for lanes, length in _dimensions(rng, range(9, 18), range(12, 25)):
        lane = rng.randrange(3, lanes - 3)
        count = rng.randint(2, min(4, 1 + (length - 7) // 4))
        # Reserving three extra cells per gap makes consecutive detours
        # disjoint, with at least three straight cells at either end.
        slots = rng.sample(range(3, length - 3 - 3 * (count - 1)), count)
        walls = [x + 3 * i for i, x in enumerate(sorted(slots))]
        source = _blank(lanes, length, background)
        source[lane][0] = path
        result = _blank(lanes, length, background)
        result[lane] = [path] * length
        for x in walls:
            source[lane][x] = result[lane][x] = wall
            for y in (lane - 1, lane + 1):
                result[y][x - 1 : x + 2] = [path] * 3
        pair = {"input": source, "output": result}
        for key, grid in pair.items():
            if reverse:
                grid = [row[::-1] for row in grid]
            if vertical:
                grid = [list(row) for row in zip(*grid)]
            pair[key] = grid
        pairs.append(pair)
    return pairs


def make_task(family: str, number: int, seed: int) -> Task:
    """Generate one indexed task from a 64-bit public seed."""
    if (
        family not in FAMILIES
        or type(number) is not int
        or type(seed) is not int
        or not 1 <= number <= 100
        or not 0 <= seed < 2**64
    ):
        raise ValueError("Expected a known family, index 1..100, and unsigned 64-bit seed")
    key = f"{seed:016x}/{family}/{number}".encode("ascii")
    rng = Random(int.from_bytes(hashlib.sha256(key).digest(), "big"))
    builders = {"shadow": _shadow, "border": _border, "overlap": _overlap, "detour": _detour}
    pairs = builders[family](rng)
    return {"train": pairs[:3], "test": pairs[3:]}
