"""Synthetic rule families for the per-cell learner."""

import unittest
from copy import deepcopy

from nodera.cell_learner import proposals


def canvas(h, w, c=0):
    return [[c] * w for _ in range(h)]


def segments(h, w, color, spans):
    x, y = canvas(h, w), canvas(h, w)
    for row, left, r in spans:
        x[row][left] = x[row][r] = color
        y[row][left : r + 1] = [color] * (r - left + 1)
    return x, y


def hollow(h, w, rectangles):
    x, y = canvas(h, w), canvas(h, w)
    for t, left, b, r, c in rectangles:
        for i in range(t, b + 1):
            for j in range(left, r + 1):
                if i in (t, b) or j in (left, r):
                    x[i][j] = y[i][j] = c
                else:
                    y[i][j] = 8
    return x, y


def cross(h, w, c, points):
    x, y = canvas(h, w), canvas(h, w)
    for a, b in points:
        x[a][b] = c
        for i in range(h):
            y[i][b] = c
        for j in range(w):
            y[a][j] = c
    return x, y


def paint_adjacent(h, w, c, points):
    x = canvas(h, w)
    for i, j in points:
        x[i][j] = c
    y = deepcopy(x)
    for i, j in points:
        for a, b in ((i - 1, j), (i + 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < h and 0 <= b < w and x[a][b] == 0:
                y[a][b] = 6
    return x, y


class TestCellLearner(unittest.TestCase):
    def learns(self, demos, query):
        x, y = query
        before = deepcopy((demos, x))
        answers = proposals(demos, x)
        self.assertEqual((demos, x), before)
        self.assertLessEqual(len(answers), 3)
        self.assertEqual(len(answers), len({repr(a["output"]) for a in answers}))
        self.assertTrue(all(a["rule"].startswith("cells/") for a in answers))
        self.assertIn(y, [a["output"] for a in answers])

    def test_different_shape(self):
        self.assertEqual(proposals([([[1, 2]], [[3]])], [[1, 2]]), [])
        self.assertEqual(proposals([], [[1]]), [])

    def test_inconsistent(self):
        self.assertEqual(proposals([([[1]], [[1]]), ([[1]], [[3]])], [[1]]), [])

    def test_identity(self):
        self.learns([([[2]], [[2]])], ([[3, 4]], [[3, 4]]))

    def test_symmetry(self):
        a = [[0, 3, 0], [1, 2, 4]]
        b = [[1, 0], [2, 0], [3, 4]]
        q = [[2, 3, 0, 1], [9, 9, 0, 3]]
        self.learns([(x, [r[::-1] for r in x]) for x in (a, b)], (q, [r[::-1] for r in q]))

    def test_rays(self):
        self.learns(
            [segments(6, 8, 2, [(1, 2, 5), (3, 0, 7)]), segments(5, 9, 4, [(0, 4, 8), (3, 2, 7)])],
            segments(6, 11, 8, [(0, 2, 9), (3, 0, 4), (5, 1, 7)]),
        )

    def test_holes(self):
        self.learns(
            [hollow(8, 7, [(2, 1, 6, 5, 3)]), hollow(9, 11, [(2, 1, 4, 3, 1), (1, 6, 7, 9, 4)])],
            hollow(10, 10, [(0, 0, 5, 5, 7), (6, 6, 8, 9, 2)]),
        )

    def test_intersecting_lines(self):
        self.learns(
            [cross(5, 6, 3, [(2, 4)]), cross(6, 7, 5, [(0, 2), (4, 6)])],
            cross(8, 8, 7, [(0, 4), (3, 3), (6, 7)]),
        )

    def test_adjacent(self):
        self.learns(
            [paint_adjacent(5, 6, 3, [(2, 1), (3, 4)]), paint_adjacent(6, 7, 2, [(1, 2), (4, 3), (5, 3)])],
            paint_adjacent(7, 8, 1, [(0, 0), (1, 1), (5, 7), (5, 6)]),
        )

    def test_mixed_endpoints(self):
        def example(row):
            x = [row] + canvas(3, len(row))
            y = deepcopy(x)
            marks = [j for j, c in enumerate(row) if c]
            for a, b in zip(marks, marks[1:]):
                if row[a] == row[b]:
                    y[0][a:b] = [row[a]] * (b - a)
            return x, y

        self.learns(
            [example([2, 0, 0, 2, 0, 4, 0, 4]), example([1, 0, 3, 0, 0, 3, 0, 1, 0])],
            example([8, 0, 8, 0, 9, 0, 0, 9, 0, 2, 0, 2]),
        )

    def test_full_palette(self):
        def cycle(grid):
            return grid, [[(c + 1) % 10 for c in row] for row in grid]

        self.learns(
            [cycle([list(range(10)), list(reversed(range(10)))]), cycle([[8, 9, 4, 0, 3], [7, 6, 1, 5, 2]])],
            cycle([[0, 1, 3], [7, 8, 9]]),
        )
