"""Distributed experiment integrity without a server, network or shared database."""

import csv
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import metrics
from nodera.batch import CONDITIONS, merge, partition
from nodera.core import Config
from nodera.engine import Engine


class PartitionTests(unittest.TestCase):
    def test_balanced_disjoint_coverage(self):
        self.assertEqual(partition(3), [1, 2, 3])
        self.assertEqual(partition(8, 1, 3), [2, 5, 8])
        for seeds, shards in ((1, 1), (5, 5), (20, 3), (10007, 97)):
            parts = [partition(seeds, i, shards) for i in range(shards)]
            self.assertEqual(sorted(i for part in parts for i in part), partition(seeds))
            self.assertLessEqual(max(map(len, parts)) - min(map(len, parts)), 1)

    def test_rejects_empty_shards_and_bad_indices(self):
        for args in ((0,), (5, 0, 0), (3, -1, 2), (2, 0, 3), (5, 2, 2), (1.0,), (True,)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                partition(*args)


class MergeTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.parts = [self.root / "part0", self.root / "part1"]
        self.output = self.root / "joined"
        self.summaries = []
        for index, part in enumerate(self.parts):
            for seed in partition(3, index, 2):
                for condition in CONDITIONS:
                    cfg = Config(seed=seed, condition=condition, turns=2, policy="idle", agents=2)
                    path = part / f"{seed}-{condition}"
                    path.mkdir(parents=True)
                    with Engine(cfg, run_id=path.name) as e:
                        run = e.run()
                        summary = metrics.summarize(run, e.events())
                    self.summaries.append(summary)
                    self.write(path / "run.json", run)
                    self.write(path / "summary.json", summary)
        self.first = self.parts[0] / "1-base"

    @staticmethod
    def write(path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_equivalent_to_unsharded_output_with_no_events_or_db(self):
        expected = self.root / "reference"
        metrics.compare(self.summaries, expected)
        merge(self.parts[::-1], self.output, 3)
        for name in ("comparison.csv", "deltas.csv", "report.md"):
            self.assertEqual((self.output / name).read_bytes(), (expected / name).read_bytes())
        with (self.output / "comparison.csv").open(encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 9)
        self.assertEqual(
            {(int(r["seed"]), r["condition"]) for r in rows},
            {(seed, cond) for seed in (1, 2, 3) for cond in CONDITIONS},
        )
        with self.assertRaises(FileExistsError):
            merge(self.parts, self.output, 3)

    def test_missing_duplicate_or_extra_seed(self):
        for parts, seeds, pattern in (
            (self.parts[:1], 3, "missing"),
            (self.parts * 2, 3, "duplicate"),
            (self.parts, 2, "outside"),
            (self.parts, 4, "missing"),
            ([], 3, "at least one"),
        ):
            with self.subTest(pattern=pattern), self.assertRaisesRegex(ValueError, pattern):
                merge(parts, self.output, seeds)
            self.assertFalse(self.output.exists())
        shutil.rmtree(self.first)
        with self.assertRaisesRegex(ValueError, "1/base"):
            merge(self.parts, self.output, 3)

    def test_inconsistent_or_nonfinal_runs(self):
        path = self.first / "run.json"
        original = path.read_text(encoding="utf-8")
        for changes in (
            {"status": "running"},
            {"status": "stopped"},
            {"reason": "time_limit"},
            {"engine_version": "other"},
            {"policy_version": "next"},
            {"config": {"turns": 11}},
            {"config": {"epsilon": 0.7}},
            {"last_turn": 0},
            {"condition": "solo"},
            {"run_id": "unknown"},
        ):
            data = json.loads(original)
            if "config" in changes:
                data["config"].update(changes["config"])
            else:
                data.update(changes)
            self.write(path, data)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                merge(self.parts, self.output, 3)
            self.assertFalse(self.output.exists())

    def test_duplicate_run_id_across_distinct_pairs(self):
        for name in ("run.json", "summary.json"):
            path = self.first / name
            record = json.loads(path.read_text(encoding="utf-8"))
            record["run_id"] = "2-shuffle"
            self.write(path, record)
        with self.assertRaisesRegex(ValueError, "duplicate run ID"):
            merge(self.parts, self.output, 3)

    def test_partial_or_malformed_result_never_published(self):
        path = self.first / "summary.json"
        original = json.loads(path.read_text(encoding="utf-8"))
        for change in (
            {"remaining": 1},
            {"services": {}},
            {"predictions": {}},
            {"works": {}},
            {"choices": {}},
            {"policy": "adaptive"},
        ):
            self.write(path, {**original, **change})
            with self.subTest(change=change), self.assertRaises(ValueError):
                merge(self.parts, self.output, 3)
            self.assertFalse(self.output.exists())
        path.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            merge(self.parts, self.output, 3)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "summary.json"):
            merge(self.parts, self.output, 3)
        self.assertFalse(self.output.exists())
