"""Synthetic rectangular motifs, arbitrary palettes, complete replay and safe abstention."""

import unittest
from copy import deepcopy
from random import Random

from nodera.tile_rules import proposals


def shadow_target(grid, background, marker, shift, copies):
    h, w = len(grid), len(grid[0])
    dy, dx = shift

    def paint(y, x):
        if grid[y % h][x % w] != background:
            return grid[y % h][x % w]
        if grid[(y - dy) % h][(x - dx) % w] != background:
            return marker
        return background

    return [[paint(y, x) for x in range(copies[1] * w)] for y in range(copies[0] * h)]


def border_target(grid, background):
    """Construct the expected picture by reading a tile at each output pixel."""
    h, w = len(grid), len(grid[0])

    def pixel(y, x):
        ty, iy = divmod(y, h)
        tx, ix = divmod(x, w)
        r, c = ty - 1, tx - 1
        if 0 <= r < h and 0 <= c < w:
            return grid[r][c]
        adjacent = [(r + dy, c + dx) for dy, dx in ((0, 1), (1, 0), (-1, 0), (0, -1))]
        if any(0 <= a < h and 0 <= b < w and grid[a][b] != background for a, b in adjacent):
            return grid[iy][ix]
        return background

    return [[pixel(y, x) for x in range(w * (w + 2))] for y in range(h * (h + 2))]


class TileRuleTests(unittest.TestCase):
    def test_infer_direction_colour_and_non_square_repeat_without_overwriting(self):
        examples = [
            [[9, 9, 9, 9], [9, 6, 9, 9], [9, 9, 1, 9]],
            [[9, 9, 8], [9, 9, 9], [9, 6, 9], [9, 9, 9]],
        ]
        query = [[7, 9, 9, 9], [9, 3, 9, 9], [9, 9, 9, 9]]
        for shift in [(-1, -1), (1, 1), (0, -1), (-1, 0), (1, -1)]:
            with self.subTest(shift=shift):
                marker = 4
                copies = (2, 3)
                demos = [(g, shadow_target(g, 9, marker, shift, copies)) for g in examples]
                before = deepcopy((demos, query))
                result = proposals(demos, query)
                self.assertEqual(
                    result, [dict(rule="tiled_shadow", output=shadow_target(query, 9, marker, shift, copies))]
                )
                self.assertEqual((demos, query), before)
                self.assertEqual(proposals(demos, query), result)
                self.assertIsNot(result[0]["output"][0], result[0]["output"][len(query)])

    def test_ambiguous_wrap_deduplicates_predictions(self):
        source = [[1, 1, 1, 8], [1, 1, 1, 1]]
        demo = (source, shadow_target(source, 1, 7, (1, 0), (3, 1)))
        self.assertEqual(len(proposals([demo], source)), 1)
        query = [[1, 1, 1], [1, 3, 1], [1, 1, 1], [1, 1, 1]]
        results = proposals([demo], query)
        self.assertEqual(len(results), 2)
        self.assertCountEqual(
            [r["output"] for r in results], [shadow_target(query, 1, 7, (d, 0), (3, 1)) for d in (-1, 1)]
        )

    def test_strict_replay_includes_every_copy_and_all_examples(self):
        source = [[2, 4, 2], [2, 2, 7], [2, 2, 2], [2, 2, 2]]
        output = shadow_target(source, 2, 6, (1, 1), (2, 4))
        broken = deepcopy(output)
        broken[-1][-1] = 5
        self.assertEqual(proposals([(source, output), (source, broken)], source), [])
        self.assertEqual(
            proposals([(source, output), (source, shadow_target(source, 2, 6, (0, 1), (2, 4)))], source), []
        )
        self.assertEqual(proposals([(source, output)], [[2] * 8]), [])

    def test_corner_stamps_both_edges_and_retains_motif_colours(self):
        grids = [[[6, 9, 9, 1], [3, 9, 9, 9]], [[9, 4], [9, 9], [7, 9], [9, 1]]]
        demos = [(g, border_target(g, 9)) for g in grids]
        for query in ([[2, 9], [7, 8]], [[1, 9, 4, 8]], [[3], [7], [9]], [[2]], [[9] * 4 for _ in range(4)]):
            with self.subTest(query=query):
                output = border_target(query, 9)
                self.assertEqual(proposals(demos, query), [dict(rule="border_motifs", output=output)])
        self.assertEqual(proposals(demos, [[1] * 5]), [])
        self.assertEqual(proposals(demos, [[1] for _ in range(5)]), [])
        demos[1][1][-1][-1] = 8
        self.assertEqual(proposals(demos, grids[0]), [])

    def test_no_unjustified_marker_and_no_invalid_grid(self):
        source = [[4, 4, 4], [4, 4, 4]]
        self.assertEqual(proposals([], source), [])
        self.assertEqual(proposals([(source, border_target(source, 4))], source), [])
        self.assertEqual(proposals([(source, source * 2)], source), [])
        for bad in ([], [[]], [[0], [1, 2]], [[False]], [[10]], [[0] * 31], [[0]] * 31):
            self.assertEqual(proposals([(bad, source)], source), [])
            self.assertEqual(proposals([(source, bad)], source), [])
            self.assertEqual(proposals([(source, source)], bad), [])

    def test_bound_and_determinism_across_whole_size_range(self):
        rng = Random(814)
        example = [[0, 1, 0, 0], [2, 0, 3, 0]]
        demos = [(example, border_target(example, 0))]
        for height in range(1, 31):
            for width in range(1, 31):
                query = [[rng.randrange(10) for _ in range(width)] for _ in range(height)]
                result = proposals(demos, query)
                self.assertEqual(result, proposals(demos, query))
                self.assertLessEqual(len(result), 3)
                for item in result:
                    self.assertTrue(1 <= len(item["output"]) <= 30)
                    self.assertTrue(1 <= len(item["output"][0]) <= 30)
