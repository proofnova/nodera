import unittest
from unittest.mock import patch

from nodera import deliberate


class VoteTests(unittest.TestCase):
    def test_first_method_wins_ties_and_does_not_get_two_votes(self):
        choose = deliberate._choose
        self.assertEqual(choose(dict(a=None, b=[[1]], c=[[2]])), ([[1]], ["b"]))
        self.assertEqual(choose(dict(a=[[2]], b=[[1]], c=[[1]])), ([[1]], ["b", "c"]))
        self.assertEqual(choose(dict(a=None)), (None, []))

    def test_single_mode_can_disagree_with_an_earlier_answer(self):
        with patch.object(deliberate, "_ask", return_value=([[1]], [[1]], dict(a=[[4]], b=[[4]], c=[[1]]))):
            result = deliberate.review([([[1]], [[2]])], [[3]])
            self.assertTrue(result["changed"])
            self.assertFalse(result["graded"])
            self.assertEqual(result["review"], [[4]])
            self.assertEqual(result["supporting_methods"], ["a", "b"])

    def test_long_lines_never_claim_a_win_over_a_missing_comparator(self):
        src = [[0, 2, 2] + [0] * 39]
        dst = [[0, 0, 2, 2] + [0] * 38]
        with patch.object(deliberate.explore, "predict", side_effect=AssertionError):
            entry = deliberate.predict([(src, dst)], [src])[0]
            self.assertEqual(entry, dict(previous=None, fallback=None, review=dst))
        with self.assertRaises(ValueError):
            deliberate.review([], src)

    def test_answer_and_inputs_are_independent(self):
        src = [[0, 1, 1, 0, 0, 0]]
        dst = [[0, 0, 1, 1, 0, 0]]
        result = deliberate.review([(src, dst)], src)
        self.assertEqual(result["review"], dst)
        self.assertEqual(src, [[0, 1, 1, 0, 0, 0]])
        self.assertIn("strips", result["supporting_methods"])
