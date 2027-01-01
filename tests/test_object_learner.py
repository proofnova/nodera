"""Handmade grids exercising object hypotheses on previously unseen shapes."""

import unittest

from nodera.object_learner import proposals


def _grid(*rows):
    return [list(map(int, row)) for row in rows]


class ObjectLearnerTests(unittest.TestCase):
    def expect(self, demos, query, expected):
        results = proposals(demos, query)
        self.assertLessEqual(len(results), 3)
        self.assertTrue(all(r["rule"].startswith("objects/") for r in results))
        grids = [r["output"] for r in results]
        self.assertEqual(len(grids), len({tuple(map(tuple, g)) for g in grids}))
        self.assertIn(expected, grids)

    def test_extract_largest_clump(self):
        self.expect(
            [
                (_grid("1100030", "1000030", "1110000"), _grid("110", "100", "111")),
                (_grid("4000022", "0000022", "0000002"), _grid("22", "22", "02")),
            ],
            _grid("0006000", "0006000", "0666008"),
            _grid("006", "006", "666"),
        )

    def test_extract_inside_a_frame(self):
        self.expect(
            [
                (_grid("000000", "077770", "071270", "070170", "077770", "000000"), _grid("12", "01")),
                (_grid("000000", "033333", "034503", "033333", "000000"), _grid("450")),
            ],
            _grid("0000000", "0222220", "0219020", "0238020", "0222220", "0000000"),
            _grid("190", "380"),
        )

    def test_enclosed_regions_exclude_open_pocket(self):
        self.expect(
            [
                (
                    _grid("0000000", "0222020", "0202020", "0222020", "0000000"),
                    _grid("0000000", "0222020", "0262020", "0222020", "0000000"),
                ),
                (
                    _grid("555500", "500500", "555500", "000000", "500500", "555500"),
                    _grid("555500", "566500", "555500", "000000", "500500", "555500"),
                ),
            ],
            _grid("0000000", "3333300", "3000300", "3333300", "0033300", "0030000", "0033300"),
            _grid("0000000", "3333300", "3666300", "3333300", "0033300", "0030000", "0033300"),
        )

    def test_remove_isolated_dust(self):
        self.expect(
            [
                (_grid("0300400", "0000044", "6600000"), _grid("0000000", "0000044", "6600000")),
                (_grid("0002200", "3000003", "0000044"), _grid("0002200", "0000000", "0000044")),
            ],
            _grid("0400088", "0000008", "1110000", "0000700"),
            _grid("0000088", "0000008", "1110000", "0000000"),
        )

    def test_rank_recoloring(self):
        self.expect(
            [
                (_grid("1100010", "0000000", "1110000"), _grid("5500020", "0000000", "8880000")),
                (_grid("3000033", "0000033", "3330000"), _grid("2000088", "0000088", "5550000")),
            ],
            _grid("4400044", "4400000", "0000000", "4444400"),
            _grid("5500022", "5500000", "0000000", "8888800"),
        )

    def test_count_components(self):
        self.expect(
            [
                (_grid("000000", "110001", "100000"), _grid("77")),
                (_grid("2200002", "0000000", "0200022"), _grid("7777")),
            ],
            _grid("3000300", "3000000", "0000033"),
            _grid("777"),
        )

    def test_slide_objects_down(self):
        self.expect(
            [
                (_grid("10002", "10000", "00000", "00000"), _grid("00000", "00000", "10000", "10002")),
                (
                    _grid("000000", "033000", "000005", "000005", "000000"),
                    _grid("000000", "000000", "000000", "000005", "033005"),
                ),
            ],
            _grid("880000", "080001", "000000", "000000", "000000"),
            _grid("000000", "000000", "000000", "880000", "080001"),
        )

    def test_reflect_each_object_in_its_own_box(self):
        self.expect(
            [
                (
                    _grid("000000", "011003", "010003", "000000"),
                    _grid("000000", "011003", "001003", "000000"),
                ),
                (
                    _grid("000000", "440002", "400002", "440000"),
                    _grid("000000", "440002", "040002", "440000"),
                ),
            ],
            _grid("000000", "555000", "005000", "000000"),
            _grid("000000", "555000", "500000", "000000"),
        )

    def test_empty_and_conflicting_demos(self):
        g = _grid("010", "000", "222")
        self.assertEqual(proposals([], g), [])
        self.assertEqual(proposals([(g, _grid("33")), (g, _grid("44"))], g), [])
        self.assertEqual(proposals([(g, g)], g), [])
