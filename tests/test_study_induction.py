"""Test the H-ARC scorer on synthetic submissions and audit only the published aggregates."""

import csv
import hashlib
import io
import json
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import study_induction as study

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "reports" / "induction"
TARGETS = {f"{i:08x}.json": ((1, 2),) for i in range(1, 6)}
NAMES = list(TARGETS)
HEADER = "task_type,hashed_id,task_number,task_name,attempt_number,test_output_grid,solved,complete,notes\n"


def _attempt(n, guess, attempt=1, complete=True, flag=None):
    # Fictional values, including a field the study must never emit.
    person = "fictional-A" if complete else "fictional-B"
    solved = guess == "|12|" if flag is None else flag
    return f"evaluation,{person},{n},{NAMES[n - 1]},{attempt},{guess},{str(solved).lower()},{str(complete).lower()},SECRET\n"


def _sample():
    return (
        HEADER
        + _attempt(1, "|12|")
        + _attempt(2, "|12|")
        + _attempt(3, "|21|")
        + _attempt(3, "|12|", 3)  # Out-of-order rows must not change the first attempt.
        + _attempt(3, "|1|2|", 2)
        + _attempt(4, "|1|2|")  # Identical flattened colors, wrong shape.
        + _attempt(5, "|11|")
        + _attempt(1, "|21|", complete=False, flag=True)
        + "training,unused,1,unused,1,unused,false,true,SECRET\n"
    ).encode()


class InductionStudyTests(unittest.TestCase):
    def test_first_query_only_with_no_identity_other_query_target_or_feedback(self):
        task = {
            "train": [{"input": [[1]], "output": [[2]]}, {"input": [[3]], "output": [[4]]}],
            "test": [{"input": [[5]], "output": object()}, object()],
        }
        answers = [[[4]], [[6]]]
        with patch.object(study.induction, "predict", return_value=answers) as solver:
            frozen = study._predict({"private_task_name": task})
        solver.assert_called_once_with([([[1]], [[2]]), ([[3]], [[4]])], [[5]])
        answers[0][0][0] = 7
        self.assertEqual(frozen["private_task_name"], (((4,),), ((6,),)))
        for invalid in (None, [[[1]]] * 2, [[[True]]], [[[10]]], [[[1], [1, 2]]], [[[i]] for i in range(4)]):
            with (
                patch.object(study.induction, "predict", return_value=invalid),
                self.assertRaises(ValueError),
            ):
                study._predict({"test": task})

    def test_macro_weighting_missing_slots_disagreements_feedback_and_ties(self):
        guesses = dict.fromkeys(NAMES, ())
        guesses[NAMES[0]] = (((1, 2),),)
        guesses[NAMES[1]] = (((1,), (2,)), ((1, 2),))
        rows, result = study._score(guesses, TARGETS, _sample())
        self.assertEqual((result["attempts"], result["observed_pairs"], result["missing_pairs"]), (8, 6, 4))
        self.assertEqual((result["complete_pairs"], result["incomplete_pairs"]), (5, 1))
        self.assertEqual(result["solved_flag_disagreements"], 1)
        self.assertEqual(result["posthoc_flags"]["first"]["human_rate"], 0.4)
        first, three = result["first"], result["three"]
        self.assertEqual(first["human_rate_exact"], "3/10")
        self.assertEqual(three["human_rate_exact"], "1/2")
        self.assertEqual((first["human_complete_rate"], three["human_complete_rate"]), (0.4, 0.6))
        self.assertEqual((first["human_any_solved"], three["human_any_solved"]), (2, 3))
        self.assertEqual((first["machine_solved"], three["machine_solved"]), (1, 2))
        self.assertEqual(first["gap_exact"], "-1/10")
        self.assertFalse(result["criterion_met"])
        self.assertEqual(rows[2]["predictions_sha256"], hashlib.sha256(b"[]").hexdigest())
        self.assertEqual(rows[1]["predictions_sha256"], hashlib.sha256(b"[[[1],[2]],[[1,2]]]").hexdigest())
        for secret in ("SECRET", "fictional", "hashed_id", "test_output_grid"):
            self.assertNotIn(secret, json.dumps([rows, result]))
        guesses[NAMES[1]] = guesses[NAMES[0]]
        self.assertTrue(study._score(guesses, TARGETS, _sample())[1]["criterion_met"])
        tie = _sample().replace(_attempt(1, "|21|", complete=False, flag=True).encode(), b"")
        self.assertFalse(study._score(guesses, TARGETS, tie)[1]["criterion_met"])

    def test_reject_duplicate_missing_and_malformed_attempts(self):
        one = _attempt(1, "|12|").encode()
        for bad in (
            _sample() + one,
            _sample().replace(_attempt(3, "|1|2|", 2).encode(), b""),
            _sample().replace(one, b""),
            _sample().replace(b"|12|", b"|1|22|", 1),
            _sample().replace(b"|12|", b"12", 1),
            _sample().replace(b"|12|", b"|1x|", 1),
            _sample().replace(b"true,true", b"true,false", 1),
            _sample().replace(b"evaluation", b"unknown", 1),
        ):
            with self.assertRaises(ValueError):
                study._humans(bad, TARGETS)

    def test_reject_changed_inputs_before_predicting(self):
        with TemporaryDirectory() as tmp, patch.object(study.induction, "predict") as predict:
            directory = Path(tmp)
            human = directory / "human.csv"
            human.write_bytes(_sample())
            with self.assertRaisesRegex(ValueError, "400"):
                study.generate(directory, human)
            for i in range(400):
                (directory / f"{i:08x}.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "manifest"):
                study.generate(directory, human)
            with patch.object(study, "_tasks", return_value={}), self.assertRaisesRegex(ValueError, "H-ARC"):
                study.generate(directory, human)
            with patch.object(study, "SOLVER_SHA", ""), self.assertRaisesRegex(ValueError, "solver"):
                study.generate(directory, human)
            predict.assert_not_called()

    def test_published_counts_and_exact_decision_without_person_records(self):
        report = json.loads((PUBLISHED / "summary.json").read_bytes())
        raw = (PUBLISHED / "trials.csv").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), report["trials_sha256"])
        self.assertEqual(report["protocol_commit"], "7dad8df77a6d541f361df01dc25db2a0e12cf238")
        protocol = (ROOT / "docs" / "induction-protocol.md").read_text(encoding="utf-8")
        for name in ("solver_sha256", "arc_commit", "arc_manifest_sha256", "human_sha256"):
            self.assertIn(report[name], protocol)
        rows = list(csv.DictReader(io.StringIO(raw.decode("ascii"))))
        self.assertEqual(list(rows[0]), list(study.COLUMNS))
        self.assertEqual(len(rows), 400)
        self.assertEqual([r["task"] for r in rows], sorted({r["task"] for r in rows}))
        for r in rows:
            self.assertRegex(r["task"], r"^[0-9a-f]{8}\.json$")
            self.assertRegex(r["predictions_sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(0 <= int(r["human_first"]) <= int(r["human_three"]) <= int(r["participants"]))
            self.assertTrue(5 <= int(r["participants"]) <= 19)
            self.assertTrue(0 <= int(r["machine_first"]) <= int(r["machine_three"]) <= 1)
            self.assertTrue(int(r["machine_three"]) <= int(r["proposals"]) <= 3)
        self.assertEqual(sum(int(r["participants"]) for r in rows), 4101)
        self.assertEqual(report["missing_pairs"] + report["observed_pairs"], report["participants"] * 5)
        for horizon in ("first", "three"):
            score = report[horizon]
            hits = sum(int(r["machine_" + horizon]) for r in rows)
            rates = [Fraction(int(r["human_" + horizon]), int(r["participants"])) for r in rows]
            self.assertEqual(score["machine_solved"], hits)
            self.assertEqual(score["human_any_solved"], sum(v > 0 for v in rates))
            self.assertEqual(Fraction(score["human_rate_exact"]), sum(rates) / 400)
            self.assertEqual(Fraction(score["gap_exact"]), (hits - sum(rates)) / 400)
        self.assertEqual(report["criterion_met"], Fraction(report["first"]["gap_exact"]) > 0)
