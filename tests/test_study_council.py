"""Regression tests for the matched first-answer experiment without participant records."""

import csv
import hashlib
import io
import json
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from tools import study_council as study

A, B, C = (((i,),) for i in range(3))
ROOT = Path(__file__).resolve().parents[1] / "reports"


def row(answers, program, *, old=True, target=A):
    predictions = (program,) if program is not None else ()
    selected = study._decide((old and bool(predictions), predictions, "synthetic"), answers)
    return study._score(target, answers, selected)


class CouncilReplayTests(unittest.TestCase):
    def test_majority_protects_a_correct_person_but_can_shield_a_mistake(self):
        preserved = row((A, A, B), B)
        self.assertEqual(preserved["original_losses"], 2)
        self.assertEqual(preserved["forced_losses"], 2)
        self.assertEqual(preserved["council_losses"], 0)
        self.assertEqual(preserved["council_hits"], 2)
        self.assertEqual(preserved["council_plurality_hit"], 1)
        missed = row((A, B, B), A, old=False)
        self.assertEqual(missed["forced_corrections"], 2)
        self.assertEqual(missed["original_hits"], missed["council_hits"])
        self.assertEqual(missed["council_corrections"], 0)
        self.assertEqual(missed["council_plurality_hit"], 0)

    def test_no_oracle_or_later_attempts_enter_choices(self):
        answers = (A, B, C)
        decision = study._decide((True, (B, A), "rule"), answers)
        wrong = study._score(A, answers, decision)
        right = study._score(B, answers, decision)
        self.assertEqual(wrong["council_losses"], 1)
        self.assertEqual(right["council_corrections"], 2)
        self.assertEqual(wrong["extended_hit"], 0)
        self.assertEqual(wrong["action"], right["action"])
        abstained = row((A, B, C), None)
        self.assertEqual(abstained["council_hits"], 1)
        self.assertEqual(abstained["council_plurality_hit"], 1)

    def test_both_splits_freeze_before_any_target_is_read(self):
        trace = []

        class TestInput(dict):
            def __getitem__(self, key):
                trace.append(key)
                return super().__getitem__(key)

        tasks = {s: {study.DUPLICATE[s]: dict(test=[TestInput(output=[[0]])])} for s in study.SPLITS}
        records = {
            s: {study.DUPLICATE[s]: [study.baseline.Response("unpublished", A, True, False)]}
            for s in study.SPLITS
        }
        choose = study.council.choose

        def log(program, answers):
            trace.append("choose")
            return choose(program, answers)

        with (
            patch.object(study.council, "choose", log),
            patch.object(study, "_reference", return_value=[{}, {}]),
            patch.object(study, "_verify_prior"),
        ):
            data, disagreements = study._analyze(tasks, records, [(True, (A,), "same")] * 2)
        self.assertEqual(trace, ["choose", "choose", "output", "output"])
        self.assertEqual(disagreements, dict(training=1, evaluation=1))
        self.assertNotIn("unpublished", json.dumps(data))
        self.assertEqual(data["training"][0]["human_hits"], 1)

    def test_equal_task_weight_can_reverse_the_pooled_sign(self):
        rows = [row((A, B, B, C, C, C), A), row((A, B), B)]
        block = study._block(rows)
        self.assertEqual(block["council"]["gain_exact"], "1/6")
        self.assertEqual(block["council"]["plurality_gain"], 0)
        self.assertNotIn("criterion_met", block)
        # Two losses in small groups outweigh five corrections in a larger group.
        uneven = study._block([row((A,) * 5 + (B,) * 5, A), row((A, B, C), B), row((A, B, C), C)])
        self.assertGreater(uneven["council"]["hits"], uneven["human_hits"])
        self.assertLess(Fraction(uneven["council"]["gain_exact"]), 0)

    def test_dropping_a_duplicate_cannot_rescue_a_failed_split(self):
        loss = row((A, B), B)
        protected = row((A, A, B), B)
        gain = row((B, C), A)
        stay = row((A, A, B), None)
        results = {s: [dict(stay, task=str(i)) for i in range(400)] for s in study.SPLITS}
        for split, rows in results.items():
            rows[0] = dict(gain, task="gain")
            rows[1] = dict(protected, task="safe")
            rows[2] = dict(loss if split == "evaluation" else stay, task=study.DUPLICATE[split])
        counts = {s: {} for s in study.SPLITS}
        report = study._summary(results, counts, dict.fromkeys(study.SPLITS, 0))
        self.assertTrue(report["personal_met"])
        self.assertFalse(report["plurality_met"])
        self.assertFalse(report["criterion_met"])
        self.assertTrue(report["sensitivity"]["criterion_met"])
        for s in study.SPLITS:
            self.assertEqual(report[s]["without_duplicate"]["tasks"], 399)
        results["training"][2]["task"] = "other"
        with self.assertRaises(ValueError):
            study._summary(results, counts, dict.fromkeys(study.SPLITS, 0))

    def test_submission_order_and_old_totals_checked_at_task_level(self):
        decision = study._decide((True, (B,), "fixed"), (A, B, C))
        result = dict(split="training", task="synthetic", **study._score(A, (A, B, C), decision))
        old = dict(
            split="training",
            task="synthetic",
            participants="3",
            human_hits="1",
            answered="1",
            machine_hit="0",
            partnership_hits="0",
            corrections="0",
            regressions="1",
            plurality_hit="1",
            plurality_with_program_hit="0",
        )
        new = dict(
            split="training",
            task="synthetic",
            inputs="1",
            rule="fixed",
            predictions_sha256=study.extension._hash_answers([(B,)]),
            base_first_input0="0",
            extended_first_input0="0",
            base_three_input0="0",
            extended_three_input0="0",
        )
        study._verify_prior(result, A, decision, old, new)
        for before, extended in (
            (dict(old, regressions="0"), new),
            (old, dict(new, rule="different")),
            (old, dict(new, predictions_sha256="0" * 64)),
            (old, dict(new, extended_first_input0="1")),
        ):
            with self.assertRaises(ValueError):
                study._verify_prior(result, A, decision, before, extended)

    def test_published_rows_reproduce_decisions_counts_and_all_three_policies(self):
        raw = (ROOT / "council" / "trials.csv").read_bytes().replace(b"\r\n", b"\n")
        report = json.loads((ROOT / "council" / "summary.json").read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), report["trials_sha256"])
        self.assertEqual(report["protocol_commit"], "f9a10c018f39e4ca9e991860a9c75e5bf76cb798")
        self.assertEqual(
            report["sources_sha256"]["nodera.council"],
            hashlib.sha256(Path(study.council.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        )
        rows = [
            {k: v if k in ("task", "split", "action") else int(v) for k, v in r.items()}
            for r in csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True)
        ]
        self.assertEqual(len(rows), 800)
        self.assertEqual(len({r["task"] for r in rows}), 800)
        self.assertNotRegex(raw.decode(), "hashed_id|test_output_grid|first_written_solution")
        old, new = study._reference("partnership"), study._reference("synthesis")
        for r, p, q in zip(rows, old, new, strict=True):
            self.assertEqual((r["split"], r["task"]), (p["split"], p["task"]))
            self.assertEqual((r["split"], r["task"]), (q["split"], q["task"]))
            self.assertEqual(r["original_losses"], int(p["regressions"]))
            self.assertEqual(r["original_corrections"], int(p["corrections"]))
            self.assertEqual(r["human_hits"], int(p["human_hits"]))
            self.assertEqual(r["base_answered"], int(p["answered"]))
            self.assertEqual(r["base_hit"], int(q["base_first_input0"]))
            self.assertEqual(r["extended_hit"], int(q["extended_first_input0"]))
            self.assertEqual(r["extended_answered"], int(bool(q["rule"])))
            n, h, v = r["participants"], r["human_hits"], r["plurality_votes"]
            self.assertTrue(0 <= h <= v <= n)
            self.assertEqual(r["plurality_hit"], int(p["plurality_hit"]))
            if 2 * v > n:
                self.assertEqual(r["plurality_hit"], int(v == h))
            protected = 2 * v > n and r["extended_answered"]
            self.assertEqual(
                r["action"],
                "protected" if protected else "override" if r["extended_answered"] else "abstained",
            )
            for mode, uses, hit in (
                ("original", r["base_answered"], r["base_hit"]),
                ("forced", r["extended_answered"], r["extended_hit"]),
                ("council", r["extended_answered"] and not protected, r["extended_hit"]),
            ):
                chosen = n * hit if uses else h
                self.assertEqual(r[mode + "_hits"], chosen)
                self.assertEqual(r[mode + "_corrections"], max(0, chosen - h))
                self.assertEqual(r[mode + "_losses"], max(0, h - chosen))
                self.assertEqual(r[mode + "_plurality_hit"], hit if uses else r["plurality_hit"])

        for split in study.SPLITS:
            group = [r for r in rows if r["split"] == split]
            self.assertEqual(len(group), 400)
            self.assertEqual([r["task"] for r in group], sorted(r["task"] for r in group))
            for block, subset in (
                ("overall", group),
                ("first_half", group[:200]),
                ("second_half", group[200:]),
                ("without_duplicate", [r for r in group if r["task"] != study.DUPLICATE[split]]),
            ):
                data = report[split][block]
                self.assertEqual(data["tasks"], len(subset))
                self.assertEqual(data["pairs"], sum(r["participants"] for r in subset))
                for mode in study.METHODS:
                    stats = data[mode]
                    gain = sum(
                        Fraction(r[mode + "_hits"] - r["human_hits"], r["participants"]) for r in subset
                    ) / len(subset)
                    delta = [r[mode + "_plurality_hit"] - r["plurality_hit"] for r in subset]
                    self.assertEqual(Fraction(stats["gain_exact"]), gain)
                    self.assertEqual(stats["plurality_gain"], sum(delta))
                    self.assertEqual(stats["plurality_losses"], delta.count(-1))
                    self.assertEqual(stats["plurality_corrections"], delta.count(1))
                    self.assertEqual(stats["losses"], sum(r[mode + "_losses"] for r in subset))
                    self.assertEqual(stats["corrections"], sum(r[mode + "_corrections"] for r in subset))
                if len(subset) > 200:
                    before, after = data["original"], data["council"]
                    self.assertEqual(
                        data["personal_met"],
                        Fraction(after["gain_exact"]) > 0 and after["losses"] < before["losses"],
                    )
                    self.assertEqual(
                        data["plurality_met"],
                        after["plurality_gain"] >= 1
                        and after["plurality_losses"] <= before["plurality_losses"],
                    )
                else:
                    self.assertNotIn("criterion_met", data)
        self.assertTrue(report["criterion_met"] and report["sensitivity"]["criterion_met"])
        self.assertEqual(report["training"]["second_half"]["council"]["plurality_gain"], -2)
        for split in study.SPLITS:
            data = report[split]["overall"]
            self.assertLess(data["council"]["rate"], data["forced"]["rate"])


if __name__ == "__main__":
    unittest.main()
