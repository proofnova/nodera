"""Synthetic checks for prediction isolation, the two decisions and public replay."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nodera import concepts_audit as audit
from tools import study_concepts as study


def fake_cases(answers=(0, 1, 10), extra=()):
    """Model all cohort sizes without using any real grid, digest or result."""
    rows = []
    prior = []
    sizes = [1] + [2] * 75 + [3] * 61 + [4] * 22 + [5]
    for i in range(474):
        new = i < 160
        j = i - 160
        group = f"group{i // 10:02}" if new else ("other" if j < 242 else "known")
        split = "concepts" if new else ("training" if j < 188 else "evaluation")
        name = f"{group}/{i:03}.json"
        n = 3 if new else (2 if j < 73 else 1)
        before = not new and (j < 7 or j >= 242)
        after = before or (i in answers if new else j in extra)

        def repeat(value, n=n):
            return "|".join([value] * n)

        def flag(value, repeat=repeat):
            return repeat(str(int(value)))

        rows.append(
            dict(
                split=split,
                group=group,
                task=name,
                file_sha256="0" * 64 if new else "-",
                prompt_sha256=f"{i:064x}",
                demos=sizes[i] if new else 2,
                inputs=n,
                prior_counts=flag(before),
                counts=flag(after),
                prior_ranks=flag(before),
                ranks=flag(after),
                prior_rules=repeat("old" if before else "-"),
                first_rules=repeat("old" if before else "structure/test" if after else "-"),
                prior_predictions_sha256="a" * 64,
                predictions_sha256="b" * 64,
            )
        )
        if not new:
            prior.append(
                dict(
                    task=name,
                    group=group,
                    split=split,
                    inputs=str(n),
                    ranks=flag(before),
                    first_rules=rows[-1]["prior_rules"],
                    predictions_sha256="a" * 64,
                )
            )
    manifest = "".join(f"{r['file_sha256']}  {r['task']}\n" for r in rows[:160])
    return rows, prior, hashlib.sha256(manifest.encode("ascii")).hexdigest()


class ConceptTests(unittest.TestCase):
    def test_complete_solutions_spread_and_no_secondary_rescue(self):
        for gains, extra, primary, secondary in [
            ((0, 1, 10), (), True, False),
            ((0, 1, 2), (10, 188), False, True),
            ((0, 10), (10,), False, False),
        ]:
            rows, prior, digest = fake_cases(gains, extra)
            with patch.object(audit, "MANIFEST", digest):
                report = audit.summarize(rows, prior)
            self.assertIs(report["criterion_met"], primary)
            self.assertIs(report["transfer_met"], secondary)
            self.assertEqual(report["total"]["structure_hits"], 3 * len(gains))
            self.assertEqual(report["total"]["structure_gains"], len(gains))
            self.assertEqual(report["repeated"]["prior"], 79)

    def test_omissions_prompt_duplicates_manifest_and_prior_mismatch(self):
        rows, prior, digest = fake_cases()
        with patch.object(audit, "MANIFEST", digest):
            with self.assertRaises(ValueError):
                audit.summarize(rows[:-1], prior)
            for index, columns in [
                (0, dict(ranks="1|1")),
                (11, dict(file_sha256="1" * 64)),
                (10, dict(prompt_sha256=rows[0]["prompt_sha256"])),
                (0, dict(demos=2)),
                (160, dict(prior_predictions_sha256="c" * 64)),
                (160, dict(ranks="0|0")),
                (159, dict(first_rules="spatial/test|-|-")),
            ]:
                altered = rows.copy()
                altered[index] = rows[index] | columns
                with self.assertRaises(ValueError):
                    audit.summarize(altered, prior)

    def test_missing_one_input_counts_as_a_miss_and_joint_gain_is_separate(self):
        rows, prior, digest = fake_cases()
        rows[1]["ranks"] = "1|1|0"
        rows[10]["first_rules"] = "spatial/view|structure/new|structure/new"
        with patch.object(audit, "MANIFEST", digest):
            result = audit.summarize(rows, prior)
        self.assertFalse(result["criterion_met"])
        self.assertEqual((result["total"]["gained"], result["total"]["mixed_gains"]), (2, 1))
        self.assertEqual(result["total"]["hits"], 8)

    def test_no_test_targets_or_metadata_enter_prediction_request(self):
        task = dict(train=[dict(input=[[0]], output=[[3]])], test=[dict(input=[[2]], output=[[7]])])
        self.assertEqual(study._request(task), ([([[0]], [[3]])], [[[2]]]))
        record = dict(proposals=[[dict(output=[[7]], rule="kept")]], attempts={})
        entry = ("concepts", "g", "g/0.json", "d" * 64, task)
        row = study._score(entry, (record, record["proposals"]))
        self.assertEqual((row["ranks"], row["prior_ranks"]), ("1", "1"))
        with self.assertRaises(ValueError):
            study._score(entry, (record, [[dict(rule="structure/wrong", output=[[6]])]]))
        with self.assertRaises(ValueError):
            study._score(entry, (dict(proposals=[[]]), [[dict(rule="structure/a", output=[[1]])] * 2]))

    def test_rebuild_report_from_csv_and_reject_modified_decision(self):
        rows, prior, digest = fake_cases()
        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, "MANIFEST", digest):
            out = Path(tmp) / "concepts"
            out.mkdir()
            meta = dict(
                protocol_commit=audit.PLAN,
                corpus_commit=audit.SOURCE,
                manifest_sha256=digest,
                programs_commit="e" * 40,
                prior_trials_sha256=audit.PRIOR,
                **audit.summarize(rows, prior),
            )
            files = study.base.publish(rows, meta)
            (out / "trials.csv").write_bytes(files["trials.csv"])
            report = json.loads(files["summary.json"])
            with (
                patch.object(audit, "prior_rows", return_value=prior),
                patch.object(audit, "_published", return_value=report),
            ):
                self.assertTrue(audit.verify(tmp)["criterion_met"])
                report["criterion_met"] = False
                with self.assertRaises(ValueError):
                    audit.verify(tmp)
