"""Test the predeclared decision rule and public tables without downloading any participant rows."""

import json
import random
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import allocation_choice, decisions
from tools import study_decisions as study

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
TASK = dict(weights=[21, 16, 34, 7, 8, 46], values=[16, 29, 35, 26, 6, 13], capacity=56, target=77)


class DecisionsTests(unittest.TestCase):
    def test_standard_capacity_table_inclusive_threshold_and_single_use(self):
        self.assertEqual(allocation_choice.choose(**TASK), "yes")
        self.assertEqual(allocation_choice.choose(**dict(TASK, target=78)), "no")
        self.assertEqual(allocation_choice.choose([1, 4, 4, 4, 4, 4], [2] * 6, 2, 4), "no")
        self.assertEqual(allocation_choice.choose([1, 4, 4, 4, 4, 4], [2] * 6, 1, 2), "yes")
        for bad in (dict(target=True), dict(capacity=0), dict(weights=[1] * 5), dict(values=[1001] * 6)):
            with self.assertRaises(ValueError):
                allocation_choice.choose(**dict(TASK, **bad))

    def test_independent_check_on_six_item_fixtures(self):
        rng = random.Random(119)
        for _ in range(100):
            task = (
                [rng.randrange(1, 40) for _ in range(6)],
                [rng.randrange(1, 40) for _ in range(6)],
                rng.randrange(10, 111),
                rng.randrange(20, 160),
            )
            self.assertEqual(allocation_choice.choose(*task), decisions.key(*task))

    def test_fresh_worker_only_receives_inputs(self):
        task = dict(TASK, answer="no", trial_number=50, group="low", response="no")
        with patch.object(study.subprocess, "run", wraps=subprocess.run) as run:
            answer, elapsed = study.trial(task)
        self.assertEqual(answer, "yes")
        self.assertGreater(elapsed, 0)
        run.assert_called_once()
        self.assertEqual(json.loads(run.call_args.kwargs["input"]), TASK)
        self.assertEqual(run.call_args.kwargs["timeout"], 22)
        self.assertIn("-I", run.call_args.args[0])

    def test_late_missing_and_invalid_answers_lose_and_tied_vote_gets_credit(self):
        row = dict(key="yes", yes=10, no=10, missing=0, elapsed_ns=decisions.DEADLINE, answer="yes")
        tied = decisions.compare([row], [10, 10])
        self.assertTrue(tied["criterion_met"])
        self.assertEqual((tied["vote_ties"], tied["majority_hits"]), (1, 1))
        self.assertFalse(tied["beats_majority"])
        for changes in (
            dict(elapsed_ns=decisions.DEADLINE + 1),
            dict(answer="invalid"),
            dict(answer="timeout"),
        ):
            result = decisions.compare([dict(row, **changes)], [10, 10])
            self.assertFalse(result["criterion_met"])
            self.assertEqual(result["program_hits"], 0)
        abstained = decisions.compare([dict(row, yes=19, no=0, missing=1)], [1, 19])
        self.assertEqual(abstained["human_missing"], 1)
        self.assertEqual(abstained["advantage_exact"], "1/20")
        self.assertTrue(abstained["criterion_met"])
        self.assertFalse(decisions.compare([dict(row, yes=20, no=0)], [0, 20])["criterion_met"])

    def test_invalid_worker_or_timeout_is_never_retried(self):
        with patch.object(
            study.subprocess, "run", side_effect=subprocess.TimeoutExpired("worker", 22)
        ) as run:
            self.assertEqual(study.trial(TASK)[0], "timeout")
            run.assert_called_once()
        with patch.object(
            study.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"not a choice")
        ) as run:
            self.assertEqual(study.trial(TASK)[0], "invalid")
            run.assert_called_once()

    def test_frozen_documents_and_both_secondary_criteria(self):
        report = decisions.verify(REPORTS)
        self.assertTrue(report["criterion_met"])
        self.assertFalse(report["beats_best"])
        self.assertFalse(report["beats_majority"])
        all_items = report["groups"]["all"]
        self.assertEqual((all_items["human_hits"], all_items["human_trials"]), (878, 1120))
        self.assertEqual(
            (all_items["program_hits"], all_items["best_hits"], all_items["majority_hits"]), (56, 53, 54)
        )
        self.assertEqual(all_items["vote_ties"], 1)
        self.assertTrue(report["groups"]["high"]["beats_best"])
        self.assertFalse(report["groups"]["low"]["beats_best"])
        self.assertEqual(report["groups"]["low"]["best_count"], 5)

    def test_rejects_tampered_counts_keys_and_history(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(REPORTS / "decisions", folder / "decisions")
        path = folder / "decisions" / "trials.csv"
        text = path.read_text()
        path.write_text(text + "\n")
        with self.assertRaises(ValueError):
            decisions.verify(folder)
        lines = text.splitlines()
        for field, value in (
            ("key", "yes"),
            ("answer", "yes"),
            ("complexity", "low"),
            ("missing", "2"),
            ("elapsed_ns", "0"),
        ):
            row = lines[1].split(",")
            row[decisions.COLUMNS.index(field)] = value
            with self.assertRaises(ValueError):
                decisions.parse("\n".join([lines[0], ",".join(row), *lines[2:]]))
        with self.assertRaises(ValueError):
            decisions.parse("\n".join(lines[:-1]))
        with self.assertRaises(ValueError):
            decisions.compare(decisions.parse(text), [20] + [0] * 56)

    def test_public_csv_never_releases_participant_histories(self):
        fields = decisions.COLUMNS
        self.assertEqual(
            set(fields),
            {
                "item",
                "complexity",
                "weights",
                "values",
                "capacity",
                "target",
                "key",
                "answer",
                "elapsed_ns",
                "yes",
                "no",
                "missing",
            },
        )
        source = Path(self.enterContext(TemporaryDirectory()))
        (source / "i1.txt").write_bytes(b"other source")
        with self.assertRaisesRegex(ValueError, "source files differ"):
            study.load(source, "", ["i1.txt"], decisions.INPUTS)
