"""Exercise the routing replay using only invented submissions or public task totals."""

import csv
import hashlib
import io
import json
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

from tools import study_partnership as study

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "reports" / "partnership"
HEADER = "task_type,hashed_id,task_number,task_name,attempt_number,test_output_grid,solved,complete,notes\n"
RED, BLUE = ((2,),), ((1,),)


def _response(person, answer, complete=True):
    return study.Response(person, answer, complete, answer == RED)


class PartnershipTests(unittest.TestCase):
    def test_blind_routing_and_ties_preserve_mistakes(self):
        records = {
            "a": [_response("one", RED), _response("two", BLUE, False)],
            "b": [_response("one", RED)],
            "c": [_response("one", BLUE)],
        }
        # A tie at a is resolved by lexicographic row order, independent of vote order.
        self.assertEqual(study._plurality(records["a"]), BLUE)
        self.assertEqual(study._plurality(records["a"][::-1]), BLUE)
        self.assertEqual(study._plurality(records["a"] + records["b"]), RED)
        predictions = {"a": (RED,), "b": (BLUE, RED), "c": ()}
        with patch.object(study.partnership, "choose", wraps=study.partnership.choose) as choose:
            decisions = study._decide(predictions, records)
        self.assertEqual(choose.call_count, 7)
        self.assertIn(call(BLUE, RED), choose.call_args_list)
        self.assertIn(call(None, BLUE), choose.call_args_list)
        rows, pairs, discrepancies = study._score("training", dict.fromkeys(records, RED), records, decisions)
        self.assertEqual(discrepancies, 0)
        self.assertEqual([r["partnership_hits"] for r in rows], [2, 0, 0])
        report = study._block(rows, pairs, study._strong(pairs))
        self.assertEqual((report["corrections"], report["regressions"]), (1, 1))
        self.assertEqual((report["answered"], report["abstained"], report["wrong_proposals"]), (2, 1, 1))
        self.assertEqual((report["machine_misses"], report["partnership_misses"]), (2, 2))
        self.assertEqual(report["gain_exact"], "-1/6")
        self.assertEqual(report["human_rate_exact"], "1/2")
        self.assertEqual(report["equal_person"]["human_rate"], 1 / 3)
        self.assertEqual(report["completers"]["human_rate"], 2 / 3)
        self.assertEqual(report["covered_tasks"]["human_rate"], 0.75)
        self.assertEqual(report["abstained_tasks"]["gain"], 0.0)
        self.assertIsNone(report["strong_others"]["human_rate"])
        self.assertEqual(report["plurality"]["corrections"], 1)
        self.assertEqual(report["plurality"]["regressions"], 1)
        self.assertEqual(report["plurality"]["gain"], 0.0)

    def test_conditional_skill_excludes_current_answer_and_requires_three_others(self):
        pairs = [
            study.Pair(str(i), person, True, hit, 0, hit)
            for person, answers in (("a", [1, 1, 1, 0, 0]), ("b", [1, 1, 1]), ("c", [1, 1, 1, 1]))
            for i, hit in enumerate(answers)
        ]
        self.assertEqual(study._strong(pairs), {("a", "3"), ("a", "4")} | {("c", str(i)) for i in range(4)})

    def test_first_attempt_only_with_no_slot_based_filter_and_no_cross_split_overlap(self):
        tasks = {"training": {"a", "b"}, "evaluation": {"c"}}
        expected = {"training": (1, 1, 3, 2, 2, 5), "evaluation": (1, 0, 1, 1, 0, 5)}
        first = "training,p,1,a,1,|1|,true,true,SECRET\n"
        raw = (
            HEADER
            + "training,p,2,a,2,|2|,true,true,SECRET\n"
            + first
            + "training,p,1,b,1,|2|,true,true,SECRET\n"
            + "evaluation,q,1,c,1,|2|,true,false,SECRET\n"
        )
        with patch.object(study, "EXPECTED", expected):
            responses, coverage = study._submissions(raw.encode(), tasks)
            self.assertEqual(responses["training"]["a"][0].answer, BLUE)
            self.assertEqual(coverage["training"]["missing_slots"], 3)
            choices = study._decide({"a": (), "b": ()}, responses["training"])
            _, _, disagreements = study._score(
                "training", {"a": RED, "b": RED}, responses["training"], choices
            )
            self.assertEqual(disagreements, 1)
            for bad in (
                raw + first,
                raw.replace(first, ""),
                raw.replace("evaluation,q", "evaluation,p"),
                raw.replace("|1|", "|xx|"),
                raw.replace(",b,1,", ",x,1,"),
            ):
                with self.assertRaises(ValueError):
                    study._submissions(bad.encode(), tasks)
        with self.assertRaisesRegex(ValueError, "overlapping tasks"):
            study._analyze({"training": {"a": None}, "evaluation": {"a": None}}, b"")

    def test_primary_threshold_requires_each_half_and_strict_machine_improvement(self):
        # Exactly two tasks saved out of 200. Changing the second half alone must flip the decision.
        def task():
            return {
                "train": [{"input": [[1]], "output": [[2]]}],
                "test": [{"input": [[1]], "output": [[2]]}, object()],
            }

        tasks = {"training": {f"{i:08x}.json": task() for i in range(400)}, "evaluation": {"other": task()}}
        expected = {"training": (1, 1, 400, 400, 400, 400), "evaluation": (1, 1, 1, 1, 1, 1)}
        rows = [
            f"training,private-person,1,{name},1,|{1 if i % 200 < 2 else 2}|,true,true,SECRET\n"
            for i, name in enumerate(tasks["training"])
        ]
        raw = (HEADER + "".join(rows) + "evaluation,private-other,1,other,1,|1|,false,true,SECRET\n").encode()
        for last_saved, passed in ((2, True), (1, False)):
            predictions = {
                name: (RED,) if i < 2 or 200 <= i < 200 + last_saved else ()
                for i, name in enumerate(tasks["training"])
            }
            with (
                patch.object(study, "EXPECTED", expected),
                patch.object(study.archive, "_predict", side_effect=[predictions, {"other": (RED,)}]),
            ):
                trials, result = study._analyze(tasks, raw)
            self.assertEqual(result["criterion_met"], passed)
            self.assertEqual(result["training"]["first_half"]["gain_exact"], "1/100")
            self.assertNotIn("criterion_met", result["evaluation"])
            for text in ("SECRET", "private-person", "private-other", "test_output_grid"):
                self.assertNotIn(text, json.dumps([trials, result]))
        tie = dict(gain_exact="1/10", partnership_rate_exact="3/4", machine_rate_exact="3/4")
        self.assertFalse(study._passed(tie))

    def test_corrupt_training_manifest_fails_closed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "400"):
                study._training(root)
            for i in range(400):
                (root / f"{i:08x}.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "manifest"):
                study._training(root)

    def test_reconstruct_primary_decision_and_exploratory_controls_from_public_totals(self):
        summary = json.loads((PUBLISHED / "summary.json").read_bytes())
        raw = (PUBLISHED / "trials.csv").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), summary["trials_sha256"])
        self.assertEqual(summary["protocol_commit"], "8dfc61408e07eea3e369ff9ee0b94877c034304d")
        protocol = (ROOT / "docs" / "partnership-protocol.md").read_text(encoding="utf-8")
        for key in (
            "solver_sha256",
            "choice_sha256",
            "arc_commit",
            "human_sha256",
            "training_manifest_sha256",
            "evaluation_manifest_sha256",
        ):
            self.assertIn(summary[key], protocol)
        table = list(csv.DictReader(io.StringIO(raw.decode("ascii"))))
        self.assertEqual(list(table[0]), list(study.COLUMNS))
        self.assertEqual(len(table), 800)
        self.assertEqual(len({r["task"] for r in table}), 800)
        for r in table:
            self.assertRegex(r["task"], r"^[0-9a-f]{8}\.json$")
            for key in study.COLUMNS[2:]:
                r[key] = int(r[key])
            n, h, m = r["participants"], r["human_hits"], r["machine_hit"]
            self.assertTrue(0 <= h <= n and 0 <= m <= r["answered"] <= 1)
            self.assertEqual(r["partnership_hits"], n * m if r["answered"] else h)
            self.assertEqual(r["corrections"], (n - h) * m)
            self.assertEqual(r["regressions"], h * (r["answered"] - m))
            self.assertEqual(r["plurality_with_program_hit"], m if r["answered"] else r["plurality_hit"])
        passes = []
        for split, start, pairs in (("training", 0, 4736), ("evaluation", 400, 4101)):
            records = table[start : start + 400]
            self.assertEqual({r["split"] for r in records}, {split})
            self.assertEqual([r["task"] for r in records], sorted(r["task"] for r in records))
            self.assertEqual(sum(r["participants"] for r in records), pairs)
            blocks = {"overall": records}
            if split == "training":
                blocks.update(first_half=records[:200], second_half=records[200:])
            for name, rows in blocks.items():
                block = summary[split][name]
                h = sum(Fraction(r["human_hits"], r["participants"]) for r in rows) / len(rows)
                m = Fraction(sum(r["machine_hit"] for r in rows), len(rows))
                p = sum(Fraction(r["partnership_hits"], r["participants"]) for r in rows) / len(rows)
                for key, value in (
                    ("human_rate", h),
                    ("machine_rate", m),
                    ("partnership_rate", p),
                    ("gain", p - h),
                ):
                    self.assertEqual(Fraction(block[key + "_exact"]), value)
                    self.assertEqual(block[key], float(value))
                self.assertEqual(block["plurality"]["human_solved"], sum(r["plurality_hit"] for r in rows))
                self.assertEqual(
                    block["plurality"]["partnership_solved"],
                    sum(r["plurality_with_program_hit"] for r in rows),
                )
                self.assertAlmostEqual(block["corrections_rate"] - block["regressions_rate"], block["gain"])
                if name != "overall":
                    passes.append(p > h and p > m and p - h >= Fraction(1, 100))
                    self.assertEqual(block["criterion_met"], passes[-1])
        self.assertEqual(summary["criterion_met"], all(passes))
        previous = json.loads((ROOT / "reports" / "induction" / "summary.json").read_bytes())["first"]
        for key in ("human_rate_exact", "machine_solved"):
            self.assertEqual(summary["evaluation"]["overall"][key], previous[key])
