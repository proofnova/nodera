"""Fixed-size exchanges and public-renderer checks."""

import unittest
from pathlib import Path

from nodera import batched_pool, batches, quick_relay, worker_pool
from tools import study_batches, study_workers

ROOT = Path(__file__).resolve().parents[1] / "reports"


class BatchTests(unittest.TestCase):
    def test_preserves_queue_order_without_repeating_or_padding(self):
        queue = quick_relay.Frontier({("0", "1")})
        control = quick_relay.Frontier({("0", "1")})
        for i in range(20):
            queue.add(str(i), 1 + i % 2)
            control.add(str(i), 1 + i % 2)
        group = batched_pool.take(queue)
        self.assertEqual(group, [x for _ in range(4) for x in control.batch()])
        self.assertEqual(len(group), 384)
        tail = batched_pool.take(queue)
        self.assertEqual(len(tail), 15)
        self.assertEqual(len(set(group + tail)), 399)
        self.assertNotIn(("0", "1"), group + tail)
        self.assertEqual(batched_pool.take(queue), [])

    def test_check_limits(self):
        score = batches.score("batched", 250_000_000, [19, 32], [384, 200])
        self.assertEqual((score["miss"], score["proposals"], score["wait"]), (0, 584, 1))
        self.assertEqual(batches.score("batched", 250_000_001, [19, 32], [384, 200])["miss"], 1)
        for counts, sizes in (
            ([10] * 13, [384] * 13),
            ([10, 32, 33], [384] * 3),
            ([10, 10, 32], [384, 250, 384]),
            ([10, 32], [384, 385]),
        ):
            with self.assertRaises(ValueError):
                batches.score("batched", 1, counts, sizes)

    def test_renderers_agree(self):
        study_batches.check_sources()
        with worker_pool.pool() as pool:
            for family, seed in study_workers.WARMUP:
                reference = study_batches.reference_trial(family, seed, "batched", reference=True)
                actual = study_batches.trial(pool, family, seed, "batched")
                self.assertEqual(actual["requests"], 4 * actual["wait"])
                for key in study_workers.OUTCOMES:
                    self.assertEqual(actual[key], reference[key])

    def test_audit(self):
        report = batches.verify(ROOT)
        self.assertEqual(report["runs"], 256)
        for group in report["families"].values():
            self.assertEqual(group["seeds"], 32)
            self.assertEqual(set(group["arms"]), set(batches.ARMS))
        with self.assertRaises(ValueError):
            batches.parse((ROOT / "workers" / "trials.csv").read_text(encoding="ascii"))
