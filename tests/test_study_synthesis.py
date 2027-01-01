"""Check whole-task scoring, pinned transcripts, the selector and the public summaries."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import briefs
from nodera.__main__ import main
from tools import study_synthesis as study

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
EXAMPLES = ROOT / "examples"
A, B = ((1,),), ((2,),)


class SynthesisTests(unittest.TestCase):
    def test_first_input_does_not_pass_a_whole_problem(self):
        predictions = [(True, (A,), "rule"), (False, (B, A), "other")]
        row = study._score("training", "demo", predictions, [A, A], {})
        self.assertEqual((row["base_first_input0"], row["extended_first_input0"]), (1, 1))
        self.assertEqual((row["base_first"], row["extended_first"]), (0, 0))
        self.assertEqual((row["base_three"], row["extended_three"]), (0, 1))
        self.assertEqual((row["base_coverage"], row["extended_coverage"]), (0, 1))
        self.assertEqual((row["base_proposed"], row["extended_proposed"]), (1, 2))
        with self.assertRaisesRegex(ValueError, "original replay"):
            study._score("evaluation", "demo", predictions, [A, A], {"demo": {"predictions_sha256": "bad"}})

    def test_every_original_source_is_pinned_and_recovery_is_not_cherry_picked(self):
        prior = study._check_sources()
        self.assertEqual(len(prior), 400)
        self.assertEqual(sum(prior[k]["human_three"] == "0" for k in study.REPAIRS), 4)
        self.assertEqual([int(prior[k]["participants"]) for k in study.REPAIRS], [7, 6, 7, 8])
        with patch.dict(study.HASHES, {study.synthesis: "bad"}), self.assertRaisesRegex(ValueError, "frozen"):
            study._check_sources()
        with self.assertRaisesRegex(ValueError, "workers"):
            study.generate(None, None, 0)

    def test_refuse_displaced_duplicates_or_invalid_predictions(self):
        item = dict(rule="demo", output=[[1]])
        for lists in (([item], []), ([], [item, item]), ([], [dict(output=[[False]])])):
            with patch.object(study.synthesis, "compare", return_value=lists), self.assertRaises(ValueError):
                study._predict(([], []))

    def test_separate_recovery_from_transfer_and_preserve_failure(self):
        prior = study._check_sources()
        hit = study._score("training", "example", [(False, (A,), "enclosures")], [A], {})
        miss = study._score("training", "example", [(False, (), "")], [A], {})
        success = [dict(hit, task=k) for k in study.REPAIRS] + [miss]
        r = study._report([hit] * 200 + [miss] * 200, success, prior | {"example": {"human_three": "1"}})
        self.assertTrue(r["criterion_met"])
        self.assertFalse(r["transfer_met"])
        success[0]["extended_first_input0"] = 0
        r = study._report([hit] * 400, success, prior | {"example": {"human_three": "1"}})
        self.assertFalse(r["criterion_met"])
        self.assertTrue(r["transfer_met"])

    def execute(self, *args, code=0):
        output, errors = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["nodera", "research", *map(str, args)]),
            redirect_stdout(output),
            redirect_stderr(errors),
        ):
            try:
                status = main()
            except SystemExit as error:
                status = error.code
        self.assertEqual(status, code, errors.getvalue())
        return json.loads(output.getvalue()) if code == 0 else errors.getvalue()

    def test_offline_choice_is_independent_of_extension_and_no_target(self):
        q = EXAMPLES / "grid-panels.json"
        human = EXAMPLES / "grid-answer.json"
        grid = json.loads(human.read_bytes())
        self.assertEqual(self.execute("induce", q)["status"], "abstained")
        candidate = self.execute("induce", q, "--extended")
        self.assertEqual(candidate["proposals"], [dict(rule="panels_horizontal", output=grid)])
        self.assertEqual(
            self.execute("induce", q, "--human-answer", human),
            dict(selected="human", output=grid, rule=None, graded=False),
        )
        result = self.execute("induce", EXAMPLES / "grid-question.json", "--human-answer", human)
        self.assertEqual(result["selected"], "program")
        self.assertNotEqual(result["output"], grid)
        self.assertFalse(result["graded"])
        self.execute("induce", q, "--human-answer", human, "--extended", code=2)
        self.execute("induce", q, "--human-answer", q, code=2)

    def test_public_briefs_do_not_trust_unpinned_fields(self):
        for name, tokens in (("partnership", ["327", "28", "88.50%"]), ("synthesis", ["4/4", "68", "63"])):
            path = REPORTS / name
            for lang in ("ko", "en"):
                result = briefs.explain(path, lang)
                self.assertEqual(result["kind"], "research")
                self.assertTrue(all(t in result["text"] for t in tokens))
                self.assertLessEqual(len(result["text"]), 850)
            fake = Path(self.enterContext(TemporaryDirectory())) / "summary.json"
            fake.write_text(
                json.dumps(dict(json.loads((path / "summary.json").read_bytes()), extra="PRIVATE"))
            )
            with self.assertRaises(ValueError) as err:
                briefs.explain(fake)
            self.assertNotIn("PRIVATE", str(err.exception))
