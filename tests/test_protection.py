import io
import json
import os
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from nodera import basin, briefs, commons, deliberation, postgres, protection, water_audit
from tests.test_basin import ROOT, config

DEMO = ROOT / "reports/evidence/example"
URL = os.getenv("NODERA_TEST_DATABASE_URL")


class ProtectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(io.StringIO()))

    def test_live_history_matches_public_five_way_and_legacy_comparisons(self):
        report = commons.verify(DEMO)
        self.assertEqual(commons.render(report), (DEMO / "council.html").read_text())
        legacy = commons.verify(ROOT / "reports/commons/example")
        for a, b in zip(legacy["timeline"], report["timeline"], strict=True):
            self.assertEqual(a, {k: v for k, v in b.items() if k != "protected"})
        self.assertEqual(
            protection.summary(report),
            dict(
                policy="overflow-v1",
                comparisons=72,
                losses=0,
                improvements=17,
                stock_changes=0,
                supplied=dict(local=5046, commons=5282, protected=5233),
                gain_vs_local=187,
                difference_vs_commons=-49,
            ),
        )
        with self.assertRaisesRegex(ValueError, "no protected"):
            protection.summary(legacy)
        for lang in ("ko", "en"):
            brief = briefs.explain(DEMO, lang)
            for value in ("72", "187", "-49", "17"):
                self.assertIn(value, brief["text"])

    def test_protection_survives_arbitrary_charter_periods_and_incoming_aid(self):
        rules = [
            dict(basin.DEFAULT, reserve=0, priority=2, minimum=100, withhold=[1]),
            dict(basin.DEFAULT, sharing=False),
            dict(basin.DEFAULT, reserve=24, minimum=0, priority=1),
        ]
        cfg = config(
            villages=5,
            trials=8,
            charters=[dict(generation=g, rules=r) for g, r in zip([1, 5, 8], rules, strict=True)],
        )
        report = protection.simulate(cfg, 12)
        for row in report["timeline"]:
            p, local = row["protected"], row["local"]
            if row["generation"] < 5:
                self.assertEqual(p["villages"][0]["sent"], 0)
            if 5 <= row["generation"] < 8:
                self.assertEqual(p, local)
            for v, ref in zip(p["villages"], local["villages"], strict=True):
                self.assertEqual(v["stored"], ref["stored"])
                self.assertEqual(v["served"] - ref["served"], v["received"])
                self.assertEqual(v["spill"] + v["sent"], ref["spill"])
            self.assertEqual(p["served"] - local["served"], p["sent"])

    def test_independent_auditor_blocks_misleading_totals_before_commit(self):
        path = self.tmp / "run"
        original = water_audit.check

        def corrupt(arm, *args, **kwargs):
            if kwargs.get("protected"):
                arm["served"] += 1
            return original(arm, *args, **kwargs)

        with patch.object(water_audit, "check", corrupt), self.assertRaisesRegex(ValueError, "total"):
            commons.start(path, protect=True, generations=1)
        self.assertEqual(commons.status(path)["completed"], 0)
        self.assertFalse((path / commons.REPORT).exists())
        commons.resume(path)
        self.assertEqual(protection.summary(commons.verify(path))["comparisons"], 6)

    def test_replay_detects_tampered_protection_and_rejects_cross_generation_stock_drift(self):
        cfg = dict(config(), protection=protection.POLICY)
        state, row = basin.advance(cfg, 1, {})
        state["protected"]["stock"][0] += 1
        with self.assertRaisesRegex(ValueError, "stocks differ"):
            basin.advance(cfg, 2, state)
        for change in (False, None, "overflow-v2"):
            with self.assertRaises(ValueError):
                commons.simulate(dict(cfg, protection=change), 1)
        edited = deepcopy(row)
        edited["protected"]["villages"][0]["sent"] += 1
        target = self.tmp / "commons.json"
        target.write_text(json.dumps(dict(schema_version=1, generations=1, timeline=[edited], config=cfg)))
        with self.assertRaises(ValueError):
            commons.verify(target)
        with self.assertRaises(ValueError):
            briefs.explain(target)

    def test_council_does_not_optimize_away_storage(self):
        r = protection.simulate(config(), 12)
        default = deliberation.evaluate(r)
        self.assertEqual(default["mode"], "fixed_protection")
        self.assertEqual(default["current"]["unmet"], 395)
        result = deliberation.evaluate(r, ROOT / "examples/charter.json")
        self.assertEqual(result["current"], result["candidate"])
        self.assertIn("24", deliberation.describe(result, "en"))
        self.assertFalse(result["applied"])
        result = deliberation.evaluate(r, ROOT / "examples/charter-opt-out.json")
        self.assertEqual(result["current"]["closing"], result["candidate"]["closing"])

    def exercise(self, store):
        path = self.tmp / store
        stop = Event()
        stop.set()
        info = commons.start(
            path, backend=store, protect=True, villages=3, trials=5, generations=2, cancel=stop
        )
        if store == "postgres":
            self.addCleanup(self.cleanup, info["run_id"])
        self.assertEqual(info["status"], "paused")
        commons.resume(path)
        before = commons.verify(path)
        commons.resume(path, extend=2, charter=ROOT / "examples/charter-opt-out.json")
        after = commons.verify(path)
        self.assertEqual(before["timeline"], after["timeline"][:2])
        self.assertEqual(protection.summary(after)["losses"], 0)
        return (path / commons.VIEW).read_bytes()

    def cleanup(self, run_id):
        with postgres.connect() as db, db.transaction():
            db.execute("DELETE FROM nodera.events WHERE run_id=%s", (run_id,))
            db.execute("DELETE FROM nodera.runs WHERE run_id=%s", (run_id,))

    def test_resume_and_charter(self):
        self.exercise("sqlite")

    @unittest.skipUnless(URL, "requires a PostgreSQL test database")
    def test_postgres_pause_extension_and_sqlite_parity(self):
        self.enterContext(patch.dict(os.environ, NODERA_DATABASE_URL=URL))
        postgres.initialize()
        self.assertEqual(self.exercise("postgres"), self.exercise("sqlite"))
