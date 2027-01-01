"""Exercise the frozen solver, comparison gates, messenger rendering and portable study."""

import base64
import hashlib
import io
import json
import shutil
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import briefs, comparison, induction
from nodera.__main__ import main
from tests.test_observatory import Document
from tools import human_view

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


class ComparisonTests(unittest.TestCase):
    def cli(self, *argv, code=0):
        output, errors = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["nodera", *map(str, argv)]),
            redirect_stdout(output),
            redirect_stderr(errors),
        ):
            try:
                status = main()
            except SystemExit as err:
                status = err.code
        self.assertEqual(status, code, errors.getvalue())
        return json.loads(output.getvalue()) if status == 0 else errors.getvalue()

    def test_grid_cli_has_no_place_for_an_answer_or_a_task_identifier(self):
        src = ROOT / "examples/grid-question.json"
        proposal = self.cli("research", "induce", src)
        self.assertEqual(
            proposal,
            dict(
                status="proposed",
                proposals=[dict(rule="input/d1/unit/1x1", output=[[0, 2, 0, 1], [1, 0, 4, 0]])],
            ),
        )
        file = Path(self.enterContext(TemporaryDirectory())) / "question.json"
        for extra in (
            dict(answer=[[2]]),
            dict(id="SECRET"),
            dict(test=[dict(input=[[2]], output=[[3]])]),
            dict(query=[[True]]),
            dict(train=[dict(input=[[1]], output=[[2]], name="SECRET")]),
        ):
            file.write_text(json.dumps(dict(json.loads(src.read_bytes()), **extra)))
            self.assertNotIn("SECRET", self.cli("research", "induce", file, code=2))

    def test_conflicting_demos_abstain_and_oversized_or_ragged_queries_fail(self):
        examples = [([[1]], [[2]]), ([[1]], [[3]])]
        self.assertEqual(induction.predict(examples, [[1]]), [])
        for bad in ([], [[]], [[0], [1, 2]], [[10]], [[None]], [[1] * 31], [[1]] * 31, "1", None):
            with self.assertRaises(ValueError):
                induction.predict(examples, bad)
        for invalid in ([], examples * 6, [([[]], [[1]])], [None]):
            with self.assertRaises(ValueError):
                induction.predict(invalid, [[0]])

    def test_composed_overlay_and_multiple_candidates_are_deterministic(self):
        demonstrations = [
            ([[0, 0, 1, 1], [0, 1, 0, 1]], [[0, 5, 5, 0]]),
            ([[1, 1, 0], [1, 0, 0]], [[0, 5, 0]]),
        ]
        query = [[0, 1, 1, 0], [0, 0, 1, 1]]
        before = deepcopy((demonstrations, query))
        found = induction.proposals(demonstrations, query)
        self.assertTrue(found[0]["rule"].startswith("overlay/"))
        self.assertEqual(found[0]["output"], [[0, 5, 0, 5]])
        self.assertEqual((demonstrations, query), before)
        self.assertEqual(induction.predict(demonstrations, query), [p["output"] for p in found])
        for inp, out in demonstrations:
            self.assertEqual(induction.predict(demonstrations, inp), [out])
        square = [[0, 0, 1, 1], [0, 0, 1, 1], [2, 2, 3, 3], [2, 2, 3, 3]]
        options = induction.predict([([[0, 1], [2, 3]], square)], [[1, 2]])
        self.assertEqual(len({json.dumps(v) for v in options}), 3)
        self.assertEqual(options[0], [[1, 1, 2, 2], [1, 1, 2, 2]])

    def test_verified_closure_does_not_mix_metrics_or_confuse_coverage_and_accuracy(self):
        result = self.cli("research", "compare", "--check", REPORTS)
        self.assertEqual(result["decisions"], dict(alphabet=True, panel=False, induction=False))
        self.assertFalse(result["general_superiority_established"])
        self.assertFalse(result["all_three_pass"])
        self.assertEqual(
            result["post_hoc_coverage"]["first"], dict(both=20, human_only=364, machine_only=4, neither=12)
        )
        self.assertEqual(
            result["post_hoc_coverage"]["three"], dict(both=23, human_only=372, machine_only=1, neither=4)
        )
        self.assertEqual(result["no_grid_proposed"], 374)
        data = comparison.inspect(REPORTS)
        special = [r for r in data["tasks"] if not r["human_three"] and r["machine_three"]]
        self.assertEqual([(r["task"], r["participants"]) for r in special], [("31d5ba1a.json", 9)])

    def test_recount_rejects_duplicate_missing_or_incoherent_observations(self):
        data = comparison.inspect(REPORTS)
        rows = data["tasks"]
        stats = data["studies"]["induction"]
        for bad in (
            rows[1:],
            [rows[1], *rows[1:]],
            [dict(rows[0], machine_first=1), *rows[1:]],
            [dict(rows[0], human_first=0), *rows[1:]],
            [dict(rows[0], proposals=4), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                comparison._recount(bad, stats)
        with self.assertRaises(ValueError):
            comparison._recount(rows, dict(stats, criterion_met=True))

    def test_all_summaries_and_csv_are_required_to_regenerate_the_view(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        for name in comparison.PRIMARY:
            shutil.copytree(REPORTS / name, root / name)
        self.assertEqual(human_view.render(root), human_view.render())
        for f in list(root.glob("*/summary.json")) + [root / "induction/trials.csv"]:
            raw = f.read_bytes()
            f.write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                human_view.render(root)
            f.write_bytes(raw)

    def test_self_contained_view_includes_no_participant_rows(self):
        html = human_view.render()
        self.assertEqual((REPORTS / "comparison/explorer.html").read_text(encoding="utf-8"), html)
        doc = Document(html)
        style, raw, script = doc.payloads
        self.assertEqual(json.loads(raw), comparison.inspect(REPORTS))
        self.assertNotRegex(raw, r"[<>&]|hashed_id|test_output_grid|first_written_solution")
        self.assertNotRegex(script, r"fetch\(|innerHTML|XMLHttpRequest|WebSocket|sendBeacon")
        policy = next(
            a["content"] for t, a in doc.elements if a.get("http-equiv") == "Content-Security-Policy"
        )
        self.assertIn("default-src 'none'", policy)
        for kind, content in [("style", style), ("script", script)]:
            digest = base64.b64encode(hashlib.sha256(content.encode()).digest()).decode("ascii")
            self.assertIn(f"{kind}-src 'sha256-{digest}'", policy)
        for _, attrs in doc.elements:
            self.assertNotIn("src", attrs)
            self.assertFalse(any(k.startswith("on") for k in attrs))

    def test_new_briefs_are_bilingual_pinned_and_contain_the_scope(self):
        temp = Path(self.enterContext(TemporaryDirectory()))
        for name in (*comparison.PRIMARY, "refinement"):
            results = briefs.bilingual(REPORTS / name)
            for lang, brief in results.items():
                self.assertEqual((brief["kind"], brief["language"]), ("research", lang))
                self.assertIn(brief["caution"], brief["text"])
                self.assertLessEqual(len(brief["text"]), 850)
            self.assertIn("일반 지능", results["ko"]["text"])
            self.assertIn("general intelligence", results["en"]["text"])
            tamper = json.loads((REPORTS / name / "summary.json").read_bytes())
            tamper["criterion_met"] = not tamper["criterion_met"]
            (temp / "summary.json").write_text(json.dumps(tamper))
            with self.assertRaises(ValueError):
                briefs.explain(temp)

    def test_refined_inspection_preserves_all_sites(self):
        argv = ["inspect-route", REPORTS / "evidence/example", "--village", 1, "--generation", 6]
        ordinary = self.cli(*argv)
        better = self.cli(*argv, "--refine")
        self.assertEqual(better["baseline"], ordinary["length"])
        self.assertEqual((better["length"], better["baseline"]), (28, 34))
        self.assertEqual((better["candidates"], better["waves"]), (24, 6))
        self.assertEqual(sorted(ordinary["route"]), sorted(better["route"]))
        self.assertEqual(better["route"][0], better["route"][-1])
        self.assertEqual(
            sum(abs(a - c) + abs(b - d) for (a, b), (c, d) in pairwise(better["route"])), better["length"]
        )
