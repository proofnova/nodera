"""The public task rows alone must support the published decisions."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nodera import progress

REPORTS = Path(__file__).resolve().parents[1] / "reports"


class ProgressTests(unittest.TestCase):
    def test_independent_recount_including_adverse_results(self):
        result = progress.verify(REPORTS)
        json.dumps(result, allow_nan=False)
        self.assertIs(result["council_met"], True)
        self.assertIs(result["novel_met"], True)
        self.assertIs(result["unseen_met"], False)
        self.assertIs(result["general_superiority_established"], False)
        study = result["council"]
        for field in ("personal_met", "plurality_met", "criterion_met"):
            self.assertIs(study[field], True)
            self.assertIs(study["sensitivity"][field], True)
        for split, rate, old, corrected, lost, before, after, group_losses in (
            ("training", 0.597554519038695, 28, 182, 9, 354, 356, 3),
            ("evaluation", 0.47851324428065917, 13, 160, 3, 343, 353, 1),
        ):
            overall = study[split]["overall"]
            self.assertEqual((overall["tasks"], study[split]["without_duplicate"]["tasks"]), (400, 399))
            self.assertEqual((overall["human_rate"], overall["original"]["losses"]), (rate, old))
            new = overall["council"]
            self.assertEqual((new["corrections"], new["losses"]), (corrected, lost))
            self.assertEqual((overall["plurality_solved"], new["plurality_solved"]), (before, after))
            self.assertEqual(new["plurality_losses"], group_losses)
        self.assertEqual(study["training"]["second_half"]["council"]["plurality_gain"], -2)
        for family in ("shadow", "border", "overlap", "detour"):
            group = result["novel"]["families"][family]
            self.assertEqual((group["tasks"], group["inputs"], group["first_misses"]), (100, 200, 0))
            self.assertEqual((group["both_target"], group["query_outcomes"]["first"]), (100, 200))
        for split, tasks, inputs in (("training", 233, 274), ("evaluation", 114, 161)):
            group = result["unseen"][split]
            self.assertEqual((group["tasks"], group["inputs"]), (tasks, inputs))
            self.assertEqual(
                (group["extended_coverage"], group["extended_three"], group["targeted_gain"]), (0, 0, 0)
            )

    def test_both_file_pins_and_missing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = []
            for study in ("council", "novel", "unseen", "repertoire"):
                if not (REPORTS / study).is_dir():
                    continue
                (root / study).mkdir()
                for file in ("summary.json", "trials.csv"):
                    path = root / study / file
                    data = (
                        (REPORTS / study / file).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                    )
                    path.write_bytes(data)
                    if study != "repertoire":
                        files.append((path, data))
            progress.verify(root)
            for path, data in files:
                with self.subTest(path=path):
                    path.write_bytes(data + b" ")
                    with self.assertRaisesRegex(ValueError, "changed"):
                        progress.verify(root)
                    path.unlink()
                    with self.assertRaisesRegex(ValueError, "published file"):
                        progress.verify(root)
                    path.write_bytes(data)

    def test_summary_does_not_determine_the_answer(self):
        load = progress._load
        for name in ("council", "novel", "unseen"):

            def changed(root, study, columns):
                summary, rows = load(root, study, columns)
                if study == name:
                    summary["criterion_met"] = not summary["criterion_met"]
                return summary, rows

            with self.subTest(study=name), patch.object(progress, "_load", changed):
                with self.assertRaisesRegex(ValueError, "recount disagrees"):
                    progress.verify(REPORTS)

    def test_majority_is_strict_and_protects_each_person(self):
        _, rows = progress._load(REPORTS, "council", progress._COUNCIL)
        majority = next(
            r
            for r in rows
            if r["action"] == "protected" and r["plurality_hit"] and r["human_hits"] < r["participants"]
        )
        tied = next(
            r for r in rows if r["action"] == "override" and 2 * r["plurality_votes"] == r["participants"]
        )
        for altered in (
            dict(tied, action="protected"),
            dict(majority, council_hits=majority["participants"]),
            dict(majority, council_losses=1),
            dict(majority, council_plurality_hit=0),
        ):
            with self.assertRaises(ValueError):
                progress._decision(altered)
        with self.assertRaises(ValueError):
            progress._council([rows[1], *rows[1:]])

    def test_both_inputs_must_pass_in_each_family(self):
        _, rows = progress._load(REPORTS, "novel", progress._NOVEL)
        with self.assertRaises(ValueError):
            progress._novel_case(dict(rows[0], rank_2=2))
        for row in rows[:11]:
            row.update(rank_2=2, status_2="later", extended_first=0, rule_gain=0, both_target=0)
            if row["number"] in (10, 11):
                result = progress._novel(rows)
                self.assertEqual(result["criterion_met"], row["number"] == 10)
                self.assertEqual(result["families"]["shadow"]["extended_three"], 100)

    def test_external_coverage_and_abstention_checks(self):
        _, rows = progress._load(REPORTS, "unseen", progress._UNSEEN)
        for change in (
            dict(predictions_sha256="f" * 64),
            dict(extended_coverage=1),
            dict(inputs=2),
            dict(targeted_gain=1),
        ):
            with self.assertRaises(ValueError):
                progress._unseen([dict(rows[0], **change), *rows[1:]])
        for split in ("training", "evaluation"):
            row = next(r for r in rows if r["split"] == split and r["inputs"] == 1)
            row.update(
                rules="tiled_shadow",
                predictions_sha256="a" * 64,
                extended_coverage=1,
                extended_first=1,
                extended_three=1,
                targeted_gain=1,
            )
            self.assertEqual(progress._unseen(rows)["criterion_met"], split == "evaluation")
