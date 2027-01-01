"""Audit the task-level tables without loading or generating participant evidence."""

import csv
import hashlib
import io
import json
import shutil
import sys
import unittest
from contextlib import redirect_stdout
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import academy, joint
from nodera.__main__ import main

REPORTS = Path(__file__).resolve().parents[1] / "reports"
STUDIES = ("induction", "partnership", "synthesis")


def choice(n, h, answered, m):
    p = n * m if answered else h
    vote = int(2 * h > n)
    return dict(
        participants=n,
        human_hits=h,
        answered=answered,
        machine_hit=m,
        partnership_hits=p,
        corrections=max(0, p - h),
        regressions=max(0, h - p),
        plurality_hit=vote,
        plurality_with_program_hit=m if answered else vote,
    )


class JointTests(unittest.TestCase):
    def test_cli_recounts_both_halves_and_separates_repairs_from_transfer(self):
        with (
            patch.object(sys, "argv", ["nodera", "research", "audit", "--check", str(REPORTS)]),
            redirect_stdout(io.StringIO()) as out,
        ):
            self.assertEqual(main(), 0)
        data = json.loads(out.getvalue())
        self.assertTrue(data["partnership_met"] and data["recovery_met"] and data["transfer_met"])
        self.assertFalse(data["general_superiority_established"])
        self.assertNotRegex(out.getvalue(), "hashed_id|predictions_sha256|test_output_grid|written_solution")
        train = data["partnership"]["training"]
        self.assertEqual(train["first_half"]["gain_exact"], "1220623/20592000")
        self.assertEqual(train["second_half"]["gain_exact"], "819685807/19953648000")
        self.assertTrue(train["first_half"]["criterion_met"] and train["second_half"]["criterion_met"])
        overall = train["overall"]
        self.assertEqual(
            [overall[k] for k in ("tasks", "pairs", "answered", "corrections", "regressions")],
            [400, 4736, 70, 327, 28],
        )
        self.assertEqual(overall["plurality"]["gain"], 0)
        self.assertEqual(overall["plurality"]["corrections"], 5)
        self.assertEqual(overall["plurality"]["regressions"], 5)
        self.assertEqual(overall["human_misses"] - overall["partnership_misses"], 327 - 28)
        self.assertNotAlmostEqual(overall["gain"], (327 - 28) / 4736)
        self.assertAlmostEqual(overall["gain"], overall["corrections_rate"] - overall["regressions_rate"])
        self.assertEqual(
            data["proposal_changes"]["training"],
            dict(
                added_answered_inputs=6, added_answered_input0=5, added_full_tasks=5, added_first_input_hits=5
            ),
        )
        synergy = data["synthesis"]
        self.assertEqual(
            [(r["participants"], r["first"]) for r in synergy["recovery"]], [(7, 1), (6, 1), (7, 1), (8, 1)]
        )
        self.assertEqual(synergy["evaluation"]["oracle_three_input0"], 400)
        self.assertEqual(synergy["evaluation"]["other"]["tasks"], 396)
        self.assertEqual(synergy["training"]["overall"]["added_targeted"], 0)
        self.assertEqual(
            synergy["training"]["overall"]["added_by_rule"],
            dict(bridge_both=1, enclosures=3, stamp_foreground=1),
        )
        for split, expected in (
            ("training", [416, 74, 80, 63, 68, 65, 70]),
            ("evaluation", [419, 29, 36, 24, 31, 24, 31]),
        ):
            block = synergy[split]["overall"]
            self.assertEqual(
                [
                    block[k]
                    for k in (
                        "inputs",
                        "base_proposed",
                        "extended_proposed",
                        "base_first",
                        "extended_first",
                        "base_first_input0",
                        "extended_first_input0",
                    )
                ],
                expected,
            )
            self.assertEqual(
                block["base_first_input0"], data["partnership"][split]["overall"]["machine_solved"]
            )
            self.assertEqual(block["losses"], 0)

    def test_cutoff_uses_task_weights_and_strict_program_comparison(self):
        kept = choice(1, 1, 0, 0)
        corrected = choice(50, 49, 1, 1)
        for r in (kept, corrected):
            joint._validate_choice(r)
        boundary = joint._partnership([kept, corrected], primary=True)
        self.assertEqual(Fraction(boundary["gain_exact"]), Fraction(1, 100))
        self.assertTrue(boundary["criterion_met"])
        below = joint._partnership([kept, choice(51, 50, 1, 1)], primary=True)
        self.assertFalse(below["criterion_met"])
        tied = joint._partnership([corrected], primary=True)
        self.assertFalse(tied["criterion_met"])
        self.assertIsNone(tied["abstained_tasks"]["gain"])
        for invalid in (
            dict(kept, partnership_hits=0),
            dict(kept, machine_hit=1),
            dict(kept, corrections=1),
            dict(corrected, plurality_hit=0),
            dict(corrected, regressions=1),
            dict(corrected, plurality_with_program_hit=0),
        ):
            with self.assertRaises(ValueError):
                joint._validate_choice(invalid)

    def test_first_input_success_is_not_full_task_success_or_coverage(self):
        prior = choice(10, 8, 1, 1)
        row = dict(
            inputs=3,
            rule="input",
            base_proposed=2,
            base_coverage=0,
            base_first=0,
            base_three=0,
            base_first_input0=1,
            base_three_input0=1,
            extended_proposed=3,
            extended_coverage=1,
            extended_first=0,
            extended_three=1,
            extended_first_input0=1,
            extended_three_input0=1,
            predictions_sha256="1" * 64,
        )
        joint._validate_program(row, prior)
        for change in (
            dict(base_coverage=1),
            dict(extended_first_input0=0),
            dict(extended_three_input0=0),
            dict(extended_proposed=1),
            dict(base_first=1),
            dict(rule=""),
            dict(extended_three=2),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                joint._validate_program(dict(row, **change), prior)
        with self.assertRaisesRegex(ValueError, "between studies"):
            joint._validate_program(row, choice(10, 8, 1, 0))

    def test_all_pinned_documents_are_required_and_crlf_is_portable(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        for name in STUDIES:
            (root / name).mkdir()
            for file in ("trials.csv", "summary.json"):
                shutil.copyfile(REPORTS / name / file, root / name / file)
        for file in root.glob("*/*"):
            raw = file.read_bytes().replace(b"\r\n", b"\n")
            file.write_bytes(raw + b" ")
            with self.subTest(file=file.name), self.assertRaisesRegex(ValueError, "changed"):
                joint.verify(root)
            file.unlink()
            with self.assertRaises(ValueError):
                joint.verify(root)
            file.write_bytes(raw.replace(b"\n", b"\r\n"))
        self.assertEqual(joint.verify(root), joint.verify(REPORTS))

    def test_repinning_inconsistent_evidence_does_not_bypass_recount(self):
        # Exercise semantic checks below both digest checks using copies in a temporary folder.
        root = Path(self.enterContext(TemporaryDirectory()))
        for name in STUDIES:
            (root / name).mkdir()
            for file in ("trials.csv", "summary.json"):
                shutil.copyfile(REPORTS / name / file, root / name / file)
        for name, mutation in (
            ("partnership", "override"),
            ("partnership", "order"),
            ("partnership", "missing"),
            ("partnership", "fraction"),
            ("synthesis", "digest"),
            ("synthesis", "cross_study"),
            ("synthesis", "rule"),
            ("synthesis", "oracle"),
            ("synthesis", "transfer"),
        ):
            with self.subTest(mutation=mutation):
                report = json.loads((REPORTS / name / "summary.json").read_bytes())
                rows = list(
                    csv.reader(io.StringIO((REPORTS / name / "trials.csv").read_text(encoding="ascii")))
                )

                def put(i, field, value):
                    rows[i][rows[0].index(field)] = str(value)

                if mutation == "override":
                    put(1, "partnership_hits", 1)
                elif mutation == "order":
                    rows[1], rows[2] = rows[2], rows[1]
                elif mutation == "missing":
                    rows.pop()
                elif mutation == "fraction":
                    report["training"]["first_half"]["gain_exact"] = "1/2"
                elif mutation == "digest":
                    put(3, "predictions_sha256", "f" * 64)
                elif mutation == "cross_study":
                    put(1, "base_first_input0", 1)
                elif mutation == "rule":
                    put(1, "rule", "other_family")
                elif mutation == "oracle":
                    report["evaluation"]["oracle_three_input0"] -= 1
                elif mutation == "transfer":
                    report["transfer_met"] = False
                out = io.StringIO()
                csv.writer(out, lineterminator="\n").writerows(rows)
                raw = out.getvalue().encode("ascii")
                (root / name / "trials.csv").write_bytes(raw)
                report["trials_sha256"] = hashlib.sha256(raw).hexdigest()
                summary = json.dumps(report).encode()
                (root / name / "summary.json").write_bytes(summary)
                catalog = academy.findings()
                entry = next(item for item in catalog["items"] if item["id"] == name)
                entry["evidence_sha256"] = hashlib.sha256(summary).hexdigest()
                with (
                    patch.object(academy, "findings", return_value=catalog),
                    self.assertRaises(ValueError) as e,
                ):
                    joint.verify(root)
                self.assertNotIn("published file changed", str(e.exception))
                for file in ("trials.csv", "summary.json"):
                    shutil.copyfile(REPORTS / name / file, root / name / file)


if __name__ == "__main__":
    unittest.main()
