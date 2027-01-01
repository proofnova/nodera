"""Exercise the online absolute-error guarantee without any measured data."""

import argparse
import unittest
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import research_cli, safeguard

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "guard.json"


def replay(budget, history, local, peer):
    return safeguard.guard(dict(budget=budget, history=history, next=[local, peer]))


class SafeguardTests(unittest.TestCase):
    def test_cli_example_only_discloses_aggregates_and_next_prediction(self):
        parser = argparse.ArgumentParser()
        research_cli.arguments(parser.add_subparsers(dest="command", required=True))
        args = parser.parse_args(["research", "guard", str(EXAMPLE)])
        self.assertEqual(
            research_cli.execute(args),
            dict(
                steps=2,
                local_error="0.23",
                guarded_error="0.22",
                limit="0.28",
                allowance="0.06",
                guarded_forecast="1.56",
            ),
        )

    def test_empty_history_both_directions_and_zero_budget(self):
        for budget, local, peer, predicted in (
            ("0", "-2.5", "10", "-2.5"),
            ("0.1", "1", "8", "1.1"),
            ("0.1", "-1", "-8", "-1.1"),
            ("0.1", "0.01", "-0.01", "-0.01"),
            ("0.1", "1.00", "1.00", "1"),
            ("0.1", "-0.10", "0.00", "0"),
        ):
            with self.subTest(budget=budget, local=local, peer=peer):
                result = replay(budget, [], local, peer)
                self.assertEqual(result["guarded_forecast"], predicted)
                self.assertEqual(result["steps"], 0)
                self.assertEqual(result["allowance"], budget)
                self.assertEqual(result["limit"], budget)

    def test_every_prefix_of_all_three_round_integer_sequences(self):
        # Exhaust all 2 × 3^9 trajectories, sharing repeated prefixes. The reference
        # computes totals from earlier published forecasts, without seeing future truth.
        values = (-1, 0, 1)

        def visit(history, budget, baseline, guarded):
            remaining = budget + baseline - guarded
            self.assertGreaterEqual(remaining, 0)
            for local, peer in product(values, repeat=2):
                result = replay(str(budget), history, str(local), str(peer))
                self.assertEqual(int(result["local_error"]), baseline)
                self.assertEqual(int(result["guarded_error"]), guarded)
                self.assertEqual(int(result["allowance"]), remaining)
                self.assertEqual(int(result["limit"]), budget + baseline)
                prediction = int(result["guarded_forecast"])
                # Nearest feasible point to the peer, found by enumeration.
                feasible = range(local - remaining, local + remaining + 1)
                self.assertEqual(prediction, min(feasible, key=lambda x: abs(x - peer)))
                for truth in values:
                    a, b = baseline + abs(local - truth), guarded + abs(prediction - truth)
                    self.assertLessEqual(b, a + budget)
                    if len(history) < 2:
                        visit([*history, [str(local), str(peer), str(truth)]], budget, a, b)

        for budget in (0, 1):
            visit([], budget, 0, 0)

    def test_earned_allowance_can_be_lost_in_one_round_and_never_resets(self):
        history = [["0", "100", "100"], ["0", "100", "100"]]
        result = replay("0.1", history, "0", "-100")
        self.assertEqual(result["allowance"], "0.4")
        self.assertEqual(result["guarded_forecast"], "-0.4")
        history += [["0", "-100", "0"], ["0", "100", "100"]]
        result = replay("0.1", history, "0", "100")
        self.assertEqual(result["allowance"], "0")
        self.assertEqual(result["guarded_forecast"], "0")
        self.assertEqual(result["limit"], result["guarded_error"])

    def test_tiny_increment_on_large_number_and_long_history_remain_exact(self):
        unit = "0." + "0" * 63 + "1"
        large = "9" * 64
        result = replay(unit, [], large, "0")
        expected = str(int(large) - 1) + "." + "9" * 64
        self.assertEqual(result["guarded_forecast"], expected)
        rows = [["0.3", "0.2", "0.1"]] * 10_000
        result = replay("0.1", rows, "0", "1001")
        self.assertEqual(result["local_error"], "2000")
        self.assertEqual(result["guarded_error"], "1000")
        self.assertEqual(result["guarded_forecast"], "1000.1")
        with self.assertRaises(ValueError):
            replay("0.1", rows + [rows[0]], "0", "0")

    def test_reject_invalid_schema_numbers_or_unobserved_truth(self):
        valid = dict(budget="0.05", history=[], next=["0", "0"])
        for bad in (
            None,
            [],
            {},
            dict(valid, extra=[]),
            dict(valid, budget="-0.01"),
            dict(valid, history={}),
            dict(valid, next="12"),
            dict(valid, next=["0"]),
            dict(valid, next=["1", "2", "3"]),
            dict(valid, history=["123"]),
            dict(valid, history=[["1", "2"]]),
            dict(valid, history=[["1", "2", "3", "4"]]),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                safeguard.guard(bad)
        for invalid in (
            0,
            0.05,
            True,
            None,
            [],
            {},
            "",
            "-",
            " 1",
            "1\n",
            "01",
            "1.",
            ".1",
            "+1",
            "inf",
            "NaN",
            "0e0",
            "１２",
            "1" * 65,
            "0." + "1" * 65,
        ):
            for data in (
                dict(valid, budget=invalid),
                dict(valid, history=[["0", "0", invalid]]),
                dict(valid, next=[invalid, "0"]),
            ):
                with self.subTest(value=invalid), self.assertRaises(ValueError):
                    safeguard.guard(data)

    def test_reject_duplicate_keys_and_nonfinite_json_before_forecasting(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "data.json"
        for text in (
            '{"budget":"0","budget":"1","history":[],"next":["0","1"]}',
            '{"budget":NaN,"history":[],"next":["0","1"]}',
        ):
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                safeguard.run(argparse.Namespace(data=path))
