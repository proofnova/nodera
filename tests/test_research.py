"""An experiment can fail, and its trace must still survive a repeat."""

import csv
import hashlib
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import academy, gateway, research
from nodera.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "reports/research"
NOTE = ROOT / "examples/learning-notebook.json"


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.proposal = academy.review(academy.read(NOTE), academy.catalog())
        self.plan = research.register(self.proposal, "waiting generations", "lower", 8)

    def pairs(self, name, rows):
        p = self.tmp / name
        with p.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["pair", "control", "candidate"])
            for i, (a, b) in enumerate(rows):
                writer.writerow([f"{name}-{i}", a, b])
        return p

    def call(self, *args, code=0):
        stdout, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["nodera", "research", *map(str, args)]),
            redirect_stdout(stdout),
            redirect_stderr(err),
        ):
            try:
                rc = main()
            except SystemExit as exc:
                rc = exc.code
        self.assertEqual(rc, code, err.getvalue())
        return json.loads(stdout.getvalue()) if code == 0 else err.getvalue()

    def test_cli_reproduces_nontrivial_history_and_refuses_overwrite(self):
        plan, first, second = [self.tmp / n for n in ("p", "one", "two")]
        self.assertEqual(
            self.call(
                "register",
                NOTE,
                "--metric",
                "32개 해결 전 대기 세대 수, 최대 12",
                "--goal",
                "lower",
                "--pairs",
                64,
                "--comparisons",
                4,
                "--out",
                plan,
            )["outcome"],
            "planned",
        )
        self.call("record", plan, DEMO / "paired-1.csv", "--out", first)
        result = self.call("record", first, DEMO / "paired-2.csv", "--out", second)
        self.assertEqual(result["outcome"], "repeated_support")
        self.assertEqual(result["threshold"], 0.0125)
        self.assertEqual(result, self.call("verify", second))
        self.assertEqual(second.read_bytes(), (DEMO / "learning-record.json").read_bytes())
        self.call("record", first, DEMO / "paired-2.csv", "--out", second, code=2)
        self.assertEqual(len(academy.read(first)["studies"]), 1)
        self.call("record", first, DEMO / "paired-1.csv", "--out", self.tmp / "bad", code=2)
        self.assertFalse((self.tmp / "bad").exists())

    def test_a_counterexample_cannot_disappear_from_a_successful_follow_up(self):
        a = self.pairs("ws", [(1, 0)] * 8)
        b = self.pairs("ls", [(0, 1)] * 8)
        first = research.record_evidence(self.plan, b)
        second = research.record_evidence(first, a)
        self.assertEqual(research.status(first)["outcome"], "opposes")
        self.assertEqual(research.status(second)["outcome"], "mixed")
        self.assertEqual(len(first["studies"]), 1)
        self.assertEqual(self.plan["studies"], [])
        self.assertEqual(research.status(second)["studies"][1]["sign_p"], 2 / 256)
        with self.assertRaises(ValueError):
            research.record_evidence(second, b)

    def test_exact_sign_and_mean_must_agree(self):
        self.assertEqual(research.paired([(1, 1)] * 12, "higher")["sign_p"], 1)
        pairs = [(0, 1)] * 6 + [(0, 0)] * 2
        self.assertEqual(research.paired(pairs, "higher")["sign_p"], 1 / 32)
        self.assertEqual(research.paired(pairs, "higher")["result"], "supports")
        self.assertEqual(research.paired(pairs, "higher", 4)["result"], "inconclusive")
        self.assertEqual(research.paired([(0, 1)] * 20 + [(100, 0)], "higher")["result"], "inconclusive")
        for bad in (True, 0, 1025):
            with self.assertRaises(ValueError):
                research.register(self.proposal, "some metric", "lower", 8, bad)

    def test_duplicate_or_ambiguous_observations_never_count(self):
        for bad in ("NaN", "Inf", "4e5", "0x01", "1.0000000009", "=2+2", "10000000000000"):
            with self.assertRaises(ValueError):
                research.record_evidence(self.plan, self.pairs("bad", [(1, bad)] * 8))
        p = self.pairs("few", [(2, 1)] * 7)
        with self.assertRaises(ValueError):
            research.record_evidence(self.plan, p)
        p.write_text("pair,control,candidate\n" + "aa,1,2\n" * 8)
        with self.assertRaises(ValueError):
            research.record_evidence(self.plan, p)
        p.write_text("pair,control,candidate,extra\n" + "aa,1,2,x\n" * 8)
        with self.assertRaises(ValueError):
            research.record_evidence(self.plan, p)

    def test_changed_metric_p_values_sources_and_unchanged_gap_tampering(self):
        data = research.record_evidence(self.plan, self.pairs("data", [(1, 0)] * 8))
        for key in ("metric", "p", "source", "offset", "schema", "pairs", "count"):
            r = deepcopy(data)
            if key == "metric":
                r["plan"]["metric"] = "other"
            if key == "p":
                r["studies"][0]["sign_p"] = 0
            if key == "source":
                r["plan"]["proposal"]["sources"][0]["url"] = "https://example.org/"
            if key == "offset":
                r["studies"][0]["observations"][0].update(control="2", candidate="1")
            if key == "schema":
                r["schema_version"] = True
            if key == "pairs":
                r["plan"]["pairs"] = 8.0
            if key == "count":
                r["studies"] *= 2
            with self.assertRaises(ValueError):
                research.verify(r)

    def test_curated_mcp_search_has_no_network_or_private_file_argument(self):
        rpc = gateway._MCP(None)
        rpc.phase = "ready"
        with (
            patch.object(academy, "crossref", side_effect=AssertionError),
            patch.object(academy, "read", side_effect=AssertionError),
        ):

            def call(name, **args):
                return rpc.request("tools/call", dict(name=name, arguments=args))["structuredContent"][
                    "items"
                ]

            self.assertTrue(any(r["id"] == "usgs-streamflow" for r in call("search_research", query="water")))
            linked = call("connect_research", id="usgs-streamflow")
            self.assertTrue(all(r["source"]["field"] != "natural" for r in linked))
            with self.assertRaises(ValueError):
                call("search_research", query="water", library="local.json")

    def test_learning_cli_recounts_all_outcomes_and_uses_the_fixed_library(self):
        proposal = self.call("induce", ROOT / "examples/panel-question.json", "--learn")
        self.assertEqual(proposal["proposals"][0]["output"], [[5, 3, 1], [1, 6, 2]])
        report = self.call("audit", "--learning", "--check", ROOT / "reports")
        self.assertEqual({name for name, r in report.items() if r["criterion_met"]}, {"workshop", "paired"})
        self.assertEqual(len(report), 5)
        self.call("audit", "--learning", "--teaching", "--check", ROOT / "reports", code=2)

    def test_descriptive_ranks_do_not_substitute_the_agent_for_the_program(self):
        data = self.call("audit", "--benchmarks", "--check", ROOT / "reports")
        self.assertEqual(data["registered"], {"decisions": True, "reasoning": False})
        methods = data["comparisons"]
        self.assertEqual(methods["allocation_program"]["all"]["lower"], 20)
        self.assertEqual(methods["allocation_program"]["low"]["tied"], 5)
        self.assertFalse(methods["matrix_program"]["all"]["above_mean"])
        totals = methods["matrix_agent"]["all"]
        self.assertEqual((totals["lower"], totals["tied"], totals["higher"]), (398, 1, 1))
        self.assertTrue(totals["above_p95"])
        self.assertFalse(totals["above_max"])
        self.call("audit", "--benchmarks", "--progress", "--check", ROOT / "reports", code=2)

    def test_complete_progress_audit_and_inherited_example(self):
        data = self.call("audit", "--progress", "--check", ROOT / "reports")
        self.assertEqual((data["index"]["studies"], data["index"]["passed"]), (53, 30))
        self.assertTrue(data["reconsider"]["all_repaired"])
        proposal = self.call("induce", ROOT / "examples/hinge.json", "--inherit")
        self.assertEqual(proposal["proposals"][0]["rule"], "repair/hinge")

    def test_transfer_studies_are_separate_and_runnable(self):
        data = self.call("audit", "--progress", "--check", ROOT / "reports")
        self.assertEqual(data["advice"]["conditions"]["unlimited"]["losses"], 10)
        self.assertEqual(data["strings"]["primary"]["gained"], 6)
        self.assertFalse(data["concepts"]["criterion_met"])
        self.assertTrue(data["deliberate"]["criterion_met"])
        self.assertFalse(data["deliberate"]["repeat_met"])
        self.assertEqual(data["deliberate"]["mini"]["vs_fallback"]["lost"], 2)
        fields = self.call("fields", ROOT / "examples/fields.json")
        self.assertEqual(fields["proposal"]["output"], "GARDEN-137")
        self.assertFalse(fields["graded"])
        query = ROOT / "examples/review.json"
        ballot = self.call("induce", query, "--review")
        self.assertEqual(ballot["review"], [[0, 0, 3, 3, 3, 0, 0]])
        self.assertEqual(
            ballot["previous"], self.call("induce", query, "--structure")["proposals"][0]["output"]
        )
        self.call("induce", query, "--structure", "--review", code=2)
        self.call("fields", query, code=2)

    def test_bundled_study_index_preserves_protocols_evidence_and_failures(self):
        result = self.call("findings")
        rpc = gateway._MCP(None)
        rpc.phase = "ready"
        with (
            patch.object(academy, "read", side_effect=AssertionError),
            patch.object(academy, "crossref", side_effect=AssertionError),
        ):
            output = rpc.request("tools/call", dict(name="list_studies", arguments={}))
            self.assertEqual(output["structuredContent"], result)
            with self.assertRaises(ValueError):
                rpc.request("tools/call", dict(name="list_studies", arguments={"path": "file"}))
        data = {r["id"]: r for r in result["items"]}
        self.assertEqual(len(result["items"]), 53)
        self.assertEqual(
            set(data),
            {
                "learning",
                "ledger",
                "route",
                "history",
                "relay",
                "confirmation",
                "transfer",
                "alphabet",
                "panel",
                "induction",
                "refinement",
                "partnership",
                "synthesis",
                "council",
                "novel",
                "unseen",
                "repertoire",
                "teaming",
                "apprentice",
                "revision",
                "generalization",
                "workshop",
                "bounds",
                "blindfold",
                "paired",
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
            },
        )
        self.assertEqual(data["ledger"]["follows"], "learning")
        self.assertEqual(
            [k for k, v in data.items() if v["criterion_met"]],
            [
                "route",
                "confirmation",
                "alphabet",
                "partnership",
                "synthesis",
                "council",
                "novel",
                "repertoire",
                "teaming",
                "apprentice",
                "revision",
                "workshop",
                "paired",
                "inheritance",
                "skills",
                "remaining",
                "reconsider",
                "advice",
                "strings",
                "deliberate",
                "tutoring",
                "transmission",
                "measurements",
                "scalinglaw",
                "frontierclock",
                "replication",
                "batches",
                "socketpool",
                "decisions",
                "sustained",
            ],
        )
        self.assertEqual(data["relay"]["follows"], "ledger")
        self.assertEqual(data["confirmation"]["follows"], "relay")
        self.assertEqual(data["transfer"]["follows"], "history")
        self.assertEqual(data["refinement"]["follows"], "panel")
        self.assertEqual(data["panel"]["follows"], "route")
        self.assertEqual(data["induction"]["follows"], "alphabet")
        self.assertEqual(data["synthesis"]["follows"], "induction")
        self.assertEqual(data["partnership"]["follows"], "induction")
        self.assertEqual(data["council"]["follows"], "partnership")
        self.assertEqual(data["repertoire"]["follows"], "unseen")
        self.assertEqual(data["teaming"]["follows"], "council")
        self.assertEqual(data["apprentice"]["follows"], "repertoire")
        self.assertEqual(data["revision"]["follows"], "apprentice")
        self.assertEqual(data["generalization"]["follows"], "revision")
        self.assertEqual(data["workshop"]["follows"], "generalization")
        self.assertEqual(data["bounds"]["follows"], "generalization")
        self.assertEqual(data["blindfold"]["follows"], "workshop")
        self.assertEqual(data["paired"]["follows"], "blindfold")
        self.assertEqual(data["inheritance"]["follows"], "paired")
        self.assertEqual(data["skills"]["follows"], "inheritance")
        self.assertEqual(data["ensemble"]["follows"], "transfer")
        self.assertEqual(data["tours"]["follows"], "refinement")
        self.assertEqual(data["remaining"]["follows"], "inheritance")
        self.assertEqual(data["reconsider"]["follows"], "remaining")
        self.assertEqual(data["workers"]["follows"], "frontierclock")
        self.assertEqual(data["batches"]["follows"], "workers")
        self.assertEqual(data["replication"]["follows"], "vintages")
        self.assertEqual(data["circuits"]["follows"], "tours")
        self.assertEqual(data["fleet"]["follows"], "socketpool")
        self.assertEqual(data["sustained"]["follows"], "fleet")
        self.assertEqual(data["decisions"]["follows"], "circuits")
        self.assertEqual(data["reasoning"]["follows"], "induction")
        base = "https://github.com/proofnova/nodera/blob/"
        for name, entry in data.items():
            self.assertTrue(entry["limits"] and entry["next_question"])
            self.assertTrue(set(entry["source_ids"]) <= {r["id"] for r in academy.catalog()})
            url = entry["evidence"]
            self.assertTrue(url.startswith(base + "main/reports/"))
            raw = (ROOT / url.removeprefix(base + "main/")).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), entry["evidence_sha256"])
            report = json.loads(raw)
            self.assertIs(report["criterion_met"], entry["criterion_met"])
            path = f"docs/{name}-protocol.md"
            self.assertEqual(entry["protocol"], base + report["protocol_commit"] + "/" + path)
            plan = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(plan).hexdigest(), entry["protocol_sha256"])

    def test_shipped_atlas_derives_only_from_current_curated_sources(self):
        self.assertEqual((DEMO / "atlas.html").read_text(), academy.render(academy.catalog()))
        self.assertEqual(academy.read(DEMO / "learning-record.json")["plan"]["proposal"], self.proposal)

    def test_original_study_retains_an_inconclusive_replication_and_bounded_wait(self):
        report = academy.read(ROOT / "reports/evidence/learning.json")
        self.assertEqual(report["protocol_commit"], research.PROTOCOL)
        self.assertFalse(report["criterion_met"])
        for cohort, start in zip(report["cohorts"], research.COHORTS, strict=True):
            rows = cohort["observations"]
            self.assertEqual(research.milestone(start), rows[0])
            self.assertEqual(research.learning_cohort(start, rows), cohort)
            for r in rows:
                for a in ("shared", "isolated"):
                    expected = next((i for i, n in enumerate(r[a]["solved"]) if n >= 32), 12)
                    self.assertEqual(r[a]["wait"], expected)
        self.assertEqual([s["comparison"]["result"] for s in report["cohorts"]], ["supports", "inconclusive"])
