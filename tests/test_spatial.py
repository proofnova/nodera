"""Synthetic examples only, independent of the archived task files."""

import unittest

from nodera import induction, synthesis


class SpatialTests(unittest.TestCase):
    def test_new_colours_use_the_same_panel_truth_table(self):
        demos = [
            ([[1, 0, 0, 1, 5, 0, 0, 2, 2]], [[7, 0, 7, 0]]),
            ([[3, 3, 0, 0, 5, 0, 4, 0, 4]], [[7, 0, 0, 7]]),
        ]
        query = [[0, 8, 8, 0, 5, 9, 9, 0, 0]]
        base, candidates = synthesis.compare(demos, query)
        self.assertFalse(base)
        self.assertEqual(candidates, [dict(rule="panels_horizontal", output=[[7, 0, 7, 0]])])
        self.assertIsNone(synthesis._panels([[1, 4, 0], [1, 2, 0]], True))

    def test_border_connectivity_and_stamps(self):
        grid = [[0, 1, 0], [1, 0, 1], [0, 1, 0]]
        mask = synthesis._regions(grid)
        self.assertEqual(mask[0][0], (0, True))
        self.assertEqual(mask[1][1], (0, False))
        self.assertEqual(synthesis._stamps([[0, 2]], False), [[(0,), (0,), (0,), (2,)]])
        self.assertIsNone(synthesis._stamps([[0] * 6], True))
        self.assertEqual(synthesis._connect([[1, 0, 2, 0, 1]], "xy"), [[(1,), (1,), (2,), (1,), (1,)]])

    def test_preserve_order_and_abstain_on_contradictions(self):
        examples = [([[1, 2]], [[2, 1]])]
        q = [[2, 2, 1]]
        self.assertEqual(synthesis.proposals(examples, q), induction.proposals(examples, q))
        self.assertEqual(synthesis.proposals(examples + [([[1, 2]], [[1, 2]])], q), [])
        with self.assertRaises(ValueError):
            synthesis.proposals(examples, [[False]])
