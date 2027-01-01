"""Synthetic checks for same-size grid rules. No benchmark solutions or identifiers."""

import copy
import unittest
from itertools import product
from random import Random

from nodera import scene_rules as scene


def grid(text):
    return [list(map(int, row)) for row in text.split()]


class SceneRuleTests(unittest.TestCase):
    def assert_transfer(self, rule, source, target, query, answer):
        examples = [(grid(source), grid(target))]
        proposals = scene.proposals(examples, grid(query))
        self.assertIn(dict(rule=rule, output=grid(answer)), proposals)
        # A single conflicting cell in an additional demonstration must veto the proposal.
        conflict = grid(target)
        conflict[0][0] = (conflict[0][0] + 1) % 10
        self.assertEqual(scene.proposals(examples + [(grid(source), conflict)], grid(query)), [])

    def test_vectors_preserve_a_middle_and_work_in_either_orientation(self):
        self.assert_transfer("reverse_halves", "18439", "81493", "1 2 3 4 5 6", "3 2 1 6 5 4")

    def test_marker_quadrant_ignores_distractors(self):
        self.assert_transfer(
            "marker_quadrant", "6876 6666 6663 6666", "6666 6666 6633 6633", "635666 666666", "333666 666666"
        )

    def test_shrinking_diagonals_and_blank_edges(self):
        self.assert_transfer(
            "shrinking_diagonals",
            "46464 00000 00000",
            "46464 06460 00400",
            "44646 00000 00000",
            "44646 06640 00400",
        )
        self.assert_transfer(
            "shrinking_diagonals",
            "46464 00000 00000",
            "46464 06460 00400",
            "446400 000000 000000",
            "446400 066000 000000",
        )

    def test_shortest_span_ties_and_zero_gap(self):
        self.assert_transfer(
            "join_shortest_span", "80008 08080", "80008 08880", "080080 800008 800800", "088880 800008 888800"
        )
        self.assert_transfer(
            "join_shortest_span", "80008 08080", "80008 08880", "880000 800008", "880000 800008"
        )

    def test_stagger_learns_offset_from_nonempty_rows(self):
        self.assert_transfer(
            "stagger_rows",
            "12000 21000 12000",
            "12000 00210 12000",
            "000000 012000 021000 012000",
            "000000 012000 000210 012000",
        )

    def test_direct_neighbors_transfer_color_and_remove_isolated_markers(self):
        self.assert_transfer(
            "component_markers",
            "44000 03000 00046",
            "33000 00000 00060",
            "940040 040040 000020 800000",
            "090020 090020 000000 000000",
        )

    def test_common_panel_inventory(self):
        self.assert_transfer(
            "complete_panel_inventory",
            "12043 30001 00000 01032 23010",
            "12043 34021 00000 41032 23014",
            "31021 02040 00000 21043 34012",
            "31021 42043 00000 21043 34012",
        )

    def test_color_key_fills_an_enclosure_only(self):
        self.assert_transfer(
            "fill_by_legend",
            "33300435 30300986 33300000",
            "33300435 38300986 33300000",
            "444400435 400400986 444400000",
            "444400435 499400986 444400000",
        )

    def test_one_hop_keys_are_read_before_the_frames_are_changed(self):
        self.assert_transfer(
            "linked_frames",
            "111000222 121555212 111000222",
            "111000222 111555222 111000222",
            "3330000444 3435555434 3330000444",
            "3330000444 3335555444 3330000444",
        )

    def test_validation_no_mutation_and_no_duplicate_results(self):
        for cases in ([], [None], [([[0]], [[0, 1]])], [([[0]], [[True]])], [([[0]], [[0]])]):
            self.assertEqual(scene.proposals(cases, [[0]]), [])
        self.assertEqual(scene.proposals([([[1]], [[2]])], [[1, 2], [3]]), [])
        rng = Random(31)
        for h, w in product(range(1, 8), repeat=2):
            a, b, q = [[[rng.randrange(4) for _ in range(w)] for _ in range(h)] for _ in range(3)]
            snapshot = copy.deepcopy((a, b, q))
            answers = scene.proposals([(a, b)], q)
            self.assertEqual(snapshot, (a, b, q))
            self.assertLessEqual(len(answers), 3)
            self.assertEqual(len(answers), len({str(p["output"]) for p in answers}))
            for item in answers:
                self.assertEqual([len(r) for r in item["output"]], [w] * h)
