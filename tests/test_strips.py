"""Invented line transformations and negative controls for the strip search."""

import unittest
from copy import deepcopy

from nodera.strips import proposals


def grid(text):
    return [list(map(int, line)) for line in text.split()]


class StripTests(unittest.TestCase):
    def first(self, examples, q, expected):
        demos = [(grid(x), grid(y)) for x, y in examples]
        query = grid(q)
        original = deepcopy((demos, query))
        result = proposals(demos, query)
        self.assertEqual(result[0]["output"], grid(expected))
        self.assertEqual(original, (demos, query))
        self.assertEqual(result, proposals(tuple(demos), tuple(map(tuple, query))))
        self.assertLessEqual(len(result), 3)
        self.assertEqual(len(result), len({str(item["output"]) for item in result}))
        return result[0]["rule"]

    def test_displacement_can_depend_on_the_block_size(self):
        name = self.first(
            [("001100000", "000011000"), ("033300000", "000033300")], "444400000000", "000044440000"
        )
        self.assertIn("step", name)

    def test_fixed_motion_with_blank_rows_and_changed_lengths(self):
        self.first(
            [("001100000 000000000", "000110000 000000000"), ("033300000", "003330000")],
            "444400000000 000000000000",
            "044440000000 000000000000",
        )

    def test_columns_move_independently_using_a_single_rule(self):
        name = self.first(
            [("10 13 03 03 00 00 00", "00 10 13 03 03 00 00"), ("08 08 08 08 00 00", "00 08 08 08 08 00")],
            "30 30 00 04 04 00",
            "00 30 30 00 04 04",
        )
        self.assertIn("columns/", name)

    def test_longest_filter_and_per_run_denoising(self):
        self.first([("001100010", "001100000"), ("004044400", "000044400")], "444000111111", "000000111111")
        self.first(
            [("001221100", "001111100"), ("040443330", "040333330")], "00535500002210", "00555500002220"
        )

    def test_landmark_works_on_either_side(self):
        self.first(
            [("001100050", "000001150"), ("040000330", "043300000")], "00555500000010", "00000000555510"
        )

    def test_length_table_and_stamp(self):
        self.first([("001100050", "002200040"), ("040000330", "040000220")], "005500000010", "002200000040")
        self.first(
            [("011100400", "011104440"), ("00777770000009000", "00777770000999990")],
            "000555000080",
            "000555000888",
        )

    def test_gap_fill_repeats_and_reverse(self):
        self.first(
            [("003030100", "003330100"), ("004040000", "004440000")],
            "440000044000333003",
            "444444444000333333",
        )
        self.first([("123000000", "123123123"), ("4400000", "4444444")], "69200000", "69269269")
        self.first([("00001230", "00003210"), ("073005", "050037")], "040797000", "079704000")

    def test_128_cells_are_allowed_only_for_single_rows(self):
        a = "00" + "4" * 30 + "00" + "2" * 91 + "800"
        self.assertEqual(len(a), 128)
        self.first([("00340", "04300"), ("165", "561")], a, a[::-1])
        for q in (grid("1" * 129), grid("1" * 31 + " " + "1" * 31), [[True]], [[0], [1, 0]], []):
            with self.assertRaises(ValueError):
                proposals([(grid("12"), grid("21"))], q)

    def test_conflicts_across_lines_do_not_fit(self):
        self.assertEqual(
            proposals([(grid("0130"), grid("0310")), (grid("0130"), grid("0013"))], grid("0110")), []
        )
        with self.assertRaises(ValueError):
            proposals([], grid("0"))
