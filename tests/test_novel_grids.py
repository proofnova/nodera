"""Construction checks on toy seeds, independent of any solver or corpus."""

from collections import Counter
from itertools import product
from unittest import TestCase

from tools.novel_grids import FAMILIES, make_task


def _pairs(family, seed=7):
    task = make_task(family, 1, seed)
    return [(p["input"], p["output"]) for p in task["train"] + task["test"]]


def _counts(grid):
    return Counter(cell for row in grid for cell in row)


class NovelGridTests(TestCase):
    def test_structure_and_replay(self):
        for family in FAMILIES:
            task = make_task(family, 100, 2**64 - 1)
            self.assertEqual(task, make_task(family, 100, 2**64 - 1))
            self.assertNotEqual(task, make_task(family, 99, 2**64 - 1))
            self.assertNotEqual(task, make_task(family, 100, 0))
            self.assertEqual((len(task["train"]), len(task["test"])), (3, 2))
            sizes = set()
            for pair in task["train"] + task["test"]:
                self.assertEqual(set(pair), {"input", "output"})
                sizes.add((len(pair["input"]), len(pair["input"][0])))
                for grid in pair.values():
                    self.assertTrue(1 <= len(grid) <= 30)
                    self.assertTrue(1 <= len(grid[0]) <= 30)
                    self.assertTrue(all(len(row) == len(grid[0]) for row in grid))
                    self.assertTrue(set(_counts(grid)) <= set(range(10)))
            self.assertEqual(len(sizes), 5)

    def test_index_bounds(self):
        for args in (
            ("other", 1, 0),
            ("shadow", True, 0),
            ("border", 1, False),
            ("overlap", 1.0, 0),
            ("detour", 1, 0.0),
            ("shadow", 0, 0),
            ("border", 101, 0),
            ("overlap", 1, -1),
            ("detour", 1, 2**64),
        ):
            with self.assertRaises(ValueError):
                make_task(*args)

    def test_shadow_wrap_and_repetition(self):
        possible = set(product((-1, 1), repeat=2))
        repeats = set()
        for src, dst in _pairs("shadow"):
            h, w = len(src), len(src[0])
            bg, ink = [v for v, _ in _counts(src).most_common()]
            (shade,) = set(_counts(dst)) - {bg, ink}
            repeats.add((len(dst) // h, len(dst[0]) // w))
            self.assertEqual((len(dst) % h, len(dst[0]) % w), (0, 0))
            for y, row in enumerate(dst):
                for x, cell in enumerate(row):
                    self.assertEqual(cell, dst[y % h][x % w])
            labels = {(r, c) for r in range(h) for c in range(w) if dst[r][c] == shade}
            for r, c in product(range(h), range(w)):
                self.assertEqual(src[r][c] == ink, dst[r][c] == ink)
            for dy, dx in possible.copy():
                expected = {
                    (y, x)
                    for y, x in product(range(h), range(w))
                    if src[y][x] == bg and src[(y - dy) % h][(x - dx) % w] == ink
                }
                wrapped = any(not (0 <= r - dy < h and 0 <= c - dx < w) for r, c in labels)
                if not wrapped or labels != expected:
                    possible.remove((dy, dx))
        self.assertTrue(possible)
        self.assertEqual(len(repeats), 1)
        self.assertTrue(all(2 <= n <= 4 for n in repeats.pop()))

    def test_border_including_corners(self):
        for src, dst in _pairs("border"):
            h, w = len(src), len(src[0])
            self.assertEqual((len(dst), len(dst[0])), (h * (h + 2), w * (w + 2)))
            bg = dst[0][0]
            for y, row in enumerate(dst):
                for x, value in enumerate(row):
                    i, j = y // h - 1, x // w - 1
                    if 0 <= i < h and 0 <= j < w:
                        expected = src[i][j]
                    elif (0 <= i < h) != (0 <= j < w):
                        edge = src[min(max(i, 0), h - 1)][min(max(j, 0), w - 1)]
                        expected = bg if edge == bg else src[y % h][x % w]
                    else:
                        expected = bg
                    self.assertEqual(value, expected)

    def test_overlap_on_original_support(self):
        compatible = {(True, False), (False, True), (True, True)}
        for src, dst in _pairs("overlap"):
            (bg,) = set(_counts(src)) & set(_counts(dst))
            self.assertEqual(len(_counts(dst)), 3)
            self.assertEqual([[x == bg for x in row] for row in src], [[x == bg for x in row] for row in dst])
            for flip_y, flip_x in compatible.copy():
                reflected = src[::-1] if flip_y else src
                if flip_x:
                    reflected = [row[::-1] for row in reflected]
                groups = {
                    (dst[y][x], other != bg)
                    for y, row in enumerate(reflected)
                    for x, other in enumerate(row)
                    if src[y][x] != bg
                }
                if len(groups) != 2 or len({v for _, v in groups}) != 2:
                    compatible.remove((flip_y, flip_x))
        self.assertTrue(compatible)

    def test_detour_both_lanes(self):
        starts = set()
        for src, dst in _pairs("detour"):
            bg, wall, path = [v for v, _ in _counts(src).most_common()]
            self.assertEqual(_counts(src)[path], 1)
            y, x = next((i, row.index(path)) for i, row in enumerate(src) if path in row)
            vertical = y in (0, len(src) - 1)
            if vertical:
                src, dst = list(zip(*src)), list(zip(*dst))
                y, x = x, y
            self.assertIn(x, (0, len(src[0]) - 1))
            starts.add((vertical, x == 0))
            walls = [j for j, value in enumerate(src[y]) if value == wall]
            self.assertTrue(2 <= len(walls) <= 4)
            self.assertGreaterEqual(min(y, len(src) - 1 - y, walls[0], len(src[0]) - 1 - walls[-1]), 3)
            self.assertTrue(all(b - a >= 4 for a, b in zip(walls, walls[1:])))
            for i, row in enumerate(dst):
                for j, value in enumerate(row):
                    if i == y:
                        expected = wall if j in walls else path
                    elif abs(i - y) == 1 and any(abs(j - k) <= 1 for k in walls):
                        expected = path
                    else:
                        expected = bg
                    self.assertEqual(value, expected)
        self.assertEqual(len(starts), 1)
