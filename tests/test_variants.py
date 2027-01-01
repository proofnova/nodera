"""Check symmetry conventions, scoring and the public diagnostic without raw ARC files."""

import contextlib
import io
import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import check_variants as variants

REPORT = Path(__file__).resolve().parents[1] / "reports" / "synthesis" / "variants.json"


class VariantTests(unittest.TestCase):
    def test_eight_distinct_poses_and_ten_shifts_on_a_rectangle(self):
        grid = [[1, 2, 3], [4, 5, 6]]
        expected = {
            "r0": [[1, 2, 3], [4, 5, 6]],
            "r90": [[4, 1], [5, 2], [6, 3]],
            "r180": [[6, 5, 4], [3, 2, 1]],
            "r270": [[3, 6], [2, 5], [1, 4]],
            "mirror_r0": [[3, 2, 1], [6, 5, 4]],
            "mirror_r90": [[6, 3], [5, 2], [4, 1]],
            "mirror_r180": [[4, 5, 6], [1, 2, 3]],
            "mirror_r270": [[1, 4], [2, 5], [3, 6]],
        }
        self.assertEqual(set(variants.POSES), set(expected))
        for pose, answer in expected.items():
            for k in range(10):
                transformed = variants.transform(grid, pose, k)
                self.assertEqual(transformed, [[(v + k) % 10 for v in row] for row in answer])
        self.assertEqual(grid, [[1, 2, 3], [4, 5, 6]])
        for pose, k in (("unknown", 0), ("r0", -1), ("r0", 10), ("r0", True)):
            with self.assertRaises(ValueError):
                variants.transform(grid, pose, k)

    def test_request_transforms_all_demos_and_query_without_target_or_identifier(self):
        task = dict(
            train=[dict(input=[[0, 9]], output=[[1, 2]]), dict(input=[[5]], output=[[6]])],
            test=[dict(input=[[7], [8]], output=object())],
            name="hidden",
        )
        self.assertEqual(
            variants._request(task, "r90", 1), ([([[1], [0]], [[2], [3]]), ([[6]], [[7]])], [[9, 8]])
        )

    def test_distinguish_first_later_absent_and_failure_types(self):
        target = ((1, 2),)
        other = ((2, 1),)
        tall = ((1,), (2,))
        for guesses, code in (
            ((target, other), "F"),
            ((tall, other, target), "L"),
            ((), "A"),
            ((tall,), "S"),
            ((tall, other), "C"),
        ):
            self.assertEqual(variants._outcome(guesses, target), code)
        self.assertEqual(
            variants._counts("FFLASC"),
            dict(variants=6, first=2, three=3, abstained=1, later_only=1, wrong_dimensions=1, wrong_cells=1),
        )
        with self.assertRaisesRegex(ValueError, "incomplete"):
            variants._report({})
        for jobs in (0, 17):
            with self.assertRaises(ValueError):
                variants.generate(None, jobs)

    def test_report_margins_from_all_320_codes_and_original_repairs(self):
        report = json.loads(REPORT.read_bytes())
        self.assertEqual(report["diagnostic"], "post_hoc")
        self.assertNotIn("criterion_met", report)
        self.assertEqual(set(report["tasks"]), set(variants.study.REPAIRS))
        repairs = json.loads((REPORT.parent / "summary.json").read_bytes())["recovery"]
        states = {}
        for repair in repairs:
            name = repair["task"]
            task = report["tasks"][name]
            self.assertEqual(set(task["outcomes"]), set(variants.POSES))
            self.assertEqual(task["outcomes"]["r0"][0] == "F", bool(repair["first"]))
            self.assertEqual(sum(task["first_rule_counts"].values()), 80 - task["abstained"])
            for pose, codes in task["outcomes"].items():
                self.assertEqual(len(codes), 10)
                for k, code in enumerate(codes):
                    self.assertIn(code, variants.CODES)
                    states[name, pose, k] = code
        self.assertEqual(len(states), 320)

        def check(block, codes):
            count = Counter(codes)
            self.assertEqual(
                (block["variants"], block["first"], block["three"], block["abstained"]),
                (count.total(), count["F"], count["F"] + count["L"], count["A"]),
            )
            self.assertEqual((block["wrong_dimensions"], block["wrong_cells"]), (count["S"], count["C"]))

        check(report["overall"], states.values())
        check(report["non_identity"], (c for (_, p, k), c in states.items() if p != "r0" or k))
        for name, block in report["tasks"].items():
            check(block, (c for (n, _, _), c in states.items() if n == name))
        for pose in variants.POSES:
            check(report["by_pose"][pose], (c for (_, p, _), c in states.items() if p == pose))
        for shift in range(10):
            check(report["by_shift"][str(shift)], (c for (_, _, k), c in states.items() if k == shift))

    def test_check_fails_on_tamper_and_output_does_not_overwrite(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(variants, "generate", return_value={"overall": {"variants": 320}}),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            path = Path(tmp) / "report.json"
            args = ["--evaluation", tmp, "--jobs", "4"]
            self.assertEqual(variants.main([*args, "--out", str(path)]), 0)
            self.assertEqual(variants.main([*args, "--check", str(path)]), 0)
            path.write_bytes(b"{}")
            for mode in ("--out", "--check"):
                with self.assertRaises(SystemExit):
                    variants.main([*args, mode, str(path)])
            self.assertEqual(path.read_bytes(), b"{}")
