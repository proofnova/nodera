"""Avoid mixing discovery, retrospective fixes, archive coverage, and forward claims."""

import csv
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import academy, briefs, inheritance_audit, reconsider, remaining, study_progress
from tools import build_tour_view, remaining_packets

REPORTS = Path(__file__).resolve().parents[1] / "reports"
FOLLOWUPS = (
    "inheritance",
    "skills",
    "ensemble",
    "tours",
    "remaining",
    "reconsider",
    "advice",
    "strings",
    "concepts",
    "deliberate",
    "tutoring",
    "transmission",
    "measurements",
    "adaptation",
    "elapsed",
    "vintages",
    "scalinglaw",
    "frontierclock",
    "outlook",
    "workers",
    "replication",
    "batches",
    "circuits",
    "socketpool",
    "decisions",
    "reasoning",
    "fleet",
    "sustained",
)


def table(name):
    with (REPORTS / name / "trials.csv").open(newline="") as f:
        return list(csv.DictReader(f, strict=True))


class ProgressTests(unittest.TestCase):
    def test_verified_files_and_separate_decisions(self):
        results = study_progress.verify(REPORTS)
        self.assertEqual(results["index"]["studies"], 53)
        self.assertEqual(len(results["index"]["missed"]), 23)
        self.assertFalse(results["workers"]["criterion_met"])
        self.assertTrue(results["batches"]["criterion_met"])
        self.assertFalse(results["fleet"]["criterion_met"])
        self.assertTrue(results["sustained"]["criterion_met"])
        self.assertEqual(results["socketpool"]["logical_jobs"], 1920)
        self.assertEqual(results["decisions"]["groups"]["all"]["program_hits"], 56)
        self.assertFalse(results["reasoning"]["criterion_met"])
        self.assertTrue(results["reasoning"]["agent_above_mean_all_blocks"])
        self.assertTrue(results["replication"]["criterion_met"])
        self.assertEqual(results["replication"]["targets"], 39)
        self.assertFalse(results["circuits"]["criterion_met"])
        self.assertEqual(results["circuit_bounds"]["integer_minima"], 15)
        self.assertTrue(results["circuit_bounds"]["majority_impossible"])
        self.assertEqual(results["circuit_bounds"]["groups"]["A"]["max_possible_wins"], 2)
        self.assertEqual(results["circuits"]["groups"]["all"]["observations"], 2820)
        self.assertTrue(results["inheritance"]["criterion_met"])
        self.assertFalse(results["inheritance"]["transfer_met"])
        self.assertEqual(results["inheritance"]["total"]["solved"], 79)
        self.assertEqual(results["skills"]["distinct_inputs"], 640)
        self.assertEqual(results["skills"]["total"]["solved"], 128)
        self.assertEqual(results["ensemble"]["passed_cells"], 7)
        self.assertFalse(results["tours"]["criterion_met"])
        self.assertEqual(results["geometry"]["strict_wins_at_most"], 2)
        self.assertEqual(results["remaining"]["solved"], 50)
        self.assertEqual(results["remaining"]["all_visits"]["first"], "19/20")
        self.assertEqual(results["remaining"]["submitted"]["attempts"], 426)
        self.assertEqual(results["reconsider"]["retained"], 50)

    def test_missing_data_duplicate_question_or_changed_assignment(self):
        prior = inheritance_audit.populations(REPORTS)
        rows = table("inheritance")
        with self.assertRaises(ValueError):
            inheritance_audit.inherited(rows[::-1], prior)
        sample = table("skills")
        sample[0]["inputs_sha256"] = sample[1]["inputs_sha256"]
        with self.assertRaises(ValueError):
            inheritance_audit.fresh(sample)
        evaluation, archive = table("remaining"), table("bounds")
        for wrong in (evaluation[:-1], evaluation[::-1], [dict(evaluation[0], author="b"), *evaluation[1:]]):
            with self.assertRaises(ValueError):
                remaining.summarize(wrong, rows, archive)
        with self.assertRaises(ValueError):
            remaining.summarize(evaluation, rows, [])

    def test_non_targets_cannot_change_and_lost_input_vetoes_repair(self):
        before = table("remaining")
        after = table("reconsider")
        self.assertFalse(reconsider.summarize(before, before)["criterion_met"])
        with self.assertRaises(ValueError):
            reconsider.summarize([dict(after[0], predictions_sha256="d" * 64), *after[1:]], before)
        after[31].update(hits="0|0", first="0", status="query_wrong")
        result = reconsider.summarize(after, before)
        self.assertIn({"label": "32", "index": 1}, result["lost_inputs"])
        self.assertFalse(result["criterion_met"])

    def test_question_packet_omits_test_key_and_metadata(self):
        task = dict(
            train=[dict(input=[[1]], output=[[2]], unknown="private")], test=[dict(input=[[3]], output=[[9]])]
        )
        names = remaining_packets.names()
        data = remaining_packets.packets({n: task for n in names.values()})
        for raw in data.values():
            self.assertEqual(len(json.loads(raw)), 18)
            for forbidden in (b".json", b"private", b"[[9]]"):
                self.assertNotIn(forbidden, raw)
            self.assertEqual(raw.count(b"[[3]]"), 18)

    def test_evidence_index_link_integrity(self):
        for change in (
            dict(follows="unknown"),
            dict(evidence_sha256="0" * 64),
            dict(protocol_sha256="1" * 64),
            dict(evidence=study_progress.BASE + "main/reports/../bad.json"),
        ):
            data = academy.findings()
            data["items"][-1].update(change)
            with patch.object(academy, "findings", return_value=data), self.assertRaises(ValueError):
                study_progress.index(REPORTS)

    def test_bilingual_aggregate_only_and_tamper_rejection(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        for name in FOLLOWUPS:
            path = folder / "summary.json"
            shutil.copyfile(REPORTS / name / "summary.json", path)
            for language in ("en", "ko"):
                text = briefs.explain(path, language)["text"]
                self.assertLessEqual(len(text), 850)
                self.assertNotIn(".json", text)
            path.write_bytes(path.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                briefs.explain(path)

    def test_route_page_matches_all_certificates_and_loads_nothing(self):
        rendered = build_tour_view.render(REPORTS)
        self.assertEqual(rendered, (REPORTS / "tours/explorer.html").read_bytes().replace(b"\r\n", b"\n"))
        self.assertEqual(rendered.count(b"<script"), 1)
        self.assertNotIn(b" src=", rendered)
        self.assertIn(b"default-src 'none'", rendered)
