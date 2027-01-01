"""Check paired schedules, original policy outcomes and clock arithmetic independently."""

import csv
import io
import shutil
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import elapsed, relay
from tools import study_elapsed as study

ROOT = Path(__file__).resolve().parents[1] / "reports"
TRIALS = ROOT / "elapsed" / "trials.csv"


class ElapsedTests(unittest.TestCase):
    def test_deadline_and_generation_boundaries(self):
        limit = 250_000_000
        hit = elapsed.score(limit, [32])
        self.assertEqual(hit, dict(scored_ns=limit, miss=0, reached=1, wait=0, proposals=384))
        self.assertEqual(elapsed.score(limit + 1, [31, 32])["miss"], 1)
        self.assertEqual(elapsed.score(limit + 1, [31, 32])["scored_ns"], limit)
        self.assertEqual(
            elapsed.score(1, [31] * 12), dict(scored_ns=limit, miss=1, reached=0, wait=12, proposals=4608)
        )
        self.assertEqual(elapsed.score(1, [31] * 11 + [32])["wait"], 11)
        for counts in ([], [31], [32, 33], [28, 27, 32], [-1, 32], [65], [1] * 13):
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                elapsed.score(1, counts)

    def test_paired_order_and_two_repetitions(self):
        order = list(elapsed.schedule())
        self.assertEqual(len(order), 512)
        for i in range(64):
            expected = (
                ["ledger", "relay", "relay", "ledger"]
                if i % 2 == 0
                else ["relay", "ledger", "ledger", "relay"]
            )
            for j, (name, start) in enumerate((("layered", 210001), ("mixed", 220001))):
                index = 8 * i + 4 * j
                block = order[index : index + 4]
                self.assertEqual([r[-1] for r in block], expected)
                self.assertEqual([(f, s) for f, s, *_ in block], [(name, start + i)] * 4)
                self.assertEqual(
                    Counter((arm, pos) for _, _, _, pos, arm in block),
                    Counter((arm, pos) for arm in ("ledger", "relay") for pos in (1, 2)),
                )

    def test_both_timed_prefixes_equal_published_engine(self):
        study.check_sources()
        for family, seed in (("layered", 210001), ("mixed", 220001)):
            complete = relay.simulate(family, seed, True)
            for arm in ("ledger", "relay"):
                with patch.object(study, "perf_counter_ns", side_effect=[100, 237]):
                    trial = study.trial(family, seed, arm)
                self.assertEqual(trial["elapsed_ns"], 137)
                expected = complete[arm]
                self.assertEqual(trial["wait"], expected["wait"])
                self.assertEqual(
                    [int(v) for v in trial["cumulative"].split("|")],
                    expected["solved"][: expected["wait"] + 1],
                )

    def test_faster_mean_cannot_excuse_extra_misses(self):
        rows = [
            dict(seed=1, arm=arm, position=pos, elapsed_ns=ns, **elapsed.score(ns, [32]))
            for arm, times in (("ledger", [200000000, 200000000]), ("relay", [10, 250000001]))
            for pos, ns in enumerate(times, 1)
        ]
        result = elapsed._cohort(rows)
        self.assertGreater(result["mean_saved_ms"], 0)
        self.assertFalse(result["misses_not_increased"])
        self.assertFalse(result["criterion_met"])

    def test_reject_missing_duplicate_and_changed_observations(self):
        text = TRIALS.read_text(encoding="ascii")
        for key, value in (
            ("run", "2"),
            ("seed", "210002"),
            ("elapsed_ns", "1"),
            ("wait", "12"),
            ("cumulative", "17|33|34"),
            ("catalogue_sha256", "0" * 64),
        ):
            rows = list(csv.DictReader(io.StringIO(text)))
            rows[0][key] = value
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=elapsed.COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
            with self.subTest(key=key), self.assertRaises(ValueError):
                elapsed.parse(buf.getvalue())
        for invalid in (text.rsplit("\n", 2)[0], text + text.splitlines()[-1]):
            with self.assertRaises(ValueError):
                elapsed.parse(invalid)

    def test_public_timing_recount_and_pins(self):
        summary = elapsed.verify(ROOT)
        self.assertFalse(summary["criterion_met"])
        with TRIALS.open(encoding="ascii", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for name, group in summary["families"].items():
            totals = defaultdict(Counter)
            for r in rows:
                if r["family"] != name:
                    continue
                counts = list(map(int, r["cumulative"].split("|")))
                ns = int(r["elapsed_ns"])
                charged = ns if ns <= 250_000_000 and counts[-1] >= 32 else 250_000_000
                totals[r["seed"]][r["arm"]] += charged
            self.assertEqual(len(totals), 64)
            self.assertEqual(group["wins"], sum(v["ledger"] > v["relay"] for v in totals.values()))
            for arm in elapsed.ARMS:
                expected = sum(v[arm] for v in totals.values())
                self.assertEqual(group["arms"][arm]["scored_ns"], expected)
                self.assertEqual(group["arms"][arm]["mean_ms"], expected / 128_000_000)
                self.assertEqual(group["arms"][arm]["misses"], 0)
        root = Path(self.enterContext(TemporaryDirectory()))
        folder = root / "elapsed"
        shutil.copytree(ROOT / "elapsed", folder)
        for name in ("summary.json", "trials.csv"):
            path = folder / name
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                elapsed.verify(root)
            path.write_bytes(data)
