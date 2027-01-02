"""The four renderers receive public information and preserve the original outcomes."""

import csv
import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from nodera import worker_pool, workers
from tools import study_frontierclock, study_workers

ROOT = Path(__file__).resolve().parents[1] / "reports"
TRIALS = ROOT / "workers" / "trials.csv"


class WorkerTests(unittest.TestCase):
    def test_public_wire_data_and_four_real_processes(self):
        study_workers.check_sources()
        encode = worker_pool.encode
        with worker_pool.pool() as pool:
            pids = {p.pid for _, p in pool}
            self.assertEqual(len(pids), 4)
            self.assertNotIn(os.getpid(), pids)
            for family, seed in study_workers.WARMUP:
                for arm in workers.ARMS:
                    reference = study_frontierclock.trial(family, seed, arm, reference=True)
                    packets = []

                    def capture(message):
                        raw = encode(message)
                        packets.append(raw)
                        return raw

                    with patch.object(worker_pool, "encode", capture):
                        actual = study_workers.trial(pool, family, seed, arm)
                    for k in study_workers.OUTCOMES:
                        self.assertEqual(actual[k], reference[k])
                    self.assertGreaterEqual(len(packets), 4)
                    self.assertEqual(len(packets), actual["requests"])
                    self.assertEqual(sum(map(len, packets)), actual["request_bytes"])
                    self.assertGreater(actual["reply_bytes"], 2 * len(packets))
                    for i, raw in enumerate(packets):
                        public = {"canvas", "examples"} if i < 4 else set()
                        self.assertEqual(set(json.loads(raw)), public | {"add", "pairs"})
        self.assertTrue(all(p.exitcode == 0 and channel.closed for channel, p in pool))

    def test_closes_workers_on_failure(self):
        with self.assertRaisesRegex(ValueError, "aborted trial"):
            with worker_pool.pool() as pool:
                raise ValueError("aborted trial")
        self.assertTrue(all(p.exitcode == 0 and channel.closed for channel, p in pool))

    def test_balanced_pairs(self):
        scheduled = list(workers.schedule())
        self.assertEqual(len(scheduled), 256)
        for offset in range(0, 256, 4):
            a, b, c, d = scheduled[offset : offset + 4]
            self.assertEqual({x[:2] for x in (a, b, c, d)}, {a[:2]})
            self.assertEqual((a[-1], b[-1]), (d[-1], c[-1]))
            self.assertEqual({a[-1], b[-1]}, set(workers.ARMS))

    def test_tampered_reports_rejected(self):
        text = TRIALS.read_text(encoding="ascii")
        for field, change in (
            ("seed", "1"),
            ("pair", "2"),
            ("requests", "0"),
            ("request_bytes", "1"),
            ("reply_bytes", "0"),
            ("catalogue_sha256", "0" * 64),
            ("proposals", "99999"),
            ("scored_ns", "1"),
        ):
            rows = list(csv.DictReader(io.StringIO(text)))
            rows[0][field] = change
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=workers.COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
            with self.subTest(field=field), self.assertRaises(ValueError):
                workers.parse(buf.getvalue())
        with self.assertRaises(ValueError):
            workers.parse(text.splitlines(keepends=True)[0])

    def test_published_report(self):
        summary = workers.verify(ROOT)
        self.assertEqual(summary["runs"], 256)
        self.assertEqual(summary["environment"]["workers"], 4)
        rows = workers.parse(TRIALS.read_text(encoding="ascii"))
        for family, group in summary["families"].items():
            self.assertEqual(group["seeds"], 32)
            for arm, stats in group["arms"].items():
                subset = [r for r in rows if r["family"] == family and r["arm"] == arm]
                self.assertEqual(len(subset), 64)
                self.assertEqual(stats["scored_ns"], sum(r["scored_ns"] for r in subset))
                self.assertEqual(stats["total_requests"], sum(r["requests"] for r in subset))
