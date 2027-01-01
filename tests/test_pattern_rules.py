"""Synthetic masks and mazes only. No benchmark examples or answer files."""

import unittest
from copy import deepcopy

from nodera.pattern_rules import proposals

COLORS = {".": 6, "x": 8, "y": 3, "s": 9, "m": 1, "u": 4}


def board(*lines, colors=COLORS):
    return [[colors[c] for c in line] for line in lines]


def rotate(grid):
    return [list(row) for row in reversed(list(zip(*grid, strict=True)))]


def detour(colors=COLORS):
    return (
        board(".x......", "........", "s..x....", "........", "...y....", colors=colors),
        board(".x......", "..sss...", "sssxssss", "..sss...", "...y....", colors=colors),
    )


def mirror(colors=COLORS):
    return (
        board("x.x....", ".x...xx", "x....x.", "......x", "..x...x", colors=colors),
        board("u.m....", ".u...um", "m....m.", "......m", "..m...u", colors=colors),
    )


class MaskRules(unittest.TestCase):
    def test_overlap_recolors_axis_and_singletons_and_transfers_to_new_shape(self):
        for colors in (COLORS, {".": 0, "x": 7, "m": 3, "u": 5, "y": 1}):
            train = mirror(colors)
            query = board("yy.", ".yy", "y..", "y..", colors=colors)
            answer = board("mu.", ".uu", "u..", "m..", colors=colors)
            self.assertEqual(proposals([train], query), [dict(rule="overlap_top_bottom", output=answer)])
            turned = tuple(map(rotate, train))
            self.assertEqual(
                proposals([turned], rotate(query)), [dict(rule="overlap_left_right", output=rotate(answer))]
            )

    def test_missing_class_or_inconsistent_recoloring_abstains(self):
        x, y = mirror()
        changed = deepcopy(y)
        changed[0][0] = COLORS["m"]
        self.assertEqual(proposals([(x, y), (x, changed)], x), [])
        solid = board("xx", "xx")
        self.assertEqual(proposals([(solid, board("mm", "mm"))], solid), [])
        self.assertEqual(proposals([(x, y)], board("..", "xy")), [])

    def test_diagonal_cannot_be_transferred_to_a_rectangle(self):
        x = board("x.x.", "x...", "x..x", "...x")
        y = board("m.m.", "u...", "m..u", "...m")
        predictions = proposals([(x, y)], x)
        self.assertEqual(predictions, [dict(rule="overlap_diagonal", output=y)])
        self.assertEqual(proposals([(x, y)], board("x..", ".xx")), [])


class TraceRules(unittest.TestCase):
    def test_different_edges_sizes_and_multiple_sources_preserve_blockers(self):
        for colors in (COLORS, {".": 0, "x": 4, "y": 7, "s": 1}):
            x, y = detour(colors)
            query = board(
                "........",
                "s..x....",
                "........",
                ".y......",
                "........",
                "s....y..",
                "........",
                colors=colors,
            )
            expected = board(
                "..sss...",
                "sssxssss",
                "..sss...",
                ".y......",
                "....sss.",
                "sssssyss",
                "....sss.",
                colors=colors,
            )
            for _ in range(4):
                results = proposals([(x, y)], query)
                self.assertEqual([p["output"] for p in results], [expected])
                x, y, query, expected = map(rotate, (x, y, query, expected))

    def test_nested_detours_split_to_new_lanes_and_rejoin_a_nearer_lane(self):
        query = board("..........", ".....x....", "s...x.....", ".....y....", "..........")
        expected = board("....sss...", "...ssxssss", "ssssx.....", "...ssyssss", "....sss...")
        self.assertEqual([p["output"] for p in proposals([detour()], query)], [expected])
        single = board("..........", ".....x....", "s...x.....", "..........", "..........")
        joined = board("....sss...", "...ssxs...", "ssssxsssss", "...sss....", "..........")
        self.assertEqual([p["output"] for p in proposals([detour()], single)], [joined])

    def test_dead_end_is_a_real_ambiguity_until_a_demo_disambiguates(self):
        query = board("......y..", ".........", "s...x....", ".....x...", "....y....")
        visited = board("......y..", "...sss...", "ssssxssss", "...ssx...", "....y....")
        through = board("......y..", "...sss...", "ssssxssss", ".....x...", "....y....")
        expected = [
            dict(rule="detour_left_visited", output=visited),
            dict(rule="detour_left_through", output=through),
        ]
        self.assertEqual(proposals([detour()], query), expected)
        for choice in expected:
            self.assertEqual(proposals([detour(), (query, choice["output"])], query), [choice])
        self.assertEqual(proposals([detour(), (query, visited), (query, through)], query), [])

    def test_blocked_shoulder_and_changed_source_interior(self):
        query = board(".x.....", "s.x....", ".......")
        expected = board(".x.....", "ssxssss", ".sss...")
        self.assertEqual([p["output"] for p in proposals([detour()], query)], [expected])
        self.assertEqual(proposals([detour()], board("....", "..s.", "...x")), [])

    def test_grid_limits_determinism_and_no_input_mutation(self):
        demo = detour()
        query = board(*[("s" if row % 6 == 0 else ".") + "..x.." * 5 + "..x." for row in range(30)])
        frozen = deepcopy((demo, query))
        result = proposals([demo], query)
        self.assertTrue(1 <= len(result) <= 3)
        self.assertEqual(proposals([demo], query), result)
        self.assertEqual((demo, query), frozen)
        self.assertEqual(proposals([demo], [[COLORS["s"]]])[0]["output"], [[COLORS["s"]]])
        for invalid in ([], [[]], [[0], [0, 1]], [[True]], [[10]], [[1] * 31]):
            self.assertEqual(proposals([demo], invalid), [])
        self.assertEqual(proposals([], query), [])
        self.assertEqual(proposals([(demo[0], demo[1][:-1])], query), [])


if __name__ == "__main__":
    unittest.main()
