"""Distributed experiment integrity without a server, network or shared database."""

import csv
import json
import shutil
import sqlite3
import unittest
from contextlib import closing
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import batch, metrics
from nodera.batch import CONDITIONS, merge, partition, seed_range, validate_summary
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

    def test_seed_stream_does_not_materialize_jobs(self):
        huge = seed_range(10**12, 41, 113)
        self.assertIsInstance(huge, range)
        self.assertEqual(list(huge[:4]), [42, 155, 268, 381])
        self.assertEqual(huge[-1], 10**12 - (10**12 - 42) % 113)

    def test_disk_index_detects_gaps_without_enumerating_absent_jobs(self):
        with TemporaryDirectory() as temp, closing(sqlite3.connect(Path(temp) / "index")) as db:
            db.execute(
                "CREATE TABLE seen(seed INTEGER, slot INTEGER, run_id TEXT UNIQUE, "
                "PRIMARY KEY(seed,slot)) WITHOUT ROWID"
            )
            for i in range(10_000, 0, -1):
                for condition in CONDITIONS:
                    if (i, condition) != (9999, "shuffle"):
                        batch._index(db, {"seed": i, "condition": condition, "run_id": f"{i}-{condition}"})
            self.assertEqual(list(islice(batch._missing(db, 10**12), 3)), [29995, 30000, 30001])
            with self.assertRaisesRegex(ValueError, "duplicate run ID"):
                batch._index(db, {"seed": 9999, "condition": "shuffle", "run_id": "1-solo"})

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

    def prepare_manifests(self):
        for shard, part in enumerate(self.parts):
            experiment_id = f"{shard + 30:032x}"
            total = len(seed_range(3, shard, 2)) * len(CONDITIONS)
            for folder in list(part.iterdir()):
                for name in ("run.json", "summary.json"):
                    current = folder / name
                    record = json.loads(current.read_text(encoding="utf-8"))
                    if name == "run.json":
                        version = record["engine_version"]
                    ident = f"{record['seed']:02}-{record['condition']}-{experiment_id}"
                    record["run_id"] = ident
                    self.write(current, record)
                folder.rename(part / ident)
            self.write(
                part / "experiment.json",
                dict(
                    format=1,
                    experiment_id=experiment_id,
                    engine_version=version,
                    seeds=3,
                    shard=shard,
                    shards=2,
                    backend="sqlite",
                    turns=2,
                    agents=2,
                    status="completed",
                    total=total,
                    completed=total,
                ),
            )

    def test_manifest_tracks_latest_results_and_ignores_archived_attempts(self):
        self.prepare_manifests()
        old = self.parts[0] / ".attempts" / "failed"
        old.mkdir(parents=True)
        self.write(old / "run.json", {"status": "stopped"})
        self.write(old / "summary.json", {})
        merge(self.parts, self.output, 3)
        with (self.output / "comparison.csv").open(encoding="utf-8") as file:
            self.assertEqual(len(list(csv.DictReader(file))), 9)

    def test_manifests_must_match_run_records(self):
        self.prepare_manifests()
        path = self.parts[0] / "experiment.json"
        original = json.loads(path.read_text(encoding="utf-8"))
        for change in (
            {"format": 2},
            {"status": "running"},
            {"completed": 5},
            {"total": 7},
            {"shard": 1},
            {"backend": "unknown"},
            {"backend": "postgres"},
            {"seconds": 33},
            {"memory_mib": 333},
            {"shards": 0},
            {"seeds": True},
            {"turns": 3},
            {"agents": 5},
            {"engine_version": "other"},
            {"experiment_id": "a" * 32},
            {"experiment_id": "not a UUID"},
        ):
            self.write(path, {**original, **change})
            with self.subTest(change=change), self.assertRaises(ValueError):
                merge(self.parts, self.output, 3)
            self.assertFalse(self.output.exists())
        self.write(path, original)
        folder = next(p for p in self.parts[0].iterdir() if p.is_dir())
        folder.rename(self.parts[0] / "renamed")
        with self.assertRaisesRegex(ValueError, "run ID"):
            merge(self.parts, self.output, 3)

    def test_output_cannot_replace_even_an_empty_directory_created_while_merging(self):
        compare = metrics.compare
        before = []

        def competing_writer(rows, directory):
            compare(rows, directory)
            self.output.mkdir()
            before.append(self.output.stat().st_ino)

        with patch.object(metrics, "compare", competing_writer), self.assertRaises(FileExistsError):
            merge(self.parts, self.output, 3)
        self.assertEqual(self.output.stat().st_ino, before[0])
        self.assertEqual(list(self.output.iterdir()), [])
        self.assertFalse(any(self.root.glob(".nodera-merge-*")))

    def test_reject_invalid_ids_and_ambiguous_or_nonfinite_json(self):
        run_path = self.first / "run.json"
        run = json.loads(run_path.read_text(encoding="utf-8"))
        summary = json.loads((self.first / "summary.json").read_text(encoding="utf-8"))
        for ident in ("", "../run", "name\n", "+1", "=10+1", "@bad", "  ", None):
            with self.subTest(ident=ident), self.assertRaisesRegex(ValueError, "run ID"):
                validate_summary({**run, "run_id": ident}, {**summary, "run_id": ident}, 3)
        for bad in ('"extra":NaN', '"extra":1e999', '"extra":Infinity', '"status":"running"'):
            run_path.write_text("{" + bad + "," + json.dumps(run)[1:], encoding="utf-8")
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                merge(self.parts, self.output, 3)
            self.assertFalse(self.output.exists())

    def test_reject_forged_metric_fields_without_publishing_partial_rows(self):
        path = self.first / "summary.json"
        original = json.loads(path.read_text(encoding="utf-8"))
        for section, change in (
            ("signals", {"delivered": True}),
            ("signals", {"delta": 0}),
            ("exchange", {"seed": 33}),
            ("choices", {"forced": -1}),
            ("works", {"listens": 1}),
            ("continuity", {"rollback": None}),
            ("services", {"S01": None}),
            ("actions", {"wait": "four"}),
            ("assistance", {"mirror": {}}),
            ("predictions", {"sky": []}),
        ):
            self.write(path, {**original, section: {**original[section], **change}})
            with self.subTest(section=section, change=change), self.assertRaises(ValueError):
                merge(self.parts, self.output, 3)
            self.assertFalse(self.output.exists())
