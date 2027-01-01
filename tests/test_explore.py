import unittest
from unittest.mock import patch

from nodera import explore, motion


class ExploreTests(unittest.TestCase):
    def test_slide_to_boundary_and_scale(self):
        pairs = [([[0, 3, 0, 0, 0]], [[0, 0, 0, 0, 3]]), ([[0, 0, 2, 0]], [[0, 0, 0, 2]])]
        self.assertEqual(motion.proposals(pairs, [[0, 5, 0, 0, 0, 0]])[0]["output"], [[0, 0, 0, 0, 0, 5]])
        self.assertEqual(motion.proposals([*pairs, (pairs[0][0], pairs[0][0])], [[0, 5, 0, 0]]), [])
        self.assertEqual(motion.proposals([([[0]], [[0, 0]])], [[1]]), [])

    def test_no_collision_or_wrapping(self):
        g = ((0, 3, 0, 2),)
        self.assertIsNone(motion._render(g, 0, [(0, 1)], (0, -2), False))
        self.assertIsNone(motion._render(g, 0, [(0, 1)], (0, 2), True))
        self.assertEqual(motion._render(g, 0, [(0, 1)], (0, 1), True), ((0, 3, 3, 2),))

    def test_prior_answers_cannot_be_displaced(self):
        old = [dict(rule="prior", output=[[5]])]
        item = {"proposals": [old, []]}
        new = [dict(rule="rule", output=[[4]])]
        with (
            patch.object(explore.inheritance, "predict", return_value=(None, item)),
            patch.object(explore.structural, "proposals", return_value=new) as fit,
            patch.object(explore.motion, "proposals", side_effect=AssertionError),
        ):
            pairs = [([[1]], [[1]])]
            prior, choices = explore.predict(pairs, [[[3]], [[4]]])
            fit.assert_called_once_with(pairs, [[4]])
            self.assertEqual(choices, [old, [dict(rule="structure/objects/rule", output=[[4]])]])
            self.assertEqual(prior, item)

    def test_empty_fallback_fits_only_demonstrations(self):
        with patch.object(explore.inheritance, "predict", return_value=(None, dict(proposals=[[]]))):
            self.assertEqual(explore.proposals([([[0]], [[1]]), ([[0]], [[2]])], [[0]]), [])
            with self.assertRaises(ValueError):
                explore.proposals([([[0]], [[2]])], [[False]])
