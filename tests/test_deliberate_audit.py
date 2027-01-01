"""Invented predictions exercise the review study without running a benchmark solver."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import deliberate_audit as audit
from tools import study_deliberate as study

GOOD, BAD, OTHER = "a" * 64, "b" * 64, "c" * 64


def _answer(row, method, status, sha):
    row[method] = status
    row[method + "_sha256"] = sha


def _cases():
    rows, prior = [], []
    sizes = [2] * 5 + [3] * 82 + [4] * 46 + [5] * 11 + [6] * 3 + [7, 8]
    old, hashes = "miss|hit|hit", "|".join((BAD, GOOD, GOOD))
    for i in range(1210):
        split = "linear" if i < 615 else "long" if i < 901 else "mini" if i < 1050 else "concepts"
        repeated = split == "concepts"
        states, digests = (old, hashes) if repeated else ("miss", BAD)
        row = dict(
            split=split,
            task=str(i + 1),
            file_sha256=f"{i + 2000:064x}",
            prompt_sha256=f"{i:064x}",
            demos=str(sizes[i - 901] if split == "mini" else 3),
            inputs="3" if repeated else "1",
            previous_ranks="2|1|1" if repeated else "-",
            previous_candidates_sha256=OTHER if repeated else "-",
            **dict.fromkeys(audit.MODES, states),
            **dict.fromkeys((k + "_sha256" for k in audit.MODES), digests),
        )
        if repeated:
            prior.append(
                dict(
                    group=f"group{i // 10}",
                    ranks="2|1|1",
                    counts="2|1|1",
                    predictions_sha256=OTHER,
                    **{k: row[k] for k in ("file_sha256", "prompt_sha256", "demos")},
                )
            )
        if split == "long":
            _answer(row, "previous", "na", "-")
            _answer(row, "fallback", "na", "-")
            _answer(row, "review", "hit", GOOD)
        if i in (0, 901):
            _answer(row, "review", "hit", GOOD)
        if i in (1050, 1051, 1060):
            _answer(row, "review", "hit|hit|hit", "|".join([GOOD] * 3))
        rows.append(row)
    return rows, prior


def _task():
    return dict(
        train=[dict(input=[[i]], output=[[i + 1]]) for i in range(3)],
        test=[dict(input=[[4]], output=[[5]])],
        uuid="private identifier",
    )


class DeliberateAuditTests(unittest.TestCase):
    def test_compatible_shape_and_prompt_key_do_not_use_targets_or_order(self):
        task = _task()
        key = study.study_unseen._key(task)
        self.assertEqual(study._prompt(task), key)
        task["train"].reverse()
        task["test"][0]["output"] = [[0] * 90]
        self.assertEqual(study._classify(task, "linear"), "linear")
        self.assertEqual(study._prompt(task), key)
        demos, queries = study.previous._request(task)
        self.assertEqual(queries, [[[4]]])
        self.assertEqual(demos[0], ([[2]], [[3]]))
        task["train"][0]["output"] = [[0] * 31]
        self.assertEqual(study._classify(task, "linear"), "long")
        task["test"][0]["input"] = [[0] * 129]
        with self.assertRaises(ValueError):
            study._classify(task, "linear")

    def test_no_pooled_rescue_or_credit_for_long_rows(self):
        rows, prior = _cases()
        result = audit.summarize(rows, prior)
        self.assertTrue(result["criterion_met"])
        self.assertTrue(result["repeat_met"])
        self.assertEqual(
            result["long"],
            dict(tasks=286, inputs=286, review=dict(solved=286, hits=286, abstentions=0, invalid=0)),
        )
        _answer(rows[901], "review", "miss", OTHER)
        result = audit.summarize(rows, prior)
        self.assertEqual(result["mini"]["vs_fallback"]["changed"], 1)
        self.assertEqual(result["mini"]["vs_fallback"]["gained"], 0)
        self.assertFalse(result["criterion_met"])
        self.assertTrue(result["repeat_met"])

    def test_net_gain_and_individual_regressions_are_separate(self):
        rows, prior = _cases()
        _answer(rows[1090], "review", "hit|hit|miss", "|".join((GOOD, GOOD, BAD)))
        stats = audit.summarize(rows, prior)
        self.assertEqual(
            stats["concepts"]["vs_previous"],
            dict(changed=5, gained=3, lost=0, gained_inputs=4, lost_inputs=1),
        )
        self.assertFalse(stats["repeat_met"])
        self.assertTrue(stats["criterion_met"])
        _answer(rows[1], "previous", "abstain", "-")
        _answer(rows[1], "fallback", "hit", GOOD)
        stats = audit.summarize(rows, prior)
        self.assertEqual(stats["linear"]["vs_previous"]["lost"], 0)
        self.assertEqual(stats["linear"]["vs_fallback"]["lost"], 1)
        self.assertFalse(stats["criterion_met"])

    def test_repeat_needs_gains_across_two_groups(self):
        rows, prior = _cases()
        for mode in ("review", "review_sha256"):
            rows[1052][mode], rows[1060][mode] = rows[1060][mode], rows[1052][mode]
        result = audit.summarize(rows, prior)
        self.assertEqual(result["concepts"]["review"]["solved"], 3)
        self.assertEqual(len(result["gained_groups"]), 1)
        self.assertFalse(result["repeat_met"])

    def test_missing_or_invalid_predictions_and_disabled_baselines(self):
        task = _task()
        row = study._score(
            1, ("linear", BAD, task), ([dict(previous=None, fallback=[[True]], review=[[5]])], None)
        )
        self.assertEqual((row["previous"], row["fallback"], row["review"]), ("abstain", "invalid", "hit"))
        self.assertNotIn("private identifier", json.dumps(row))
        self.assertNotIn("[[5]]", json.dumps(row))
        with self.assertRaises(ValueError):
            study._score(1, ("long", BAD, task), ([dict(previous=[[1]], fallback=None, review=None)], None))
        task["test"] *= 3
        choices = [[dict(output=[[4]]), dict(output=[[5]])]] * 3
        guesses = [dict(previous=[[4]], fallback=[[4]], review=[[5]])] * 3
        row = study._score(1, ("concepts", BAD, task), (guesses, choices))
        self.assertEqual(row["previous_ranks"], "2|2|2")
        self.assertEqual(row["review"], "hit|hit|hit")
        guesses[0]["previous"] = [[5]]
        with self.assertRaises(ValueError):
            study._score(1, ("concepts", BAD, task), (guesses, choices))

    def test_reject_duplicate_prompt_reassigned_data_displaced_baselines_and_bad_ranks(self):
        rows, prior = _cases()
        for i, change in (
            (0, dict(prompt_sha256=rows[1]["prompt_sha256"])),
            (1, dict(task="1")),
            (1, dict(fallback_sha256=OTHER)),
            (1, dict(review="hit")),
            (1, dict(review_sha256="-")),
            (1, dict(review="invalid|miss")),
            (1, dict(review="unknown")),
            (1, dict(extra="data")),
            (615, dict(fallback="abstain")),
            (901, dict(demos="3")),
            (1050, dict(previous_ranks="0|1|1")),
            (1050, dict(previous_candidates_sha256=BAD)),
            (1050, dict(review_sha256="|".join((GOOD, BAD, GOOD)))),
        ):
            altered = rows.copy()
            altered[i] = rows[i] | change
            with self.subTest(i=i, change=change), self.assertRaises(ValueError):
                audit.summarize(altered, prior)
        with self.assertRaises(ValueError):
            audit.summarize(rows[:-1], prior)

    def test_offline_recount_and_rejection_of_modified_totals_or_file(self):
        rows, prior = _cases()
        root = Path(self.enterContext(TemporaryDirectory()))
        out = root / "deliberate"
        out.mkdir()
        metadata = audit.metadata("d" * 40, {name: GOOD for name in study.PINS})
        files = study.base.publish(rows, metadata | audit.summarize(rows, prior))
        report = json.loads(files["summary.json"])
        table = out / "trials.csv"
        table.write_bytes(files["trials.csv"])
        with (
            patch.object(audit, "prior_rows", return_value=prior),
            patch.object(audit, "_published", return_value=report),
        ):
            self.assertTrue(audit.verify(root)["criterion_met"])
            report["linear"]["vs_previous"]["gained"] = True
            with self.assertRaises(ValueError):
                audit.verify(root)
            table.write_bytes(files["trials.csv"] + b"\n")
            with self.assertRaisesRegex(ValueError, "published file changed"):
                audit.verify(root)
