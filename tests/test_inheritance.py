"""Invented exercises for transferring a program between agents."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from nodera import inheritance as library


def wall(detached, offset=0):
    grid = [[0] * 13 for _ in range(9)]
    grid[5] = [2] * (4 + offset) + [0] * 3 + [2] * (6 - offset)
    for i in (1, 2):
        k = i + detached
        grid[5 - k][3 + offset + k] = 2
    expected = [[0] * 13 for _ in range(9)]
    expected[5] = grid[5][:] if detached else [2] * 13
    return grid, expected


class InheritanceTests(unittest.TestCase):
    def test_repair_requires_two_contacts_starting_at_the_hinge(self):
        for detach in (True, False):
            for offset in (0, 1, 2):
                grid, answer = wall(detach, offset)
                before = deepcopy(grid)
                self.assertEqual(library.doors(grid), answer)
                self.assertEqual(before, grid)

                def transpose(g):
                    return list(map(list, zip(*g, strict=True)))

                self.assertEqual(library.doors(transpose(grid)), transpose(answer))

    def test_example_gate_keeps_own_inputs_and_rejects_partial_matches(self):
        def broken(g):
            g[0][0] = 99
            raise ValueError

        def partial(g):
            return [[3]]

        def mapping(g):
            return [[g[0][0] + 2]]

        with patch.object(library, "RULES", dict(broken=broken, partial=partial, correct=mapping)):
            old = (None, [dict(proposals=[dict(output=[[4]], rule="old", voters=["cells"])])])
            with patch.object(library.generalization, "predict", return_value=old):
                _, r = library.predict([([[1]], [[3]]), ([[2]], [[4]])], [[[3]]])
                self.assertEqual(r["attempts"], dict(error=1, wrong=1, matched=1, query_grid=1))
                self.assertEqual([p["rule"] for p in r["proposals"][0]], ["correct", "old"])
                self.assertEqual(r["proposals"][0][0]["output"], [[5]])

    def test_fresh_answer_with_repair_and_deduplication(self):
        pairs = [wall(0), wall(1), wall(0, 2)]
        grid, target = wall(1, 1)
        items = library.proposals(pairs, grid)
        self.assertEqual(items[0], dict(rule="repair/hinge", output=target))
        self.assertEqual(len({library._grid(x["output"]) for x in items}), len(items))
        self.assertEqual(len(library.RULES), 43)
        with self.assertRaises(ValueError):
            library.proposals([], grid)
