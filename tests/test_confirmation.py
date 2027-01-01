"""Cross-check the holdout without using the experiment's summarizer or paired test."""

import csv
import hashlib
import json
import shutil
import unittest
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import confirmation, relay

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "confirmation"


def fair_signs(wins, losses):
    # Compute probabilities by successive terms, including both tails up to the observed count.
    n = wins + losses
    mass = Fraction(1, 2**n)
    total = mass
    for k in range(1, min(wins, losses) + 1):
        mass = mass * (n - k + 1) / k
        total += mass
    return min(1, 2 * total)


class ConfirmationTests(unittest.TestCase):
    def test_frozen_implementation_and_endpoints(self):
        confirmation._engine_check()
        protocol = (ROOT / "docs" / "confirmation-protocol.md").read_text()
        self.assertIn(confirmation.ENGINE, protocol)
        self.assertEqual(confirmation.PROTOCOL, "14230e0658c671497e1c349affa9921158017fb0")
        with patch.object(confirmation, "ENGINE", "0" * 64), self.assertRaises(ValueError):
            confirmation.run(1, check=REPORT)
        with self.assertRaises(ValueError):
            confirmation.run(0, check=REPORT)
        with self.assertRaises(ValueError):
            confirmation.run(2, out=REPORT)

    def test_every_decision_recomputed_directly_from_cumulative_counts(self):
        summary = json.loads((REPORT / "summary.json").read_text())
        digest = hashlib.sha256((REPORT / "trials.csv").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(summary["trials_sha256"], digest)
        self.assertEqual(summary["threshold"], 0.05 / 16)
        self.assertEqual(summary["minimum_mean_gain"], 0.1)
        decisions = []
        with (REPORT / "trials.csv").open(newline="") as file:
            reader = csv.DictReader(file)
            for start, block in zip((110001, 120001, 130001, 140001), summary["cohorts"], strict=True):
                family = "layered" if start < 130000 else "mixed"
                self.assertEqual((block["family"], block["first_seed"]), (family, start))
                waits = {name: [] for name in ("relay", "original", "ledger")}
                for seed in range(start, start + 256):
                    first = set()
                    for name in waits:
                        row = next(reader)
                        self.assertEqual((row["family"], row["seed"], row["arm"]), (family, str(seed), name))
                        counts = [int(row[f"g{i}"]) for i in range(1, 13)]
                        first.add(counts[0])
                        self.assertTrue(0 <= counts[0] <= counts[-1] <= 64)
                        self.assertEqual(counts, sorted(counts))
                        wait = sum(n < 32 for n in counts)
                        self.assertEqual(int(row["wait"]), wait)
                        waits[name].append(wait)
                    self.assertEqual(len(first), 1)
                for name, values in waits.items():
                    self.assertEqual(block["arms"][name]["misses"], values.count(12))
                    self.assertEqual(block["arms"][name]["mean_wait"], sum(values) / 256)
                for control in ("original", "ledger"):
                    stats = block["comparisons"][control]
                    gains = [a - b for a, b in zip(waits[control], waits["relay"], strict=True)]
                    wins, losses = sum(x > 0 for x in gains), sum(x < 0 for x in gains)
                    p = fair_signs(wins, losses)
                    self.assertEqual(
                        [stats[k] for k in ("improved", "tied", "worse")], [wins, gains.count(0), losses]
                    )
                    self.assertEqual(float(p), stats["sign_p"])
                    self.assertEqual(sum(gains) / 256, stats["mean_gain"])
                    passed = (
                        wins > losses
                        and p <= Fraction(1, 320)
                        and sum(gains) * 10 >= 256
                        and waits["relay"].count(12) <= waits[control].count(12)
                    )
                    self.assertEqual(stats["passes"], passed)
                    decisions.append(passed)
                self.assertEqual(block["criterion_met"], all(decisions[-2:]))
            self.assertIsNone(next(reader, None))
        self.assertEqual(summary["criterion_met"], all(decisions))
        self.assertEqual(decisions, [True] * 8)

    def test_replay_fresh_seeds_and_keep_the_failed_earlier_study_separate(self):
        record = confirmation.load(REPORT)
        earlier = relay.load(ROOT / "reports" / "relay")
        self.assertFalse(earlier["criterion_met"])
        prior = {r["seed"] for c in earlier["cohorts"] for r in c["observations"]}
        for c in record["cohorts"]:
            self.assertTrue(prior.isdisjoint(r["seed"] for r in c["observations"]))
            row = c["observations"][-1]
            self.assertEqual(relay.simulate(c["family"], row["seed"], True), row)
        with TemporaryDirectory() as directory:
            target = Path(directory) / "study"
            confirmation.publish(record, target)
            self.assertEqual(record, confirmation.load(target))
            with self.assertRaises(ValueError):
                confirmation.publish(record, target)

    def test_significance_alone_cannot_pass(self):
        def trace(wait):
            return dict(wait=wait, repeats=0, solved=[0] * wait + [32] * (12 - wait))

        rows = [dict(seed=110001 + i, relay=trace(1), ledger=trace(2), original=trace(2)) for i in range(256)]
        for i in range(25, 256):
            rows[i]["ledger"] = trace(1)

        def assess():
            return confirmation._block("layered", 110001, rows)["comparisons"]["ledger"]

        self.assertEqual(assess()["result"], "supports")
        self.assertFalse(assess()["passes"])
        rows[25]["ledger"] = trace(2)
        self.assertTrue(assess()["passes"])
        for i in range(256):
            rows[i]["ledger"] = trace(2)
        rows[0]["relay"] = trace(12)
        self.assertFalse(assess()["misses_not_increased"])
        self.assertFalse(assess()["passes"])

    def test_modified_trial_decision_or_coverage_is_not_a_replay(self):
        with TemporaryDirectory() as directory:
            dest = Path(directory)
            original = (REPORT / "trials.csv").read_text()
            rows = original.splitlines(keepends=True)
            shutil.copy(REPORT / "summary.json", dest)
            for data in ("".join(rows[:-1]), original + rows[1], original.replace("110001", "110002", 1)):
                (dest / "trials.csv").write_text(data)
                with self.assertRaises(ValueError):
                    confirmation.load(dest)
            shutil.copy(REPORT / "trials.csv", dest)
            summary = json.loads((dest / "summary.json").read_text())
            changed = deepcopy(summary)
            changed["cohorts"][0]["comparisons"]["original"]["sign_p"] = 0
            (dest / "summary.json").write_text(json.dumps(changed))
            with self.assertRaises(ValueError):
                confirmation.load(dest)
