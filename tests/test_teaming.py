"""Exercise the archive scorer on fictional decisions and recount published aggregates offline."""

import json
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import teaming_audit as audit
from tools import study_teaming as study

REPORTS = Path(__file__).resolve().parents[1] / "reports"
PUBLISHED = REPORTS / "teaming"
HEADER = "task,condition,assignmentId,questionId,y,pred,choice,notes\n"


def _answers(arm, person, a, b):
    return (
        f"beer,{arm},fictional-{person},item-A,1,1,{a},SECRET\n"
        f"beer,{arm},fictional-{person},item-B,0,1,{b},SECRET\n"
    )


BASE = HEADER + _answers("Human", "h", 0, 1) + _answers("Conf.", "c", 1, 0)


def _repeat(person):
    return _answers("Conf.", person, 1, 1) + _answers("Conf.", person, 0, 1)


class StudyTests(unittest.TestCase):
    def test_repeated_assignment_has_one_vote_and_decomposition_balances(self):
        arms, questions = study._parse(BASE + _repeat("d"))
        team = arms["beer"]["Conf."]
        stats, scores = study._condition(team, questions["beer"])
        self.assertEqual(scores, [1, Fraction(1, 4)])
        self.assertEqual((stats["assignments"], stats["rows"], stats["repeated_ids"]), (2, 6, 1))
        self.assertEqual((stats["correct"], stats["rate_exact"]), ("5/2", "5/8"))
        self.assertEqual((stats["on_model_errors"], stats["missed_model_hits"]), ("1/4", "1/8"))
        clean, scores = study._condition(team, questions["beer"], exclude=True)
        self.assertEqual((clean["assignments"], clean["rows"], clean["repeated_ids"], scores), (1, 2, 0, [1]))

    def test_ties_do_not_pass_either_strict_threshold(self):
        for a, b, beats_human in [(1, 1, True), (0, 1, False)]:
            raw = HEADER + _answers("Human", "h", 0, 1) + _answers("Conf.", "c", a, b)
            arms, questions = study._parse(raw)
            result = study._family(arms["beer"], questions["beer"], False, None)
            self.assertIs(result["beats_human"], beats_human)
            self.assertFalse(result["beats_both"])

    def test_bad_labels_inconsistent_questions_mixed_arms_and_incomplete_repeats(self):
        for bad in (
            BASE.replace("item-A,1,1,0", "item-A,1,1,2"),
            BASE.replace("item-B,0,1", "item-B,0,0", 1),
            BASE.replace("fictional-c", "fictional-h"),
            BASE.replace("fictional-h", ""),
            BASE + _answers("Conf.", "c", 1, 0).splitlines()[0],
            BASE + _repeat("c"),
            BASE + _answers("Conf.", "new", 1, 1).splitlines()[0],
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                arms, questions = study._parse(bad)
                study._family(arms["beer"], questions["beer"], False, None)

    def test_seeded_assignment_bootstrap_on_small_unequal_arms(self):
        human = [Fraction(x, 7) for x in (1, 3, 5, 6)]
        team = [Fraction(x, 7) for x in (2, 4, 5, 6, 7)]
        expected = dict(over_human=[-13 / 70, 1 / 2], over_model=[6 / 35, 3 / 5])
        for _ in range(2):
            self.assertEqual(study._interval(human, team, Fraction(2, 7), 1), expected)

    def test_generated_files_exclude_identifiers_and_free_text(self):
        data = (BASE + "".join(_repeat(i) for i in range(4))).encode()
        root = Path(self.enterContext(TemporaryDirectory()))
        source = root / "decision-result-filter.csv"
        source.write_bytes(data)
        files = {"filter": (study._digest(data), 20, 6)}
        with patch.object(study, "FILES", files), patch.object(study, "SIZES", {"beer": 2}):
            results = study.generate(root)
            self.assertEqual(results.keys(), {"summary.json", "trials.csv"})
            for raw in results.values():
                self.assertNotRegex(raw.decode(), "fictional|item-[AB]|SECRET|assignmentId|questionId|notes")
            source.write_bytes(data + b" ")
            with self.assertRaisesRegex(ValueError, "hash"):
                study.generate(root)


class AuditTests(unittest.TestCase):
    def test_three_family_primary_result_and_no_source_rows(self):
        result = audit.verify(REPORTS)
        self.assertEqual((result["rows"], result["assignments"], result["decisions"]), (51, 1621, 66040))
        self.assertTrue(result["criterion_met"] and result["human_met"])
        for task, human, model, team in (
            ("amzbook", "57/65", "21/25", "417/460"),
            ("beer", "469/575", "21/25", "8239/9200"),
            ("lsat", "1163/2000", "13/20", "178/255"),
        ):
            family = result["families"][task]
            self.assertEqual(family["model_exact"], model)
            self.assertEqual(family["over_human"], float(Fraction(team) - Fraction(human)))
            self.assertEqual(family["over_model"], float(Fraction(team) - Fraction(model)))
        self.assertNotRegex(json.dumps(result), 'assignmentId|questionId|"conditions"|"intervals"')

    def test_digest_pins_both_files(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        folder = root / "teaming"
        folder.mkdir()
        for name in ("summary.json", "trials.csv"):
            (folder / name).write_bytes((PUBLISHED / name).read_bytes())
        for path in folder.iterdir():
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "published file changed"):
                audit.verify(root)
            path.write_bytes(raw)

    def test_aggregate_schema_and_coverage(self):
        raw = (PUBLISHED / "trials.csv").read_text()
        report = json.loads((PUBLISHED / "summary.json").read_bytes())
        for bad in (
            raw.replace("rows,", "secret,"),
            raw.replace("prefilter,", "unknown,", 1),
            raw + raw.splitlines()[1],
            raw.rsplit("\n", 2)[0],
        ):
            with self.assertRaises(ValueError):
                audit._recount(audit._parse(bad), report)

    def test_matching_csv_and_summary_still_require_consistent_rates_subsets_and_model(self):
        for sample, task, arm, change in (
            ("filter", "beer", "Conf.", dict(correct="4120")),
            ("filter", "beer", "Human", dict(rows=4600)),
            ("without_repeats", "beer", "Human", dict(assignments=92)),
            ("prefilter", "lsat", "Conf.+Double", dict(on_model_errors="0")),
            ("prefilter", "amzbook", "Conf.+Adaptive", dict(rate_exact="1")),
        ):
            table = audit._parse((PUBLISHED / "trials.csv").read_text())
            report = json.loads((PUBLISHED / "summary.json").read_bytes())
            table[sample, task, arm].update(change)
            report[sample]["families"][task]["conditions"][arm].update(change)
            with self.subTest(sample=sample, arm=arm), self.assertRaises(ValueError):
                audit._recount(table, report)

    def test_every_sample_and_family_decision_is_checked(self):
        table = audit._parse((PUBLISHED / "trials.csv").read_text())
        report = json.loads((PUBLISHED / "summary.json").read_bytes())
        for sample in ("filter", "without_repeats", "prefilter"):
            block = report[sample]
            for target, fields in (
                (block, ("criterion_met", "human_met", "assignments", "rows")),
                (block["families"]["lsat"], ("beats_human", "beats_both", "over_human", "over_model")),
            ):
                for field in fields:
                    with patch.dict(target, {field: False}), self.assertRaises(ValueError):
                        audit._recount(table, report)
