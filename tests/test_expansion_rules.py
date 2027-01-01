"""Small original examples for the geometric operators, with no external data dependency."""

import unittest
from copy import deepcopy

from nodera.expansion_rules import proposals


def board(text):
    return [list(map(int, line)) for line in text.split()]


class ExpansionTests(unittest.TestCase):
    def check(self, name, src, dst, query, want):
        demos = [(board(src), board(dst))]
        g = board(query)
        frozen = deepcopy((demos, g))
        out = proposals(demos, g)
        self.assertEqual((demos, g), frozen)
        self.assertEqual(out, proposals(demos, g))
        self.assertIn(dict(rule="expand_" + name, output=board(want)), out)
        self.assertLessEqual(len(out), 3)
        self.assertEqual(len({tuple(map(tuple, p["output"])) for p in out}), len(out))

    def test_shear_and_separated_halves_on_new_rectangles(self):
        self.check("slant", "12 34 56", "9912 9349 5699", "123 456", "9123 4569")
        self.check("offset", "123 456", "1230 0000 0456", "71 45 39 62", "710 450 000 039 062")

    def test_self_mask_and_rotated_repetition(self):
        self.check("product", "757", "707050707", "1 3", "1 0 0 3")
        self.check("turns", "12 34", "4331 2142 2412 1334", "56 78", "8775 6586 6856 5778")

    def test_nested_frames_consume_patches_in_reading_order(self):
        self.check("frames", "1234 5678", "3344 3124 7568 7788", "31 72 45 89", "4455 4315 8729 8899")

    def test_corner_triangle_detects_orientation_and_infers_scale(self):
        self.check(
            "triangle",
            "2288 2888 8888 8888",
            "2222888 2828888 2288888 2888888 8888888 8888888",
            "333111 333331 333331 333333",
            "3111111 3313331 3331331 3333131 3333311 3333331",
        )

    def test_centered_repeated_motif_uses_distinct_inner_and_outer_colors(self):
        self.check(
            "wallpaper",
            "8888 8228 8288 8888",
            "000000 080808 009900 089808 000000 080808",
            "3388 3888 8888 8888",
            "000000 080808 009900 089808 000000 080808",
        )

    def test_lattice_stretches_and_merges_touching_runs(self):
        self.check(
            "lattice",
            "00000 01010 00000 03000 00000",
            "0000000 0111110 0111110 0000000 0330000 0330000 0000000",
            "55555 57525 55555 57555 55555",
            "5555555 5775225 5775225 5775555 5775555 5775555 5555555",
        )

    def test_quadrant_occupancy_controls_tile_dimensions(self):
        self.check("quadrants", "1111 1000 5570 6607", "75 57 76", "1120 0020 3370 4407", "73 47")

    def test_bounds_and_all_demonstrations_are_enforced(self):
        a = (board("12 34"), board("912 349"))
        b = (board("12 34"), board("812 348"))
        self.assertEqual(proposals([a, b], board("13 24")), [])
        self.assertEqual(proposals([a], [[1] * 30] * 30), [])
        for invalid in ([], [[]], [[1, 2], [3]], [[7] * 31], [[False]], [[11]]):
            self.assertEqual(proposals([a], invalid), [])
        self.assertEqual(proposals([], [[1]]), [])
        self.assertEqual(proposals([([[1]], [[1]])], [[1]]), [])


if __name__ == "__main__":
    unittest.main()
