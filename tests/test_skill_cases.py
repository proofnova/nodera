"""Check synthetic geometry independently of the random construction process."""

import hashlib
import json
import unittest
from collections import Counter
from unittest.mock import patch

from tools import skill_cases


def _cells(grid, color):
    return {(r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v == color}


def _palette(grid):
    return [color for color, _ in Counter(v for line in grid for v in line).most_common()]


def _neighbors(point):
    y, x = point
    return {(r, c) for r in range(y - 1, y + 2) for c in range(x - 1, x + 2)} - {point}


def _transpose(grid):
    return [list(col) for col in zip(*grid, strict=True)]


class SyntheticCasesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = list(skill_cases.cases("orchard-rooftop-571"))

    def test_seed_and_inventory(self):
        encoded = json.dumps(self.tasks, separators=(",", ":")).encode()
        self.assertEqual(
            hashlib.sha256(encoded).hexdigest(),
            "7f7dc1d2c340000c2c1e8e246e2c03105745ab27e8ba6aaea274eeec865e2f5e",
        )
        self.assertNotEqual(self.tasks[0], next(skill_cases.cases("another-invented-seed")))
        self.assertEqual(
            [(f, i) for f, i, _, _ in self.tasks],
            [(f, i) for f in ("hinges", "frames", "slides", "points") for i in range(32)],
        )
        seen = set()
        for _, _, train, test in self.tasks:
            self.assertEqual((len(train), len(test)), (3, 2))
            for source, target in train + test:
                self.assertNotEqual(source, target)
                self.assertEqual(len(source), len(target))
                self.assertTrue(1 <= len(source) <= 30 and 1 <= len(source[0]) <= 30)
                for row in source + target:
                    self.assertEqual(len(row), len(source[0]))
                    self.assertTrue(all(type(v) is int and 0 <= v <= 9 for v in row))
                seen.add(tuple(map(tuple, source)))
        self.assertEqual(len(seen), 640)

    def test_retry_preserves_slot(self):
        calls = []
        original = skill_cases._hinges

        def collide_once(draw, attached):
            calls.append(attached)
            if len(calls) == 2:
                return self.tasks[0][2][0]
            return original(draw, attached)

        with patch.object(skill_cases, "_hinges", collide_once):
            self.assertEqual(next(skill_cases.cases("orchard-rooftop-571")), self.tasks[0])
        self.assertEqual(calls[:4], [True, False, False, True])

    def test_hinges(self):
        variants = set()
        for family, _, train, test in self.tasks:
            if family != "hinges":
                continue
            states = []
            for source, target in train + test:
                bg, wall = _palette(source)
                vertical = max(line.count(wall) for line in source) < 3
                if vertical:
                    source, target = _transpose(source), _transpose(target)
                row = max(range(len(source)), key=lambda y: source[y].count(wall))
                gaps = [x for x, v in enumerate(source[row]) if v == bg]
                self.assertEqual(gaps, list(range(gaps[0], gaps[0] + 3)))
                self.assertGreaterEqual(min(gaps[0], len(source[0]) - gaps[-1] - 1), 3)
                arm = {(y, x) for y, x in _cells(source, wall) if y != row}
                attached = min(abs(y - row) for y, _ in arm) == 1
                distances = (1, 2) if attached else (2, 3)
                valid = [
                    {(row + dy * d, hinge + dx * d) for d in distances}
                    for dy in (-1, 1)
                    for hinge, dx in ((gaps[0] - 1, 1), (gaps[-1] + 1, -1))
                ]
                self.assertIn(arm, valid)
                variants.add((vertical, valid.index(arm), attached))
                states.append(attached)
                expected = [[bg] * len(source[0]) for _ in source]
                expected[row] = [wall] * len(source[0]) if attached else source[row]
                self.assertEqual(target, expected)
            self.assertEqual(states[:3], [True, False, True])
            self.assertCountEqual(states[3:], [True, False])
        self.assertEqual(len(variants), 16)

    def test_frames(self):
        counts = set()
        for family, _, train, test in self.tasks:
            if family != "frames":
                continue
            for source, target in train + test:
                bg, a, b = _palette(source)
                expected = [line[:] for line in source]
                ink = _cells(source, a) | _cells(source, b)
                boxes, dots = set(), set()
                for color in (a, b):
                    cells = _cells(source, color)
                    loose = {p for p in cells if not _neighbors(p) & ink}
                    self.assertIn(len(loose), (1, 2, 3))
                    counts.add(len(loose))
                    dots.update(loose)
                    ys, xs = zip(*(cells - loose), strict=True)
                    top, bottom, left, right = min(ys), max(ys), min(xs), max(xs)
                    self.assertEqual((bottom - top) % 2, 0)
                    box = {(y, x) for y in range(top, bottom + 1) for x in range(left, right + 1)}
                    self.assertFalse(boxes & box)
                    boxes.update(box)
                    self.assertEqual(
                        cells - loose, {(y, x) for y, x in box if y in (top, bottom) or x in (left, right)}
                    )
                    for y, x in loose:
                        expected[y][x] = bg
                    for x in range(right - 2, right - 2 * len(loose) - 1, -2):
                        self.assertGreater(x, left)
                        expected[(top + bottom) // 2][x] = color
                self.assertFalse(boxes & dots)
                self.assertEqual(expected, target)
        self.assertEqual(counts, {1, 2, 3})

    def test_slides(self):
        edges, block_counts = set(), set()
        for family, _, train, test in self.tasks:
            if family != "slides":
                continue
            for source, target in train + test:
                self.assertEqual(_palette(source)[0], 7)
                self.assertEqual(set(_palette(source)), {0, 5, 7})
                transposed = _transpose(source)
                borders = [source[0], source[-1], transposed[0], transposed[-1]]
                (edge,) = [i for i, line in enumerate(borders) if 0 in line]
                edges.add(edge)
                if edge >= 2:
                    source, target = transposed, _transpose(target)
                if edge % 2:
                    source, target = source[::-1], target[::-1]
                self.assertNotIn(0, (source[0][0], source[0][-1]))
                blocks = 0
                prev_depth = 0
                for before, after in zip(_transpose(source), _transpose(target), strict=True):
                    depth = before.count(0)
                    if depth:
                        self.assertEqual(before[:depth], [0] * depth)
                        if not prev_depth:
                            blocks += 1
                        else:
                            self.assertEqual(prev_depth, depth)
                        self.assertEqual(after, [7] * (len(before) - depth) + [0] * depth)
                    else:
                        self.assertEqual(before, after)
                    prev_depth = depth
                block_counts.add(blocks)
        self.assertEqual(edges, set(range(4)))
        self.assertEqual(block_counts, {1, 2, 3})

    def test_points(self):
        moves = {7: (-2, 0), 2: (0, -2), 9: (2, 0), 1: (0, 1)}
        for family, _, train, test in self.tasks:
            if family != "points":
                continue
            for source, target in train + test:
                for grid in (source, target):
                    self.assertEqual(set(_palette(grid)), set(moves) | {8})
                    points = set().union(*(_cells(grid, v) for v in moves))
                    self.assertFalse(any(_neighbors(p) & points for p in points))
                for color, (dy, dx) in moves.items():
                    self.assertEqual(
                        _cells(target, color), {(r + dy, c + dx) for r, c in _cells(source, color)}
                    )
