"""The water stays conserved even when the best collective result hides a loss."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import basin, commons

ROOT = Path(__file__).resolve().parents[1]


def config(**changes):
    return dict(
        dict(
            seed=42,
            villages=6,
            trials=24,
            drought_at=6,
            heritage=None,
            charters=[dict(generation=1, rules=basin.charter(None, 6))],
        ),
        **changes,
    )


def allocate(available, **overrides):
    rules = dict(basin.DEFAULT, **overrides)
    towns = [dict(id=i, need=10, rain=80, captured=n, opening=0) for i, n in enumerate(available, 1)]
    moves = basin._allocate(towns, rules, 1, True)
    arm = dict(villages=towns, transfers=moves)
    basin.audit(arm, rules)
    return arm


class BasinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = commons.simulate(config(), 12)["timeline"]

    def test_shared_history_has_the_same_weather_capture_and_drought_with_or_without_transfers(self):
        self.assertEqual([row["generation"] for row in self.rows if row["drought"]], [6, 7])
        for row in self.rows:
            for arm in basin.ARMS:
                for t, c in zip(row[arm]["villages"], row["commons"]["villages"], strict=True):
                    for key in ("rain", "need", "id"):
                        self.assertEqual(t[key], c[key])
                    if arm == "local":
                        for key in ("captured", "design", "parents", "review_gains"):
                            self.assertEqual(t[key], c[key])
                        self.assertEqual(t["received"] + t["sent"], 0)
                    if arm in ("independent", "fresh"):
                        self.assertFalse(t["reused"])
            if row["generation"] == 1:
                self.assertEqual(row["commons"], row["fresh"])
                self.assertEqual(row["commons"], row["independent"])
        self.assertEqual(
            [(r["commons"]["unmet"], r["local"]["unmet"]) for r in self.rows[5:7]], [(14, 51), (153, 135)]
        )

    def test_published_history_and_design_ancestry_can_be_rebuilt_from_scratch(self):
        report = commons.verify(ROOT / "reports/commons/example")
        self.assertEqual(report["timeline"], self.rows)
        self.assertEqual(commons.render(report), (ROOT / "reports/commons/example/council.html").read_text())
        for arm in basin.ARMS:
            public = basin._roots(None)
            for row in self.rows:
                additions = {}
                for v in row[arm]["villages"]:
                    if v["design"] == "base":
                        self.assertEqual(v["saved"], 0)
                        continue
                    self.assertNotEqual(v["reviewer"], v["id"])
                    self.assertGreater(v["saved"], 0)
                    self.assertGreater(sum(v["review_gains"]), 0)
                    self.assertGreaterEqual(sum(x > 0 for x in v["review_gains"]), 2)
                    self.assertLessEqual(v["level"], basin.DEPTH)
                    if v["reviewed"]:
                        self.assertEqual(v["design"], f"G{row['generation']}-V{v['id']}")
                        left, right = v["parents"]
                        if arm == "fresh":
                            self.assertTrue(left.startswith("P") and right.startswith("P"))
                        if arm == "independent":
                            self.assertTrue(
                                all(p.startswith("P") or p.endswith(f"-V{v['id']}") for p in v["parents"])
                            )
                        order = tuple(public[left][i] for i in public[right])
                        self.assertEqual(sorted(order), list(range(64)))
                        additions[v["design"]] = order
                    else:
                        self.assertIn(v["design"], public)
                public.update(additions)
        self.assertTrue(any(r["commons"]["reused"] for r in self.rows))

    def test_independent_rediscovery_is_not_counted_as_borrowing_the_same_layout(self):
        rows = commons.simulate(config(seed=1), 3)["timeline"]
        designs = rows[1]["commons"]["villages"]
        self.assertEqual(designs[1]["parents"], designs[5]["parents"])
        town = rows[2]["commons"]["villages"][5]
        self.assertEqual(town["design"], "G2-V6")
        self.assertFalse(town["reused"])

    def test_stock_carries_and_the_whole_basin_balances_even_during_drought(self):
        for arm in basin.ARMS:
            stock = [0] * 6
            for row in self.rows:
                values = row[arm]
                towns = values["villages"]
                self.assertEqual(stock, [t["opening"] for t in towns])
                self.assertEqual(
                    sum(stock) + sum(t["captured"] for t in towns),
                    values["served"] + sum(t["stored"] + t["spill"] for t in towns),
                )
                self.assertEqual(values["sent"], sum(t["received"] for t in towns))
                self.assertEqual(values["sent"], sum(m["amount"] for m in values["transfers"]))
                for t in towns:
                    self.assertLessEqual(4 * t["captured"], 3 * t["rain"])
                    if t["sent"]:
                        self.assertGreaterEqual(t["stored"], 8)
                        self.assertEqual(t["served"], t["need"])
                stock = [t["stored"] for t in towns]

    def test_one_village_can_decline_donation_and_still_receive_water(self):
        self.assertFalse(allocate([24, 0, 0], withhold=[1])["transfers"])
        self.assertEqual(allocate([0, 24, 0], withhold=[1])["villages"][0]["received"], 3)
        self.assertFalse(allocate([24, 0, 0], sharing=False)["transfers"])
        self.assertEqual(allocate([60, 10, 10])["villages"][0]["spill"], 26)

    def test_priority_cannot_cut_ahead_of_villages_below_the_floor(self):
        arm = allocate([22, 6, 1], priority=2)
        self.assertEqual([t["served"] for t in arm["villages"]], [10, 6, 5])
        arm = allocate([25, 6, 1], priority=2)
        self.assertEqual([t["served"] for t in arm["villages"]], [10, 8, 6])

    def test_audit_detects_forged_flows_and_an_unauthorized_transfer(self):
        for field, bad in [
            ("opening", -1),
            ("opening", 25),
            ("stored", True),
            ("sent", 0),
            ("spill", 0.1),
            ("captured", 80),
            ("need", 0),
            ("served", 8),
        ]:
            arm = allocate([24, 0, 0])
            arm["villages"][0][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                basin.audit(arm, basin.DEFAULT)
        arm = allocate([24, 0, 0])
        for rules in (dict(withhold=[1]), dict(sharing=False), dict(reserve=12)):
            with self.assertRaises(ValueError):
                basin.audit(arm, dict(basin.DEFAULT, **rules))
        with self.assertRaises(ValueError):
            basin.audit(arm, basin.DEFAULT, False)

    def test_untrusted_charter_rejects_unknown_duplicate_and_ambiguous_values(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        path = folder / "draft.json"
        for changes in [
            dict(minimum=101),
            dict(priority=-1),
            dict(priority=7),
            dict(reserve=True),
            dict(reserve=25),
            dict(sharing=1),
            dict(withhold=[1, 1]),
            dict(withhold=[None]),
            dict(withhold=[7]),
            dict(force="send"),
        ]:
            path.write_text(json.dumps(dict(basin.DEFAULT, **changes)))
            with self.assertRaises(ValueError):
                basin.charter(path, 6)
        for raw in ('{"reserve":5,' + json.dumps(basin.DEFAULT)[1:], " " * 4097, "[]", "{}"):
            path.write_text(raw)
            with self.assertRaises(ValueError):
                basin.charter(path, 6)
        path.write_text(json.dumps(dict(basin.DEFAULT, withhold=[6, 2])))
        self.assertEqual(basin.charter(path, 6)["withhold"], [2, 6])
        link = folder / "alias"
        link.symlink_to(path)
        with self.assertRaises(ValueError):
            basin.charter(link, 6)

    def test_failed_peer_checks_and_unfavorable_seasons_fall_back(self):
        wet_right = tuple(4 if i % 8 >= 5 else 0 for i in range(64))
        wet_left = tuple(reversed(wet_right))
        plan = basin.Plan("G1-V1", basin.loom.PRIMITIVES["p2"], 1, 1, ("P1", "P3"))
        for review, season, reject in [
            ([wet_left, wet_left, wet_right], wet_right, True),
            ([wet_right] * 3, wet_left, True),
            ([wet_right] * 3, wet_right, False),
        ]:
            result = basin._study(config(trials=1), 2, 1, (plan,), ([wet_right] * 3, review, season))
            self.assertIs(result[3], reject)
            self.assertIs(result[0], basin.BASE if reject else plan)
            self.assertEqual(result[4], 3)
        for size in (3, 6, 12):
            for v in range(1, size + 1):
                self.assertEqual(
                    {basin._peer(g, v, size) for g in range(1, size)}, set(range(1, size + 1)) - {v}
                )

    def test_broken_composition_is_caught_by_an_independent_rebuild(self):
        with patch.object(basin.loom, "compose", return_value=tuple(reversed(range(64)))):
            with self.assertRaisesRegex(ValueError, "reproduce"):
                commons.simulate(config(), 3)

    def test_drought_can_be_off_and_plans_are_limited_to_four_per_village(self):
        state = {}
        for g in range(1, 20):
            state, row = basin.advance(config(villages=3, trials=8, drought_at=0), g, state)
            self.assertFalse(row["drought"])
            for a, arm in state.items():
                self.assertTrue(all(len(book) <= (0 if a == "fresh" else 4) for book in arm["books"]))

    def test_heritage_checks_tool_dependencies_before_a_new_trial(self):
        h = basin.heritage(ROOT / "reports/frontier/heritage")
        self.assertTrue(h["tools"])
        self.assertTrue(commons.simulate(config(heritage=h), 1)["timeline"])
        for mutation in [dict(steps=1), dict(left=h["tools"][0]["id"]), dict(target="extra")]:
            bad = deepcopy(h)
            bad["tools"][0].update(mutation)
            with self.assertRaisesRegex(ValueError, "inherited"):
                commons.simulate(config(heritage=bad), 1)
