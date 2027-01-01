"""The inspected sample and the uninspected remainder are different claims."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import briefs, progress, repertoire
from nodera.__main__ import main
from tools import study_repertoire as study

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


class FollowupTests(unittest.TestCase):
    def cli(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["nodera", "research", *map(str, args)]),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            try:
                actual = main()
            except SystemExit as exc:
                actual = exc.code
        self.assertEqual(actual, code, err.getvalue())
        return json.loads(out.getvalue()) if code == 0 else err.getvalue()

    def test_recount_never_converts_development_hits_to_transfer(self):
        data = self.cli("audit", "--followups", "--check", REPORTS)
        self.assertTrue(data["council_met"] and data["novel_met"] and data["repair_met"])
        self.assertFalse(
            data["general_superiority_established"] or data["unseen_met"] or data["transfer_met"]
        )
        self.assertEqual(len(study._prior()), 347)
        for split, n, hits in (("training", 21, 18), ("evaluation", 12, 5)):
            block = data["repertoire"][split]
            self.assertEqual((block["inspected"]["tasks"], block["inspected"]["extended_first"]), (n, hits))
            self.assertEqual(block["remaining"]["extended_first"], 0)
        self.assertEqual(data["live_pilot"]["status"], "awaiting_verified_sessions")
        self.assertIsNone(data["live_pilot"]["criterion_met"])

    def test_relabeling_a_row_is_detected_even_after_loading(self):
        real = progress._load

        def altered(root, name, header):
            meta, rows = real(root, name, header)
            if name == "repertoire":
                row = next(r for r in rows if r["cohort"] == "inspected")
                row["cohort"] = "remaining"
            return meta, rows

        with patch.object(progress, "_load", side_effect=altered), self.assertRaises(ValueError):
            progress.verify_all(REPORTS)

    def test_prior_hash_mismatch_and_solver_priority(self):
        with self.assertRaisesRegex(ValueError, "prior transcript"):
            study._score(
                dict(split="training", task="x.json", predictions_sha256="abc"), [(False, (), "")], [((1,),)]
            )
        puzzle = ROOT / "examples/grid-panels.json"
        self.assertEqual(self.cli("induce", puzzle, "--repertoire"), self.cli("induce", puzzle, "--extended"))
        with self.assertRaises(ValueError):
            repertoire.proposals([([[1]], [[2]])], [[True]])
        self.cli("induce", puzzle, "--repertoire", "--extended", code=2)

    def test_group_choice_protects_minority_privacy(self):
        puzzle = ROOT / "examples/grid-panels.json"
        response = self.cli("council", puzzle, "--answers", ROOT / "examples/grid-votes.json")
        self.assertEqual(
            response,
            dict(
                action="protected",
                voters=3,
                plurality_votes=2,
                group=[[7, 0, 7, 0]],
                keep_individual_answers=True,
                graded=False,
            ),
        )
        file = Path(self.enterContext(TemporaryDirectory())) / "answers.json"
        file.write_text("[[[1]],[[2]]]")
        self.assertEqual(self.cli("council", puzzle, "--answers", file)["action"], "override")
        for wrong in ("[]", "[[[1]]]", "[[[1]],[[false]]]", "{}"):
            file.write_text(wrong)
            self.cli("council", puzzle, "--answers", file, code=2)

    def test_live_command_writes_new_page_only_and_no_study_when_empty(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.assertEqual(self.cli("live", "--sessions", folder)["status"], "pending")
        file = folder / "study.html"
        self.assertEqual(self.cli("live", "--out", file)["status"], "exported")
        self.assertEqual(self.cli("live", "--check", file)["status"], "verified")
        file.write_text("stale")
        self.cli("live", "--out", file, code=2)
        self.cli("live", "--check", file, code=2)
        self.assertEqual(file.read_text(), "stale")

    def test_briefs_show_negative_comparisons_and_no_private_material(self):
        for key, tokens in (
            ("council", ("28", "353")),
            ("novel", ("800",)),
            ("unseen", ("114",)),
            ("repertoire", ("314",)),
        ):
            for lang in ("ko", "en"):
                brief = briefs.explain(REPORTS / key, lang)
                self.assertTrue(all(token in brief["text"] for token in tokens))
                self.assertLessEqual(len(brief["text"]), 850)
                self.assertNotIn("json", brief["text"])
