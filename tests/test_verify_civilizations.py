"""Offline comparisons of exported civilizations. No live database is required."""

import io
import json
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import civilization
from tools.verify_runs import main, verify_civilizations


def change(path, **updates):
    data = json.loads(path.read_bytes())
    data.update(updates)
    path.write_text(json.dumps(data), encoding="utf-8")


class CivilizationParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        for name in ("left", "right"):
            folder = cls.root / name
            civilization.start(folder, seed=17, generations=2, turns=2)
            for world in folder.glob("g*-*-*"):
                (world / "world.sqlite").unlink()
                if name == "right":
                    change(world / "run.json", backend="postgres")
            if name == "right":
                change(folder / "lineage.json", backend="postgres")

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ref = self.root / "left"
        self.other = shutil.copytree(self.root / "right", Path(tmp.name) / "copy")
        self.world = next(self.other.glob("g0002-reset-*"))
        self.args = ["--civilization", "--reference", str(self.ref), str(self.other)]

    def test_cli_streams_exports_across_backends(self):
        read = Path.read_bytes

        def bounded(path):
            self.assertNotIn(path.name, ("events.jsonl", "generations.csv", "world.sqlite", "postgres.json"))
            return read(path)

        output = io.StringIO()
        with patch.object(Path, "read_bytes", bounded), redirect_stdout(output):
            self.assertEqual(main(self.args), 0)
        self.assertIn("4 runs, 4 summaries", output.getvalue())
        for extra in (["--seeds", "2"], [str(self.other)]):
            with self.subTest(extra=extra), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(self.args + extra)

    def test_unpaired_lineages(self):
        for name in ("one", "two"):
            civilization.start(self.other / name, paired=False, generations=1, turns=1)
        runs, events = verify_civilizations(self.other / "one", self.other / "two")
        self.assertEqual(runs, 1)
        self.assertGreater(events, 0)

    def test_wrong_plan_incomplete_and_misplaced_world(self):
        for path, changes in (
            (self.other / "lineage.json", dict(shift_at=2)),
            (self.other / "lineage.json", dict(completed=3)),
            (self.other / "lineage.json", dict(status="paused")),
            (self.world / "run.json", dict(status="running")),
            (self.world / "run.json", dict(seed=17)),
            (self.world / "generation.json", dict(heritage={"rules": ["unknown"]})),
            (self.world / "summary.json", dict(spent=900)),
        ):
            with self.subTest(path=path, changes=changes):
                before = path.read_bytes()
                change(path, **changes)
                with self.assertRaises(ValueError):
                    verify_civilizations(self.ref, self.other)
                path.write_bytes(before)
        path = self.world / "generation.json"
        record = json.loads(path.read_bytes())
        change(path, row={**record["row"], "condition": "inherit"})
        with self.assertRaisesRegex(ValueError, "mode"):
            verify_civilizations(self.ref, self.other)

    def test_extra_or_missing_world(self):
        extra = self.other / "duplicate"
        shutil.copytree(self.world, extra)
        with self.assertRaisesRegex(ValueError, "extra"):
            verify_civilizations(self.ref, self.other)
        shutil.rmtree(extra)
        shutil.rmtree(self.world)
        with self.assertRaisesRegex(ValueError, "missing"):
            verify_civilizations(self.ref, self.other)

    def test_report_or_event_edit_fails_without_echoing_private_content(self):
        for path in [
            self.other / name for name in ("civilization.json", "generations.csv", "chronicle.md")
        ] + [self.world / "events.jsonl"]:
            with self.subTest(path=path):
                before = path.read_bytes()
                path.write_bytes(before + b"private-example")
                error = io.StringIO()
                with redirect_stderr(error):
                    self.assertEqual(main(self.args), 1)
                self.assertIn(path.name, error.getvalue())
                self.assertNotIn("private-example", error.getvalue())
                path.write_bytes(before)
