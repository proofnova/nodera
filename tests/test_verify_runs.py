"""Parity checks use private, synthetic files in a temporary directory only."""

import io
import json
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.verify_runs import CONDITIONS, main, verify


def write_json(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")


def write_lines(path, rows):
    path.write_text("".join(json.dumps(item) + "\n" for item in rows), encoding="utf-8")


def make_run(folder, seed, condition):
    path = folder / f"{seed}-{condition}"
    path.mkdir(parents=True)
    key = f"{folder.name}-{seed}-{condition}"
    elapsed = 1 if folder.name == "ref" else 0.3
    summary = dict(
        run_id=key,
        seed=seed,
        condition=condition,
        policy="idle",
        reason="turn_limit",
        last_turn=1,
        balances={"a": 3},
        elapsed_seconds=elapsed,
    )
    run = dict(
        summary,
        config={"seed": seed, "turns": 1, "condition": condition},
        policy_version="v1",
        session_id=1,
        roots={"a": "a"},
        status="completed",
        engine_version="old" if folder.name == "ref" else "new",
    )
    if folder.name != "ref":
        run.update(event_count=3, backend="postgres")
    write_json(path / "run.json", run)
    write_json(path / "summary.json", {**summary, "extra": {"hit": True}})
    rows = [
        dict(kind="observation", data={"value": 1}),
        dict(kind="action", data={"request_id": key + "-a-1", "extra": {"tag": "literal"}}),
        dict(kind="end", data={"reason": "turn_limit"}),
    ]
    for i, row in enumerate(rows, 1):
        row.update(event_id=f"e{i:07}", run_id=key, turn=1)
    write_lines(path / "events.jsonl", rows)
    return path


class RunParityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.ref = root / "ref"
        self.parts = (root / "one", root / "two")
        for seed in range(1, 3):
            for condition in CONDITIONS:
                make_run(self.ref, seed, condition)
                make_run(self.parts[seed - 1], seed, condition)
        self.target = self.parts[0] / "1-base"
        self.log = self.target / "events.jsonl"
        self.rows = [json.loads(line) for line in self.log.read_bytes().splitlines()]

    def check(self):
        return verify(self.ref, self.parts[::-1], seeds=2)

    def test_streams_ordered_events_and_combines_partitions(self):
        old_read = Path.read_bytes

        def bounded(path):
            if path.name == "events.jsonl":
                self.fail("must not load a whole event ledger")
            return old_read(path)

        with patch.object(Path, "read_bytes", bounded):
            self.assertEqual(self.check(), (6, 18))
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--reference", str(self.ref), "--seeds", "2", *map(str, self.parts)]), 0)
        self.assertIn("6 runs, 6 summaries and 18 events", output.getvalue())

    def test_missing_extra_reordered_and_foreign_events(self):
        first, second, last = self.rows
        for rows in (
            [first, last],
            [first, second],
            [first, second, last, last],
            [second, first, last],
            [{**first, "run_id": "foreign"}, second, last],
            [first, {**second, "event_id": first["event_id"]}, last],
            [first, {**second, "turn": 3}, last],
        ):
            with self.subTest(rows=rows):
                write_lines(self.log, rows)
                with self.assertRaisesRegex(ValueError, "events.jsonl"):
                    self.check()

    def test_normalization_is_limited_to_the_exact_request_prefix(self):
        first, second, last = self.rows
        key = first["run_id"]
        for data in (
            {**second["data"], "request_id": key + "-a-2"},
            {**second["data"], "request_id": "a-1"},
            {**second["data"], "extra": {"tag": key}},
            {**second["data"], "request_id": "x-" + key + "-a-1"},
        ):
            with self.subTest(data=data):
                write_lines(self.log, [first, {**second, "data": data}, last])
                with self.assertRaisesRegex(ValueError, "events.jsonl:2"):
                    self.check()

    def test_summary_types_and_non_timing_fields_must_match(self):
        path = self.target / "summary.json"
        summary = json.loads(path.read_bytes())
        for patch_data in (
            {"extra": {"hit": 1}},
            {"extra": {"elapsed_seconds": 0.3}},
            {"new_field": False},
            {"run_id": "wrong"},
        ):
            write_json(path, {**summary, **patch_data})
            with self.assertRaisesRegex(ValueError, "summary"):
                self.check()

    def test_duplicate_json_keys_and_declared_count_mismatch_fail(self):
        path = self.target / "run.json"
        meta = json.loads(path.read_bytes())
        write_json(path, {**meta, "event_count": 4})
        with self.assertRaisesRegex(ValueError, "incorrect event_count"):
            self.check()
        write_json(path, meta)
        self.log.write_text('{"run_id":"a","run_id":"b"}\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            self.check()

    def test_missing_duplicate_and_out_of_range_runs(self):
        with self.assertRaisesRegex(ValueError, "duplicate run"):
            verify(self.ref, [*self.parts, self.parts[0]], 2)
        with self.assertRaisesRegex(ValueError, "unexpected seed"):
            verify(self.ref, self.parts, 1)
        shutil.rmtree(self.target)
        with self.assertRaisesRegex(ValueError, "missing run"):
            self.check()
        with self.assertRaisesRegex(ValueError, "positive integer"):
            verify(self.ref, self.parts, 0)

    def test_config_changes_and_interrupted_runs_fail(self):
        path = self.target / "run.json"
        run = json.loads(path.read_bytes())
        write_json(path, {**run, "config": {**run["config"], "turns": 2}})
        with self.assertRaisesRegex(ValueError, "differs on config"):
            self.check()
        write_json(path, {**run, "status": "running"})
        with self.assertRaisesRegex(ValueError, "incomplete run"):
            self.check()

    def test_diagnostic_does_not_print_private_content(self):
        self.rows[0]["data"] = {"value": "secret-example"}
        write_lines(self.log, self.rows)
        error = io.StringIO()
        with redirect_stderr(error):
            code = main(["--reference", str(self.ref), "--seeds", "2", *map(str, self.parts)])
        self.assertEqual(code, 1)
        self.assertIn("seed 1/base", error.getvalue())
        self.assertIn("events.jsonl:1", error.getvalue())
        self.assertNotIn("secret-example", error.getvalue())
