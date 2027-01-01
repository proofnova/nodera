import unittest
from unittest.mock import patch

from nodera import text_rules
from nodera.text_rules import compare


class TextRuleTests(unittest.TestCase):
    def test_keep_a_simple_answer(self):
        demos = [(("blue lake",), "lake"), (("red apple",), "apple")]
        with patch.object(text_rules, "_compose", side_effect=AssertionError):
            a, b = compare(demos, ("green hill",))
            self.assertEqual(a, b)
            self.assertEqual(a["output"], "hill")

    def test_assembly_only_when_fitted_and_without_history(self):
        demos = [(("blue river", "780"), "RIVER-780"), (("red lake", "812"), "LAKE-812")]
        old, new = compare(demos, ("gray garden", "137"))
        self.assertIsNone(old)
        self.assertEqual(new["output"], "GARDEN-137")
        self.assertIn("upper", new["rule"])
        for inputs, expected in demos:
            self.assertEqual(compare(demos, inputs)[1]["output"], expected)
        self.assertIsNone(compare([(("a",), "1!"), (("b",), "2!")], ("c",))[1])

    def test_punctuation_is_only_a_mask(self):
        demos = [(("12345",), "12:345"), (("98054",), "98:054")]
        self.assertEqual(compare(demos, ("56023",))[1]["output"], "56:023")

    def test_typed_outcomes(self):
        a, b = compare([(("green",), 5), (("red",), 3)], ("yellow",))
        self.assertEqual(b["output"], 6)
        self.assertEqual(a, b)
        self.assertIs(compare([(("red",), False), (("can8",), True)], ("marker3",))[1]["output"], True)
        self.assertEqual(compare([(("x y z", 2), "y"), (("a b c", 3), "c")], ("p q r", 2))[1]["output"], "q")

    def test_ambiguous_or_changed_schema_is_rejected(self):
        for examples, query in [
            ([], ("a",)),
            ([(("a",), "x"), (("a",), "b")], ("a",)),
            ([(("a",), 1), (("b",), True)], ("a",)),
            ([((True,), 1)], (True,)),
            ([(("a",), "x")], ("a", "b")),
            ([(("b",), "a")], ("z" * 129,)),
            ([(("b",), "a")], ("\x00",)),
            ([(("a",), "x")], (None,)),
            ([(([],), "x")], ([],)),
        ]:
            with self.assertRaises(ValueError):
                compare(examples, query)

    def test_budget_failure_is_an_abstention(self):
        with patch.object(text_rules, "_MAX_STEPS", 0):
            self.assertEqual(
                compare([(("a", "b"), "a:b"), (("de", "fg"), "de:fg")], ("p", "q")), (None, None)
            )
