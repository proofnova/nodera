"""Run a fresh process pool and replay its saved catalogue without workers."""

import json
import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import sprint, worker_pool


class BatchSprintTests(unittest.TestCase):
    def test_four_processes_match_reference_in_both_families(self):
        for family in ("layered", "mixed"):
            actual = sprint.build(family, 101, batched=True)
            self.assertEqual(actual["version"], 2)
            self.assertEqual(actual, sprint.build(family, 101, batched=True, reference=True))
            self.assertLessEqual(actual["attempts"], 4608)
            self.assertEqual(len(actual["recipes"]), actual["solved"])

    def test_verification_never_starts_workers_or_accepts_altered_methods(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "batch.json"
        result = sprint.run(Namespace(seed=280001, family="mixed", out=path, check=None, batched=True))
        replay = Namespace(seed=None, family=None, out=None, check=path, batched=False)
        with patch.object(worker_pool, "pool", side_effect=AssertionError):
            self.assertEqual(sprint.run(replay), dict(result, replayed=True))
            packet = json.loads(path.read_bytes())
            for version in (0, 1, 2.0, 3, True):
                path.write_text(json.dumps(dict(packet, version=version)))
                with self.assertRaises(ValueError):
                    sprint.run(replay)
            path.write_text(json.dumps(dict(packet, solved=packet["solved"] + 1)))
            with self.assertRaises(ValueError):
                sprint.run(replay)
            replay.batched = True
            with self.assertRaisesRegex(ValueError, "method"):
                sprint.run(replay)
