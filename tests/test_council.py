"""Synthetic checks of strict majority protection and the registered gates."""

import unittest
from fractions import Fraction
from itertools import permutations

from nodera.council import choose, criteria

A, B, C, PROGRAM = (((n,),) for n in range(4))


class CouncilTests(unittest.TestCase):
    def test_majority_preserves_each_dissenting_response(self):
        people = (B, A, A, C, A)
        decision = choose(PROGRAM, people)
        self.assertEqual((decision.plurality, decision.group, decision.votes), (A, A, 3))
        self.assertEqual(decision.action, "protected")
        self.assertEqual(decision.personal, people)
        self.assertEqual(choose(A, people), decision)

    def test_exact_half_and_lower_pluralities_cannot_block_a_proposal(self):
        for people in ((A, A, B, C), (A, A, B, B, C), (B, C), (B, A, C)):
            for order in set(permutations(people)):
                decision = choose(PROGRAM, order)
                self.assertEqual(decision.action, "override")
                self.assertEqual(decision.group, PROGRAM)
                self.assertEqual(decision.personal, (PROGRAM,) * len(order))

    def test_abstention_keeps_people_and_tied_plurality_uses_lexical_order(self):
        for order in set(permutations((B, A, A, B))):
            decision = choose(None, order)
            self.assertEqual(decision.action, "abstained")
            self.assertEqual((decision.plurality, decision.group, decision.personal), (A, A, order))
        self.assertEqual(choose(None, (C, C, A)).action, "abstained")
        self.assertEqual(choose(PROGRAM, [B]).personal, (B,))

    def test_shape_and_every_cell_matter_and_results_are_immutable(self):
        horizontal = [[1, 2]]
        vertical = [[1], [2]]
        different = [[1, 3]]
        decision = choose([[9]], [horizontal, vertical, different])
        self.assertEqual(decision.action, "override")
        self.assertEqual(decision.votes, 1)
        horizontal[0][0] = 9
        self.assertEqual(decision.plurality, ((1,), (2,)))
        for invalid in ([], [[]], [[0], [1, 2]], [[True]], [[10]], ""):
            with self.assertRaises(ValueError):
                choose(invalid, [A, A])
            with self.assertRaises(ValueError):
                choose(None, [invalid])
        with self.assertRaises(ValueError):
            choose(PROGRAM, [])

    def test_personal_and_group_criteria_have_distinct_loss_boundaries(self):
        args = dict(
            personal_gain=Fraction(1, 10**15),
            personal_losses=2,
            original_losses=3,
            plurality_gain=1,
            plurality_losses=2,
            original_plurality_losses=2,
        )
        self.assertEqual(criteria(**args), dict(personal_met=True, plurality_met=True))
        for change in (dict(personal_gain=0), dict(personal_losses=3)):
            self.assertEqual(criteria(**(args | change)), dict(personal_met=False, plurality_met=True))
        for change in (dict(plurality_gain=0), dict(plurality_losses=3)):
            self.assertEqual(criteria(**(args | change)), dict(personal_met=True, plurality_met=False))


if __name__ == "__main__":
    unittest.main()
