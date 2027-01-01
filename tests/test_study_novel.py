"""Exercise timeout, abstention, attribution and the published two-query decision."""

import csv
import hashlib
import io
import json
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tools import study_novel as study

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "reports" / "novel"
RED = ((2,),)
BLUE = ((1,),)
CASE = {"test": [{"output": [[2]]}, {"output": [[1]]}]}


class NovelStudyTests(unittest.TestCase):
    def test_requests_omit_targets_other_query_family_and_id(self):
        pairs = [{"input": [[i] * i], "output": [[8]]} for i in range(1, 6)]
        for p in pairs[3:]:
            p["output"] = object()
        task = {"family": "secret", "id": 44, "train": pairs[:3], "test": pairs[3:]}
        expected = [(p["input"], p["output"]) for p in pairs[:3]]
        self.assertEqual(study._requests(task), [(expected, [[4] * 4]), (expected, [[5] * 5])])
        pairs[4]["input"] = pairs[0]["input"]
        with self.assertRaisesRegex(ValueError, "reused"):
            study._requests(task)

    def test_first_both_and_rule_attribution_are_distinct(self):
        added = ("", False, (RED,), "overlap_top_bottom")
        original = ("", True, (BLUE,), "identity")
        row = study._row("overlap", 1, CASE, [added, original])
        self.assertEqual(
            (row["base_first"], row["extended_first"], row["rule_gain"], row["both_target"]), (0, 1, 1, 0)
        )
        different = study._row("border", 1, CASE, [added, original])
        self.assertEqual((different["extended_first"], different["rule_gain"]), (1, 0))
        later = study._row("overlap", 1, CASE, [added, ("", False, (RED, BLUE), "overlap_top_bottom")])
        self.assertEqual(
            (later["extended_first"], later["extended_three"], later["rank_2"], later["rule_gain"]),
            (0, 1, 2, 0),
        )
        for answer, status in [
            (("", False, (), ""), "abstain"),
            (("", False, (RED,), "other"), "wrong"),
            (("timeout", False, (), ""), "timeout"),
            (("error", False, (), ""), "error"),
        ]:
            row = study._row("overlap", 1, CASE, [added, answer])
            self.assertEqual((row["extended_first"], row["extended_three"], row["status_2"]), (0, 0, status))

    def test_unconfirmed_solver_results_fail_closed_without_exception_text(self):
        for error, status in [(TimeoutError("private"), "timeout"), (ValueError("private"), "error")]:
            with patch.object(study.solver, "_predict", side_effect=error):
                self.assertEqual(study._predict(None), (status, False, (), ""))
        with patch.object(study.solver, "_predict", return_value=(True, (), None)):
            self.assertEqual(study._predict(None), ("error", False, (), ""))
        with (
            patch.object(study.solver, "_predict", return_value=(False, (RED,), "ok")),
            patch.object(study.time, "monotonic", side_effect=(0, 31)),
        ):
            self.assertEqual(study._predict(None), ("timeout", False, (), ""))
        with patch.object(study, "GENERATOR_SHA", "bad"), self.assertRaisesRegex(ValueError, "SHA-256"):
            study.generate(1)
        for jobs in (0, 17, True):
            with self.assertRaisesRegex(ValueError, "workers"):
                study.generate(jobs)

    def test_ninety_in_every_family_required_without_pooling(self):
        a = ("", False, (RED,), "tiled_shadow")
        b = ("", False, (BLUE,), "tiled_shadow")

        def records(last):
            for family in study.generator.FAMILIES:
                for i in range(1, 101):
                    hit = family != "shadow" or i <= last
                    yield study._row(family, i, CASE, [a, b if hit else a])

        for last, passes in ((89, False), (90, True)):
            report = json.loads(study._report(list(records(last)))["summary.json"])
            self.assertEqual(report["criterion_met"], passes)
            self.assertEqual(report["families"]["shadow"]["query_outcomes"]["wrong"], 100 - last)
        with self.assertRaisesRegex(ValueError, "number of cases"):
            study._report(list(records(90))[:-1])

    def test_rebuild_all_400_inputs_and_tally_the_chosen_programs(self):
        report = json.loads((PUBLISHED / "summary.json").read_bytes())
        self.assertEqual(report["protocol_commit"], "f9a10c018f39e4ca9e991860a9c75e5bf76cb798")
        self.assertEqual(report["seed_hex"], report["protocol_commit"][:16])
        study._sources()
        raw = (PUBLISHED / "trials.csv").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), report["trials_sha256"])
        table = list(csv.DictReader(io.StringIO(raw.decode("ascii"))))
        self.assertEqual((len(table), len({r["case_sha256"] for r in table})), (400, 400))
        self.assertEqual(report["distinct_task_digests"], 400)
        passes = []
        for family, prefix in [
            ("shadow", "tiled_shadow"),
            ("border", "border_motifs"),
            ("overlap", "overlap_"),
            ("detour", "detour_"),
        ]:
            rows = [r for r in table if r["family"] == family]
            self.assertEqual([int(r["number"]) for r in rows], list(range(1, 101)))
            totals = Counter()
            outcomes = Counter()
            for i, row in enumerate(rows, 1):
                task = study.generator.make_task(family, i, int(report["seed_hex"], 16))
                data = json.dumps(task, sort_keys=True, separators=(",", ":")).encode("ascii")
                self.assertEqual(hashlib.sha256(data).hexdigest(), row["case_sha256"])
                self.assertRegex(row["predictions_sha256"], r"^[0-9a-f]{64}$")
                ranks = [int(row[f"rank_{k}"]) for k in (1, 2)]
                original = [int(row[f"base_{k}"]) for k in (1, 2)]
                assigned = []
                for k in (1, 2):
                    status = row[f"status_{k}"]
                    outcomes[status] += 1
                    self.assertIn(status, study.STATUSES)
                    self.assertEqual(status == "first", ranks[k - 1] == 1)
                    self.assertEqual(status == "later", ranks[k - 1] in (2, 3))
                    assigned.append(not original[k - 1] and row[f"rule_{k}"].startswith(prefix))
                first = ranks == [1, 1]
                expected = dict(
                    base_first=all(original) and first,
                    base_three=all(original) and all(ranks),
                    extended_first=first,
                    extended_three=all(ranks),
                    rule_gain=first and any(assigned),
                    both_target=first and all(assigned),
                )
                for field, value in expected.items():
                    self.assertEqual(int(row[field]), int(value))
                    totals[field] += int(value)
            stats = report["families"][family]
            for field, n in totals.items():
                self.assertEqual(stats[field], n)
            self.assertEqual(Counter(stats["query_outcomes"]), outcomes)
            passes.append(totals["extended_first"] >= 90)
            self.assertEqual(stats["criterion_met"], passes[-1])
        self.assertEqual(report["criterion_met"], all(passes))
