"""Synthetic, palette-independent border and panel puzzles."""

import unittest
from copy import deepcopy
from random import Random

from nodera.reduction_rules import proposals


def grid(*rows):
    return [[int(v) for v in row] for row in rows]


def transpose(board):
    return [list(row) for row in zip(*board, strict=True)]


class ReductionTests(unittest.TestCase):
    def check(self, name, example, output, query, result):
        demos = [(example, output)]
        original = deepcopy((demos, query))
        first = proposals(demos, query)
        self.assertIn(dict(rule=name, output=result), first)
        self.assertEqual(first, proposals(demos, query))
        self.assertEqual((demos, query), original)
        spoiled = deepcopy(output)
        spoiled[-1][-1] = (spoiled[-1][-1] + 1) % 10
        self.assertEqual(proposals([*demos, (example, spoiled)], query), [])

    def test_one_and_two_axis_rolls(self):
        self.check(
            "header_shift_rows",
            grid("412", "934", "456"),
            grid("56", "12", "34"),
            grid("8112", "8234", "8426", "5771"),
            grid("234", "426", "771", "112"),
        )
        self.check(
            "header_shift_both",
            grid("0565", "5123", "6456", "5789"),
            grid("978", "312", "645"),
            grid("73313", "31122", "32233", "13344"),
            grid("3322", "4433", "2211"),
        )
        self.assertEqual(
            proposals([(grid("412", "934", "456"), grid("56", "12", "34"))], grid("111", "222", "333")), []
        )

    def test_slices_follow_the_split_axis(self):
        # Join three panels with one divider apiece, with no shared palette assumptions.
        source = grid("11192229333", "44495559666")
        expected = grid("123", "456")
        query = grid("121283434", "565687878")
        target = grid("1234", "5678")
        self.check("panel_slices", source, expected, query, target)
        self.check("panel_slices", source, expected, transpose(query), transpose(target))

    def test_stack_drops_empty_margins_without_horizontal_recentering(self):
        self.check(
            "panel_stack",
            grid("0049000", "0009050", "0009000"),
            grid("000", "050", "004"),
            grid("77787778777", "27787778774", "27787378777", "77787778777"),
            grid("774", "737", "277", "277"),
        )

    def test_largest_component_preserves_earlier_tiles(self):
        self.check(
            "panel_assembly",
            grid("110090000", "000092200", "000090000", "000092000"),
            grid("1100", "2200", "0000", "0000"),
            grid("7778767", "7178767", "7178777"),
            grid("677", "617", "717"),
        )

    def test_stencil_count_and_swatches(self):
        example = grid("0000900000944955", "0110902020944955", "0000900000944955")
        query = grid("7777877777778111800", "7227874747478111800", "7277877777778111800")
        self.check("stencil_count", example, grid("44544"), query, grid("11011011", "10010010"))
        self.check(
            "stencil_count",
            example,
            grid("44544"),
            transpose(query),
            grid("11", "10", "00", "11", "10", "00", "11", "10"),
        )

    def test_inventory_reorients_tall_objects_and_centres_short_ones(self):
        self.check(
            "axis_inventory",
            grid("0111111", "9000000", "9022200", "9000000", "9003000", "9000000"),
            grid("222", "030"),
            grid("0999999", "8000000", "8010050", "8020000", "8030000", "8000000"),
            grid("123", "050"),
        )

    def test_small_and_malformed_grids_and_replay_limit(self):
        for value in ([], None, [[10]], [[1], [2, 3]], [[False]], [[0] * 31]):
            self.assertEqual(proposals([([[1]], [[1]])], value), [])
            self.assertEqual(proposals([(value, [[1]])], [[1]]), [])
        rng = Random(9)
        for h, w in ((1, 1), (1, 30), (30, 1), (8, 9), (30, 30)):
            for _ in range(12):
                scene = [[rng.randrange(3) for _ in range(w)] for _ in range(h)]
                result = proposals([(scene, scene)], scene)
                self.assertLessEqual(len(result), 3)
                self.assertEqual(len(result), len({str(row["output"]) for row in result}))
