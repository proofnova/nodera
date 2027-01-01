"""Independent allocation checks, including undetectable-by-sums counterparty changes."""

import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import basin, protection, water_audit
from tools import audit_water

ROOT = Path(__file__).resolve().parents[1]


def record(available=(21, 0, 10), routes=((1, 2, 3),), **options):
    case = audit_water.Case("fixture", available, routes, (), **options)
    return audit_water._ledger(case, routes, len(available), 0)


class WaterAuditTests(unittest.TestCase):
    def test_all_published_arms_pass_without_production_decision_functions_or_mutation(self):
        rows = json.loads((ROOT / "reports/commons/example/commons.json").read_bytes())["timeline"]
        originals = deepcopy(rows)
        with (
            patch.object(basin, "_allocate", side_effect=AssertionError),
            patch.object(basin, "audit", side_effect=AssertionError),
        ):
            for row in rows:
                for arm in ("commons", "local", "fresh", "independent"):
                    self.assertIsNone(
                        water_audit.check(
                            row[arm], row["rules"], row["generation"], allow_transfers=arm != "local"
                        )
                    )
        self.assertEqual(rows, originals)

    def test_normal_and_protected_runs_are_checked_after_each_allocation(self):
        config = dict(
            seed=42,
            villages=6,
            trials=8,
            drought_at=3,
            heritage=None,
            charters=[
                dict(
                    generation=1,
                    rules=dict(basin.DEFAULT, minimum=100, priority=3, reserve=0, withhold=[2, 4]),
                ),
                dict(generation=4, rules=dict(basin.DEFAULT, minimum=0, priority=5)),
            ],
        )
        with patch.object(water_audit, "check", wraps=water_audit.check) as checked:
            rows = protection.simulate(config, 6)["timeline"]
        self.assertEqual(checked.call_count, 6 * 5)
        self.assertEqual(sum(c.kwargs.get("protected", False) for c in checked.call_args_list), 6)
        self.assertEqual(sum(c.kwargs.get("allow_transfers") is False for c in checked.call_args_list), 6)
        self.assertGreater(sum(row["protected"]["sent"] for row in rows), 0)

    def test_floor_handoff_and_fractional_shares_use_pre_transfer_coverage(self):
        # Five units bring the poorest village up to 60%. The remaining two go
        # to the charter's preferred village, which was at 60% from the start.
        handoff = record((25, 6, 1), ((1, 2, 2), (1, 3, 5)), priority=2)
        water_audit.check(**handoff)
        forged = record((25, 6, 1), ((1, 2, 3), (1, 3, 4)), priority=2)
        with self.assertRaises(ValueError):
            water_audit.check(**forged)
        # 7/72 < 7/71 despite both floor percentages being 9.
        water_audit.check(**record((19, 7, 7), ((1, 3, 1),), needs=(10, 71, 72)))
        with self.assertRaises(ValueError):
            water_audit.check(**record((19, 7, 7), ((1, 2, 1),), needs=(10, 71, 72)))

    def test_generation_rotation_changes_exact_donor_and_recipient(self):
        claim = record((19, 19, 9, 9), ((1, 4, 1), (2, 3, 1)))
        water_audit.check(**claim)
        water_audit.check(**dict(claim, g=125))
        with self.assertRaises(ValueError):
            water_audit.check(**dict(claim, g=2))
        # All local fields still agree. Only routing is different in generation 2.
        other = record((19, 19, 9, 9), ((1, 3, 1), (2, 4, 1)))
        self.assertEqual(claim["arm"]["villages"], other["arm"]["villages"])
        water_audit.check(**dict(other, g=2))
        with self.assertRaises(ValueError):
            water_audit.check(**other)

    def test_protected_surplus_is_independent_of_every_legal_reserve(self):
        for reserve in range(25):
            correct = record((36, 0, 10), ((1, 2, 2),), protected=True, reserve=reserve)
            water_audit.check(**correct)
            water_audit.check(**record((34, 0, 10), (), protected=True, reserve=reserve))
            water_audit.check(**record((36, 0, 10), (), protected=True, reserve=reserve, withhold=(1,)))
            with self.assertRaises(ValueError):
                water_audit.check(**record((36, 0, 10), ((1, 2, 3),), protected=True, reserve=reserve))
        with self.assertRaises(ValueError):
            water_audit.check(**dict(record(), protected=True))

    def test_invalid_settings_and_bad_containers_always_raise_value_error(self):
        original = record()
        for change in (
            dict(g=True),
            dict(g=0),
            dict(g=129),
            dict(allow_transfers=1),
            dict(protected=0),
            dict(rules=[]),
            dict(arm=None),
            dict(arm={}),
            dict(arm=dict(original["arm"], villages=[None] * 3)),
            dict(arm=dict(original["arm"], transfers=[[1, 2, 3]])),
            dict(arm=dict(original["arm"], unexpected=True)),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                water_audit.check(**dict(original, **change))
        for change in (
            dict(priority=True),
            dict(priority=4),
            dict(minimum=101),
            dict(minimum=-1),
            dict(reserve=25),
            dict(sharing=1),
            dict(withhold=None),
            dict(withhold=[[]]),
            dict(withhold=[2, 2]),
            dict(withhold=[4]),
            dict(withhold=[False]),
            dict(unknown=False),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                water_audit.check(**dict(original, rules=dict(original["rules"], **change)))
        for field in (
            "rain",
            "id",
            "captured",
            "opening",
            "served",
            "need",
            "received",
            "sent",
            "stored",
            "spill",
            "reviewed",
            "reused",
        ):
            for invalid in (None, -1, 0.0, "0", False if field not in ("reviewed", "reused") else 0):
                candidate = deepcopy(original)
                candidate["arm"]["villages"][0][field] = invalid
                with self.subTest(field=field, invalid=invalid), self.assertRaises(ValueError):
                    water_audit.check(**candidate)

    def test_missing_duplicate_reordered_and_unbounded_data_is_refused(self):
        claim = record((20, 3, 3), ((1, 2, 1), (1, 3, 1)))
        for moves in ([], [claim["arm"]["transfers"][0]] * 2, list(reversed(claim["arm"]["transfers"]))):
            with self.assertRaises(ValueError):
                water_audit.check(**dict(claim, arm=dict(claim["arm"], transfers=moves)))
        for key in claim["arm"]:
            altered = deepcopy(claim)
            del altered["arm"][key]
            with self.assertRaises(ValueError):
                water_audit.check(**altered)
        # No record can cause a loop over the full demand. Only three units are available.
        water_audit.check(**record(needs=(10, 10**12, 10)))
        for key, value in (("need", 10**100), ("opening", 25), ("rain", 10**100), ("captured", 61)):
            altered = deepcopy(claim)
            altered["arm"]["villages"][0][key] = value
            with self.assertRaises(ValueError):
                water_audit.check(**altered)

    def test_balanced_faults_preserve_all_local_books_and_aggregate_counts(self):
        checked = crossed = 0
        for group, name, control, altered in audit_water.pairs():
            if group != "balanced":
                continue
            checked += 1
            a, b = control["arm"], altered["arm"]
            self.assertNotEqual(a["transfers"], b["transfers"])
            self.assertEqual(control["rules"], altered["rules"])
            for town, original in zip(b["villages"], a["villages"], strict=True):
                for field in ("id", "need", "opening", "captured", "rain"):
                    self.assertEqual(town[field], original[field])
                v = town["id"]
                self.assertEqual(town["received"], sum(m["amount"] for m in b["transfers"] if m["to"] == v))
                self.assertEqual(town["sent"], sum(m["amount"] for m in b["transfers"] if m["from"] == v))
                self.assertEqual(
                    town["opening"] + town["captured"] + town["received"],
                    town["served"] + town["sent"] + town["stored"] + town["spill"],
                )
            self.assertEqual(b["need"], b["unmet"] + b["served"])
            for key in ("need", "sent", "served"):
                self.assertEqual(b[key], sum(t[key] for t in b["villages"]))
            if name == "swap_counterparties":
                crossed += 1
                self.assertEqual(dict(a, transfers=[]), dict(b, transfers=[]))
        self.assertEqual((checked, crossed), (1197, 72))

    def test_harness_cannot_pass_by_always_accepting_or_always_rejecting(self):
        one = next(audit_water.pairs())
        with patch.object(audit_water, "pairs", return_value=[one]):
            for error in (None, ValueError):
                with patch.object(audit_water, "check", side_effect=error):
                    self.assertFalse(audit_water.evaluate()["passed"])
        with (
            patch.object(audit_water, "pairs", return_value=[(*one[:3], one[2])]),
            self.assertRaises(RuntimeError),
        ):
            audit_water.evaluate()

    def test_reproducible_evidence_file_is_exactly_the_cli_result(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root / "new" / "audit.json"
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools/audit_water.py"), "--out", str(path)],
            cwd=root,
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(path.read_bytes(), (ROOT / "reports/evidence/audit.json").read_bytes())
        report = json.loads(path.read_bytes())
        self.assertTrue(report["passed"])
        self.assertEqual(report["faults"], 33)
        self.assertEqual(report["matched_pairs"], 2472)
        self.assertEqual(report["distinct_controls"], 1272)
        for fault in report["cases"].values():
            self.assertEqual(fault["valid_accepted"], fault["pairs"])
            self.assertEqual(fault["altered_rejected"], fault["pairs"])
