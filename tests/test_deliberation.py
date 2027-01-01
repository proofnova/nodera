"""Only humans may approve a change, and every village should be visible in a proposal."""

import json
import os
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import basin, commons, deliberation
from tests.test_basin import ROOT, config

EXAMPLE = ROOT / "reports/commons/example"
DRAFT = ROOT / "examples/charter.json"


class CouncilTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = commons.verify(EXAMPLE)

    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))

    def proposal(self, **changes):
        p = self.directory / "draft.json"
        p.write_text(json.dumps(dict(basin.DEFAULT, **changes)))
        return p

    def test_a_gain_in_total_water_hides_one_village_loss(self):
        original = deepcopy(self.report)
        decision = deliberation.evaluate(self.report, DRAFT)
        self.assertEqual(decision["current"]["unmet"], 346)
        self.assertEqual(decision["candidate"]["unmet"], 336)
        self.assertEqual(decision["worse_off"], [6])
        self.assertEqual(decision["decision"], "hold")
        self.assertFalse(decision["applied"])
        self.assertEqual(original, self.report)
        self.assertIn("37 → 40  ↑ 악화", deliberation.describe(decision))
        self.assertIn("37 → 40  ↑ worse", deliberation.describe(decision, "en"))
        self.assertEqual(
            decision["candidate"],
            deliberation._outcome(
                commons.simulate(
                    config(charters=[dict(generation=1, rules=dict(basin.DEFAULT, reserve=0))]), 12
                )["timeline"]
            ),
        )

    def test_proposal_uses_only_the_first_half_and_preserves_all_human_rights(self):
        rules = dict(basin.DEFAULT, withhold=[1, 2], priority=3, minimum=75, reserve=3)
        report = commons.simulate(config(charters=[dict(generation=1, rules=rules)], trials=6), 9)
        result = deliberation.evaluate(report)
        self.assertEqual((result["training"], result["start"], result["end"]), (4, 5, 9))
        other = deepcopy(report)
        for row in other["timeline"][4:]:
            for v in row["commons"]["villages"]:
                v["captured"] = 0
        self.assertEqual(result["candidate_rules"], deliberation.evaluate(other)["candidate_rules"])
        self.assertGreaterEqual(result["candidate_rules"]["reserve"], 3)
        self.assertEqual(dict(result["candidate_rules"], reserve=3), rules)
        self.assertEqual(
            result["current"]["unmet"], sum(r["commons"]["unmet"] for r in report["timeline"][4:])
        )
        self.assertFalse(result["applied"])

    def test_human_comparison_starts_at_the_most_recent_change_and_uses_real_stocks(self):
        cfg = config(trials=4)
        cfg["charters"].append(dict(generation=5, rules=dict(basin.DEFAULT, sharing=False)))
        report = commons.simulate(cfg, 7)
        with self.assertRaisesRegex(ValueError, "four"):
            deliberation.evaluate(report)
        result = deliberation.evaluate(report, DRAFT)
        self.assertEqual((result["start"], result["end"]), (5, 7))
        self.assertEqual(result["current"]["sent"], 0)
        self.assertIn("off → on", deliberation.describe(result, "en"))
        alt = deepcopy(cfg)
        alt["charters"][-1]["rules"] = dict(basin.DEFAULT, reserve=0)
        rows = commons.simulate(alt, 7)["timeline"]
        self.assertEqual(result["candidate"], deliberation._outcome(rows[4:]))

    @staticmethod
    def simple(needs, weather):
        cfg = config(villages=3)
        rows = []
        for g, captured in enumerate(weather, 1):
            towns = [
                dict(id=i, need=need, opening=0, rain=180, captured=x)
                for i, (need, x) in enumerate(zip(needs, captured, strict=True), 1)
            ]
            rows.append(dict(generation=g, commons=dict(villages=towns), rules=basin.DEFAULT))
        return dict(config=cfg, timeline=rows)

    def test_lower_worst_coverage_is_detected_even_if_both_floor_to_fifty_percent(self):
        report = self.simple([71, 70, 80], [[36, 35, 89], [80, 45, 80]])
        result = deliberation.evaluate(report, self.proposal(reserve=0, minimum=0, priority=1))
        self.assertEqual(result["current"]["worst"], result["candidate"]["worst"])
        self.assertEqual(result["worse_off"], [])
        self.assertLess(result["candidate"]["unmet"], result["current"]["unmet"])
        self.assertIn("50.70% → 50.00%", deliberation.describe(result))
        self.assertEqual(result["decision"], "hold")

    def test_a_strict_improvement_still_requires_human_review(self):
        report = self.simple([10, 10, 10], [[18, 6, 6]])
        result = deliberation.evaluate(report, DRAFT)
        self.assertEqual(result["decision"], "consider")
        self.assertFalse(result["applied"])
        self.assertEqual(result["candidate"]["unmet"], 0)
        self.assertEqual(deliberation.evaluate(report, self.proposal())["decision"], "hold")

    def cli(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-m", "nodera", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            env=dict(os.environ, NODERA_SHARE_CONFIG="", NODERA_DATABASE_URL=""),
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_read_only_command_does_not_trust_edited_public_history(self):
        path = self.directory / "commons.json"
        path.write_bytes((EXAMPLE / "commons.json").read_bytes())
        before = path.read_bytes()
        output = self.cli("council", path, "--charter", DRAFT, "--json").stdout
        self.assertEqual(json.loads(output), deliberation.evaluate(self.report, DRAFT))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.directory.iterdir()), [path])
        data = json.loads(before)
        data["timeline"][0]["commons"]["unmet"] += 1
        path.write_text(json.dumps(data))
        result = self.cli("council", path, "--json", code=2)
        self.assertIn("does not reproduce", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_cli_local_inbox_gets_a_new_verified_brief_after_extension(self):
        config = self.directory / "local.toml"
        config.write_text('inbox="messages"\nautomatic=false\n')
        run = self.directory / "river"
        args = ("--share-config", config)
        result = self.cli(
            "commons",
            "--store",
            "sqlite",
            "--villages",
            "3",
            "--trials",
            "2",
            "--generations",
            "2",
            "--out",
            run,
            *args,
        )
        self.assertNotIn("failed", result.stderr)
        first = (run / "brief.ko.md").read_bytes()
        self.assertTrue((run / "brief.en.md").exists())
        path = self.directory / "messages" / "index.html"
        self.assertIn("org.nodera.commons.brief", path.read_text())
        self.cli("resume-commons", run, "--extend", "2", *args)
        self.assertEqual(path.read_text().count("org.nodera.commons.brief"), 2)
        self.assertNotEqual((run / "brief.ko.md").read_bytes(), first)
        self.assertIn("4/4", self.cli("status", run).stdout)
        self.assertIn("4 generations", self.cli("verify-commons", run).stdout)
