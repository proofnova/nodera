"""Exercise the real lineage coordinator, recovery and paired control worlds."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from nodera import civilization as civ
from nodera import inquiry, runner
from nodera.core import Config
from nodera.engine import Engine
from tools.verify_runs import _pair


def read(path):
    return json.loads(path.read_text())


def world(path):
    return path, read(path / "run.json")


class CivilizationTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NODERA_SHARE_CONFIG=""))
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "lineage"

    def get(self, number, condition="inherit"):
        return next(self.path.glob(f"g{number:04}-{condition}-*"))

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "nodera", *args], text=True, capture_output=True, timeout=60
        )

    def test_founders_identical_then_only_the_public_record_crosses_over(self):
        info = civ.start(self.path, generations=1, turns=52)
        first, control = self.get(1), self.get(1, "reset")
        self.assertEqual(info["completed"], 2)
        self.assertGreater(_pair(world(first), world(control)), 0)
        record = read(first / civ.GENERATION)
        self.assertEqual(read(control / civ.GENERATION)["heritage"], civ.EMPTY)
        heritage = record["heritage"]
        self.assertTrue(heritage["works"])
        self.assertTrue(heritage["rules"])
        for rule in heritage["rules"]:
            self.assertEqual(set(rule), {"id", "word", "meaning", "state", "support", "trials", "roots"})
            self.assertEqual(rule["state"], "accepted")
        for work in heritage["works"]:
            self.assertEqual(
                set(work),
                {
                    "generation",
                    "origin_generation",
                    "origin_id",
                    "parent_id",
                    "public_id",
                    "transform",
                    "symbols",
                },
            )
        self.assertLessEqual(len(heritage["works"]), 8)
        exports = {p: p.read_bytes() for p in first.iterdir() if p.suffix in (".json", ".jsonl")}
        with self.assertRaisesRegex(ValueError, "complete"):
            civ.resume(self.path)
        self.assertEqual(civ.resume(self.path, extend=1)["completed"], 4)
        self.assertEqual(exports, {p: p.read_bytes() for p in exports})
        child = read(self.get(2) / civ.GENERATION)["row"]
        self.assertEqual(child["inherited"], len(heritage["rules"]))
        self.assertEqual(child["inherited_works"], len(heritage["works"]))
        reset = read(self.get(2, "reset") / civ.GENERATION)["row"]
        self.assertEqual((reset["inherited"], reset["inherited_works"]), (0, 0))
        self.assertEqual((child["seed"], reset["seed"]), (43, 43))

    def test_explicit_prediction_wins_and_identical_retry_is_free(self):
        rule = dict(id="g1.h1", word="01", meaning=1, state="accepted", support=12, trials=12, roots=3)
        society = inquiry.found(42, 2, "inherit", {"rules": [rule], "works": []})
        with Engine(Config(turns=5, policy="idle"), civilization=society) as engine:
            engine.step({"a01": {"type": "signal", "to": "a05", "symbol": 0}})
            request = dict(
                agent_id="a05",
                run_id=engine.run_id,
                request_id="manual",
                turn=2,
                prediction=0,
                action={"type": "explore"},
            )
            result = engine.submit("a05", request)
            self.assertEqual(result["status"], "accepted")
            self.assertEqual(engine.agents["a05"]["pending"]["prediction"], 0)
            self.assertEqual(society["reviews"][0]["prediction"], 1)
            self.assertEqual(engine.submit("a05", request), result)
            self.assertEqual(engine.turn, 2)
            self.assertEqual(engine.submit("a05", dict(request, prediction=1))["code"], "REQUEST_CONFLICT")

    def test_interruption_during_active_world_recovers_matching_ledger(self):
        cancel = Event()
        cancel.set()
        info = civ.start(self.path, generations=1, turns=38, cancel=cancel)
        self.assertEqual(civ.status(self.path)["status"], "paused")
        with self.assertRaisesRegex(ValueError, "finish"):
            civ.resume(self.path, extend=1)
        with runner.exclusive(self.path), self.assertRaises(runner.BusyError):
            civ.resume(self.path)
        path = self.path / ("g0001-inherit-" + info["lineage_id"])
        society = inquiry.found(42, 1, "inherit", civ.EMPTY)
        society.update(civ._identity(info, 1, "inherit", civ.EMPTY))
        with Engine(civ._config(info, 1), path, run_id=path.name, civilization=society) as engine:
            engine.run(until=24)
            self.assertTrue(engine.active)
            with self.assertRaisesRegex(ValueError, "unfinished"):
                civ.public_record(engine)
        with self.assertRaisesRegex(ValueError, "resume-civilization"):
            runner.supervise(path)
        self.assertEqual(civ.resume(self.path)["status"], "completed")
        self.assertGreater(_pair(world(path), world(self.get(1, "reset"))), 0)

    def test_missing_exports_rebuilt_and_changed_records_cannot_found_a_generation(self):
        civ.start(self.path, generations=1, turns=4, paired=False)
        path = self.get(1)
        expected = {
            name: (path / name).read_bytes() for name in (civ.GENERATION, "events.jsonl", "summary.json")
        }
        for name in expected:
            (path / name).unlink()
        civ.resume(self.path, extend=1)
        for name, data in expected.items():
            self.assertEqual((path / name).read_bytes(), data)
        for i, (name, data) in enumerate(expected.items()):
            with self.subTest(export=name):
                file = path / name
                file.write_bytes(data + b"\n" if name == "events.jsonl" else b'{"changed":true}')
                with self.assertRaises(ValueError):
                    civ.resume(self.path, extend=int(i == 0))
                self.assertEqual(civ.status(self.path)["status"], "failed")
                self.assertFalse(list(self.path.glob("g0003-*")))
                file.write_bytes(data)
        path.rename(self.path / "removed")
        with self.assertRaisesRegex(ValueError, "missing previously committed"):
            civ.resume(self.path)
        self.assertFalse(path.exists())

    def test_cli_status_missing_denominators_and_database_damage(self):
        result = self.cli(
            "civilization",
            "--store",
            "sqlite",
            "--out",
            self.path,
            "--generations",
            "1",
            "--no-control",
            "--turns",
            "1",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.cli("status", self.path, "--json").stdout)["completed"], 1)
        result = read(self.path / "civilization.json")
        self.assertFalse(result["paired"])
        self.assertIsNone(result["conditions"]["inherit"]["accuracy"])
        (self.get(1) / "world.sqlite").write_bytes(b"corrupt file" * 14)
        result = self.cli("resume-civilization", self.path, "--extend", "1")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(list(self.path.glob("g0002-*")))

    def test_stopped_world_is_never_inherited(self):
        with self.assertRaisesRegex(ValueError, "time_limit"):
            civ.start(self.path, generations=2, seconds=0.000001)
        with self.assertRaisesRegex(ValueError, "time_limit"):
            civ.resume(self.path)
        self.assertEqual(civ.status(self.path)["completed"], 0)
        self.assertFalse((self.get(1) / civ.GENERATION).exists())

    def test_invalid_plan_does_not_create_files(self):
        for invalid in [
            dict(agents=7),
            dict(agents=1025),
            dict(shift_at=1),
            dict(shift_at=5),
            dict(generations=0),
            dict(turns=0),
            dict(backend="unknown"),
            dict(paired=1),
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                civ.start(self.path, **invalid)
            self.assertFalse(self.path.exists())

    def test_ordinary_world_does_not_emit_heritage(self):
        with Engine(Config(turns=2), self.path) as engine:
            engine.run()
            runner.export(engine)
            self.assertFalse(engine.community)
        self.assertFalse((self.path / civ.GENERATION).exists())
