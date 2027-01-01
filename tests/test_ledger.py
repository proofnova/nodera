import csv
import io
import random
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import academy, commons, frontier, ledger, loom, protection

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "reports/evidence"


class LedgerTests(unittest.TestCase):
    def test_planner_exhausts_unseen_before_repeats_even_across_length_bands(self):
        lengths = {"a": 1, "b": 1, "c": 5, "d": 65536}
        seen = {("a", "a"), ("b", "c")}
        order = ledger.schedule(lengths, seen, 10, random.Random(2))
        self.assertEqual(len(order), 10)
        self.assertEqual(len(set(order[:9])), 9)
        self.assertEqual(set(order[7:9]), seen)
        self.assertEqual(set(order[:4]), {("a", "b"), ("b", "a"), ("b", "b"), ("c", "c")})
        self.assertTrue(all("d" not in pair for pair in order))

    def test_verified_ledger_can_pass_tools_into_an_unrelated_water_problem(self):
        path = EVIDENCE / "inventions.json"
        data = academy.read(path)
        self.assertEqual(data, ledger.simulate(data["seed"], export=True))
        self.assertEqual(len(data["tools"]), 64)
        self.assertEqual(len(data["attempts"]) + data["coordinated"]["repeats"], 4 * 12 * 96)
        legacy = ledger.heritage(path)
        self.assertNotIn("attempts", legacy)
        tmp = Path(self.enterContext(TemporaryDirectory()))
        with redirect_stdout(io.StringIO()):
            commons.start(tmp / "basin", protect=True, from_ledger=path, generations=3)
            with self.assertRaises(ValueError):
                commons.start(tmp / "invalid", from_ledger=path, from_frontier=path)
        report = commons.verify(tmp / "basin")
        self.assertEqual(legacy, report["config"]["heritage"])
        self.assertEqual(protection.summary(report)["losses"], 0)
        data["attempts"].pop()
        academy.save(tmp / "edited", data)
        with self.assertRaisesRegex(ValueError, "reproduce"):
            ledger.heritage(tmp / "edited")

    def test_control_is_the_unchanged_frontier_and_all_work_is_verified(self):
        cfg = dict(seed=155, societies=4, budget=96, tapestry=None)
        before = frontier.simulate(cfg, 12)
        after = ledger.simulate(cfg["seed"], export=True)
        self.assertEqual(after["original"]["solved"], [r["shared"]["solved"] for r in before["timeline"]])
        self.assertEqual(len({after[k]["solved"][0] for k in ledger.ARMS}), 1)
        _, judge, _ = loom.world(cfg["seed"])
        loom.replay(after["tools"], judge)
        for recipe in after["tools"]:
            self.assertIn([recipe["left"], recipe["right"]], after["attempts"])

    def test_preregistered_ledger_claim_and_research_records_agree(self):
        report = academy.read(EVIDENCE / "ledger-study.json")
        self.assertEqual(report["protocol_commit"], ledger.PROTOCOL)
        self.assertFalse(report["criterion_met"])
        for i, start in enumerate([40001, 50001]):
            cohort = report["cohorts"][i]
            rows = cohort["observations"]
            self.assertEqual(ledger.simulate(start), rows[0])
            self.assertEqual(ledger.summarize(start, rows), cohort)
            self.assertTrue(cohort["comparisons"]["private_logs"]["passes"])
            self.assertFalse(cohort["comparisons"]["original"]["passes"])
            with (ROOT / f"reports/research/paired-{i + 1}.csv").open() as f:
                pairs = list(csv.DictReader(f))
            self.assertEqual(
                pairs,
                [
                    dict(
                        pair=str(r["seed"]),
                        control=str(r["private_logs"]["wait"]),
                        candidate=str(r["coordinated"]["wait"]),
                    )
                    for r in rows
                ],
            )
            self.assertEqual(len(pairs), 64)
            for r in rows:
                for arm in ledger.ARMS:
                    counts = r[arm]["solved"]
                    self.assertEqual(counts, sorted(counts))
                    self.assertTrue(all(0 <= v <= 64 for v in counts))
                    self.assertEqual(r[arm]["wait"], next((g for g, n in enumerate(counts) if n >= 32), 12))
