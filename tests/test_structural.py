"""Invented grids for the structural program search. No benchmark labels."""

import unittest
from copy import deepcopy
from random import Random

from nodera.structural import proposals


def grid(text):
    return [list(map(int, line)) for line in text.split()]


class StructuralTests(unittest.TestCase):
    def first(self, rows, query, expected):
        examples = [(grid(a), grid(b)) for a, b in rows]
        candidate = grid(query)
        original = deepcopy((examples, candidate))
        predictions = proposals(examples, candidate)
        self.assertEqual(predictions[0]["output"], grid(expected))
        self.assertEqual((examples, candidate), original)
        self.assertLessEqual(len(predictions), 3)
        self.assertEqual(predictions, proposals(tuple(examples), tuple(map(tuple, candidate))))
        return predictions[0]["rule"]

    def test_largest_component_changes_even_when_size_and_colour_are_new(self):
        self.first([("110220333", "110220777"), ("550444405", "550777705")], "99222088888", "99222077777")

    def test_remove_frame_then_transpose(self):
        name = self.first(
            [("000000 011110 012310 014510 011110 000000", "24 35"), ("66666 61236 65436 66666", "15 24 33")],
            "9999 9129 9349 9569 9999",
            "135 246",
        )
        self.assertIn("inside", name)

    def test_repair_symmetric_orbit_with_new_colours(self):
        name = self.first([("1201 1201", "1221 1221"), ("5605 4704", "5665 4774")], "9309 6106", "9339 6116")
        self.assertIn("restore", name)
        result = proposals([(grid("1201"), grid("1221"))], grid("9009"))
        self.assertFalse(any(x["rule"].startswith("restore") for x in result))

    def test_stencil_uses_a_second_coordinate_system(self):
        self.first(
            [("12 00", "1212 0000 0000 0000"), ("03 10", "0003 0010 0300 1000")],
            "10 45",
            "1000 4500 1010 4545",
        )

    def test_variable_panel_widths_and_colours(self):
        self.first(
            [("11933 11933 99999 44922 44922", "13 42"), ("444855 444855 888888 112866 111866", "45 16")],
            "333771 333771 777777 555772 555772",
            "31 52",
        )

    def test_fill_between_aligned_endpoints(self):
        name = self.first(
            [("1001 0000 2002 0000", "1331 0000 2332 0000")],
            "20002 00000 10001 00000",
            "23332 00000 13331 00000",
        )
        self.assertIn("between", name)

    def test_incompatible_examples_have_no_common_program(self):
        for a, b, c in [("01 11", "12 34", "12 33"), ("11", "10", "01"), ("333", "3", "0")]:
            self.assertEqual(proposals([(grid(a), grid(b)), (grid(a), grid(c))], grid(a)), [])

    def test_rectangular_and_fragmented_inputs_remain_bounded(self):
        random = Random(6507)

        def sample(h, w):
            return [[random.randrange(10) for _ in range(w)] for _ in range(h)]

        query = sample(30, 30)
        for examples in (
            [(sample(1, 2), sample(2, 1)), (sample(3, 4), sample(5, 6))],
            [(sample(30, 30), sample(30, 30))],
            [(grid("0"), grid("0"))],
        ):
            results = proposals(examples, query)
            self.assertLessEqual(len(results), 3)
            self.assertEqual(len(set(str(x["output"]) for x in results)), len(results))
            for item in results:
                self.assertTrue(1 <= len(item["output"]) <= 30)
                self.assertTrue(
                    all(
                        1 <= len(row) <= 30 and all(value in range(10) for value in row)
                        for row in item["output"]
                    )
                )

    def test_rejects_invalid_samples(self):
        for invalid in ([], [(grid("1"), grid("0"))] * 11, [(grid("0"),)], [([[True]], [[1]])]):
            with self.assertRaises(ValueError):
                proposals(invalid, [[0]])
