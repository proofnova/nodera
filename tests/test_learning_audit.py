"""Offline checks for the five registered learning studies."""

import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import briefs
from nodera import learning_audit as audit

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def table(name):
    report = json.loads((REPORTS / name / "summary.json").read_bytes())
    return audit._rows(REPORTS, name, report), report


class LearningAuditTests(unittest.TestCase):
    def test_published_recount_and_pins(self):
        result = audit.verify(REPORTS)
        fixed, sample = result["generalization"], result["workshop"]
        self.assertEqual((fixed["rows"], fixed["inputs"], fixed["retained"]), (314, 387, 30))
        self.assertEqual([fixed["other"][s]["first"] for s in ("training", "evaluation")], [8, 0])
        self.assertFalse(fixed["criterion_met"])
        self.assertEqual((sample["rows"], sample["inputs"]), (18, 22))
        self.assertEqual((sample["won"], sample["lost"], sample["tied"]), (17, 0, 1))
        self.assertEqual((sample["training"]["first"], sample["evaluation"]["first"]), (9, 9))
        self.assertTrue(sample["criterion_met"])
        self.assertEqual(result["bounds"]["rows"], 350)

        self.assertFalse(result["blindfold"]["criterion_met"])
        self.assertTrue(result["paired"]["criterion_met"])
        self.assertEqual(result["paired"]["net"], 9)
        self.assertEqual(result["paired"]["submitted"]["first"], "23/24")
        self.assertEqual(result["blindfold"]["all_visits"]["first"], "5/8")

        root = Path(self.enterContext(TemporaryDirectory()))
        for name in ("revision", "generalization", "workshop", "bounds", "blindfold", "paired"):
            shutil.copytree(REPORTS / name, root / name)
        for path in root.glob("*/*"):
            if path.name in {"summary.json", "trials.csv"}:
                with self.subTest(file=path):
                    original = path.read_bytes()
                    path.write_bytes(original + b" ")
                    with self.assertRaisesRegex(ValueError, "published file changed"):
                        audit.verify(root)
                    path.write_bytes(original)

    def test_only_registered_summaries_are_shared_in_both_languages(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "summary.json"
        for name in ("generalization", "workshop", "bounds", "blindfold", "paired"):
            raw = (REPORTS / name / "summary.json").read_bytes()
            path.write_bytes(raw)
            for lang in ("en", "ko"):
                text = briefs.explain(path, lang)["text"]
                self.assertLessEqual(len(text), 850)
                if name in {"blindfold", "paired"}:
                    for rate in ("73.81%", "81.51%", "95.83%" if name == "paired" else "62.50%"):
                        self.assertIn(rate, text)
                self.assertNotIn(".json", text)
            path.write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                briefs.explain(path, "ko")

    def test_unanswered_and_wrong_predictions_are_distinct(self):
        for name in ("blindfold", "paired"):
            records, _ = table(name)
            miss = next(r for r in records if r["first"] == 0)
            self.assertFalse(audit._response(miss))
            with self.assertRaises(ValueError):
                audit._response(dict(miss, status="query_error"))

    def test_recount_checks_ranks_and_learner_totals(self):
        prior, _ = table("revision")
        rows, report = table("generalization")
        audit._generalization(prior, rows, report)
        for patch in (dict(ranks="1"), dict(previous_first=1), dict(covered=1), dict(inputs=2)):
            with self.assertRaises(ValueError):
                audit._generalization(prior, [dict(rows[0], **patch), *rows[1:]], report)
        report["other"]["training"]["cells_first"] += 1
        with self.assertRaises(ValueError):
            audit._generalization(prior, rows, report)

    def test_frozen_draw_and_author_totals(self):
        fixed, _ = table("generalization")
        rows, report = table("workshop")
        self.assertEqual(audit._sample(fixed), audit._sample(fixed[::-1]))
        audit._workshop(fixed, rows, report)
        for patch in (dict(label="02"), dict(author="b"), dict(task=rows[2]["task"]), dict(fixed=1)):
            with self.assertRaises(ValueError):
                audit._workshop(fixed, [dict(rows[0], **patch), *rows[1:]], report)
        report["authors"]["b"]["won"] += 1
        with self.assertRaises(ValueError):
            audit._workshop(fixed, rows, report)

    def test_one_wrong_query_loses_to_a_complete_fixed_solution(self):
        row = dict(
            inputs=2,
            fit=1,
            covered=1,
            hits="1|0",
            responses="grid|grid",
            status="query_wrong",
            first=0,
            fixed=1,
            won=0,
            lost=1,
            tied=0,
        )
        audit._workshop_result(row)
        for patch in (
            dict(hits="1"),
            dict(hits="1|1"),
            dict(status="solved"),
            dict(responses="abstain|grid"),
            dict(lost=0, tied=1),
            dict(fit=0),
        ):
            with self.assertRaises(ValueError):
                audit._workshop_result(dict(row, **patch))
