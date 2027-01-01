"""Synthetic learning checks. None of the query images occur in training."""

import unittest
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_spec = spec_from_file_location("motif_learner", Path(__file__).parents[1] / "nodera" / "motif_learner.py")
_module = module_from_spec(_spec)
_spec.loader.exec_module(_module)
proposals = _module.proposals


def cover(image, y, x, h, w, color):
    src = deepcopy(image)
    for i in range(y, y + h):
        src[i][x : x + w] = [color] * w
    return src


def tile(h, w, seed):
    return [[seed[y % len(seed)][x % len(seed[0])] for x in range(w)] for y in range(h)]


class TestMotifLearner(unittest.TestCase):
    def learn(self, demos, pair):
        query, expected = pair
        original = deepcopy((demos, query))
        answers = proposals(demos, query)
        self.assertEqual((demos, query), original)
        self.assertEqual(answers, proposals(demos, query))
        self.assertLessEqual(len(answers), 3)
        grids = [ans["output"] for ans in answers]
        self.assertEqual(len(grids), len(set(map(str, grids))))
        self.assertTrue(all(ans["rule"].startswith("motifs/") for ans in answers))
        self.assertIn(expected, grids)

    def test_repeat_hole(self):
        def pair(h, w, y, x, seed):
            target = tile(h, w, seed)
            return cover(target, y, x, 4, 4, 0), target

        self.learn(
            [pair(9, 10, 0, 1, [[1, 2, 3], [3, 2, 2]]), pair(8, 12, 4, 8, [[4, 1], [4, 2], [3, 1]])],
            pair(11, 12, 2, 4, [[1, 2, 3], [5, 6, 7], [8, 7, 2]]),
        )

    def test_extract_variable_occluder(self):
        def pair(y, x, h, w, color):
            target = tile(12, 13, [[1, 2, 3, 4], [5, 4, 3, 1], [1, 3, 2, 5]])
            return cover(target, y, x, h, w, color), [r[x : x + w] for r in target[y : y + h]]

        self.learn([pair(0, 1, 3, 5, 9), pair(2, 4, 5, 3, 7)], pair(7, 3, 4, 4, 8))

    def test_oblique_extrapolation(self):
        def pair(h, w, seq):
            dst = [[seq[(i - 2 * j) % len(seq)] for j in range(w * 2)] for i in range(h)]
            return [row[:w] for row in dst], dst

        self.learn(
            [pair(7, 3, [1, 5, 7, 2, 8]), pair(8, 4, [5, 2, 3, 1, 4, 6, 7])], pair(6, 3, [1, 2, 3, 4, 5])
        )

    def test_symmetry(self):
        def pair(h, w, offset):
            src = [[(i * i + 3 * j + offset * i * j) % 8 + 1 for j in range(w)] for i in range(h)]
            dst = [r + r[::-1] for r in src]
            return cover(dst, 1, 1, h - 2, w - 1, 0), dst

        self.learn([pair(6, 4, 2), pair(7, 3, 1)], pair(8, 5, 3))

    def test_mirrored_expansion(self):
        def pair(grid):
            rows = [r + r[::-1] for r in grid]
            return grid, rows + rows[::-1]

        self.learn([pair([[1, 2], [3, 4]]), pair([[2, 5], [4, 7], [3, 1]])], pair([[1, 2, 3], [5, 4, 8]]))

    def test_pin_registration(self):
        def pair(y, x, body, pin):
            src = [[0] * 15 for _ in range(10)]
            motif = [(0, 0, pin), (0, 1, body), (0, 2, body), (1, 1, body), (2, 1, body)]
            for i, j, v in motif:
                src[1 + i][1 + j] = v
            src[y][x] = pin
            src[y + 1][x - 1] = body
            dst = deepcopy(src)
            for i, j, v in motif:
                dst[y + j][x - i] = v
            return src, dst

        self.learn([pair(2, 10, 1, 3), pair(4, 12, 8, 5)], pair(6, 9, 2, 6))

    def test_scaled_recolored_stamps(self):
        def pair(y, x, tone, k):
            src = [[0] * 17 for _ in range(12)]
            seed = [(0, 0), (0, 1), (1, 1), (2, 0), (2, 1), (2, 2)]
            for i, j in seed:
                src[1 + i][1 + j] = 2
            src = cover(src, y, x, k, k, tone)
            dst = deepcopy(src)
            for i, j in seed:
                dst = cover(dst, y + k * (i - 1), x + k * (j - 1), k, k, tone)
            return src, dst

        self.learn([pair(3, 10, 5, 2), pair(7, 11, 4, 1)], pair(6, 9, 6, 3))

    def test_merge_complementary_shapes(self):
        def pair(missing):
            target = [[0] * 14 for _ in range(6)]
            for col, c in [(1, 3), (9, 4)]:
                target = cover(target, 1, col, 4, 4, c)
            src = deepcopy(target)
            for (y, x), col in zip(missing, [1, 9]):
                src[1 + y][col + x] = 0
            return src, target

        self.learn([pair([(0, 1), (3, 2)]), pair([(2, 1), (1, 1)])], pair([(0, 2), (2, 2)]))

    def test_contradictory_demos(self):
        a = [[1, 2, 0], [1, 2, 1]]
        self.assertEqual(
            proposals([(a, [[1, 2, 1], [1, 2, 1]]), (a, [[1, 2, 2], [1, 2, 1]])], [[2, 3, 0], [2, 3, 2]]), []
        )
        self.assertEqual(proposals([], a), [])
        self.assertEqual(proposals([(a, a)], a), [])
