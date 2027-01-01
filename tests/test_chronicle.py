"""Synthetic public records only. No simulation, backend or network is required."""

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera.chronicle import build


def row(generation, condition="inherit", **patch):
    data = {
        "generation": generation,
        "seed": 100 + generation,
        "agents": 8,
        "last_turn": 80,
        "condition": condition,
        "dreams": 1,
        "proposals": 1,
        "accepted": 1,
        "rejected": 0,
        "retired": 0,
        "inherited": int(generation > 1 and condition == "inherit"),
        "active": 1,
        "inherited_works": 0,
        "new_works": 2,
        "remixes": 0,
        "signals": 36,
        "hits": 10,
        "trials": 20,
        "early_hits": 2,
        "early_trials": 4,
        "used": 3,
        "correct": 2,
        "without_rule_hits": 1,
        "discoveries": [
            {
                "id": f"g{generation}.h1",
                "word": "02",
                "meaning": 1,
                "support": 10,
                "trials": 12,
                "roots": 3,
                "state": "accepted",
            }
        ],
    }
    return {**data, **patch}


class ChronicleTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "world"

    def text(self):
        return (self.path / "chronicle.md").read_text(encoding="utf-8")

    def csv_rows(self):
        with (self.path / "generations.csv").open(encoding="utf-8") as file:
            return list(csv.DictReader(file))

    def test_out_of_order_inputs_pair_descendants_only_and_keep_pooled_rates_distinct(self):
        data = [
            row(1, hits=19),
            row(1, "reset", hits=2),
            row(2, early_hits=3, hits=15),
            row(2, "reset", early_hits=1, hits=5),
            row(3, early_hits=3, early_trials=6),
            row(3, "reset"),
            row(4, early_hits=0, hits=8, trials=40),
            row(4, "reset"),
        ]
        result = build(reversed(data), self.path)
        self.assertEqual((result["generations"], result["runs"], result["paired"]), (4, 8, True))
        early = result["transfer"]["early"]
        self.assertEqual((early["wins"], early["ties"], early["losses"]), (1, 1, 1))
        self.assertEqual((early["pairs"], early["eligible"]), (3, 3))
        self.assertEqual(early["inherit"]["hits"], 6)
        self.assertEqual(early["inherit"]["trials"], 14)
        self.assertEqual((early["min_gap_pp"], early["max_gap_pp"]), (-50, 50))
        self.assertEqual(early["mean_gap_pp"], 0)
        self.assertAlmostEqual(early["pooled_gap_pp"], 100 * (6 / 14 - 5 / 12))
        self.assertAlmostEqual(result["transfer"]["overall"]["mean_gap_pp"], (50 + 0 - 30) / 3)
        self.assertEqual(result, json.loads((self.path / "civilization.json").read_bytes()))
        csv_rows = self.csv_rows()
        self.assertEqual([int(r["generation"]) for r in csv_rows], [1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual([r["condition"] for r in csv_rows], ["inherit", "reset"] * 4)
        self.assertEqual([r["early_gap_pp"] for r in csv_rows], ["", "", "50.0", "", "0.0", "", "-50.0", ""])
        self.assertIn("1 / 1 / 1", self.text())

    def test_matched_rule_forecasts_exclude_rows_without_counterfactual(self):
        first = row(1, correct=3)
        del first["without_rule_hits"]
        result = build([first, row(2), row(3, used=1, correct=0, without_rule_hits=1)], self.path)
        totals = result["conditions"]["inherit"]
        self.assertEqual(totals["used"], 7)
        self.assertIsNone(totals["without_rule_hits"])
        self.assertEqual(
            totals["rule_comparison"], {"used": 4, "correct": 2, "without_rule_hits": 2, "gap_pp": 0}
        )
        self.assertEqual(self.csv_rows()[0]["without_rule_hits"], "")

    def test_unpaired_single_generation_is_not_evidence_of_transfer(self):
        result = build([row(1)], self.path)
        self.assertFalse(result["paired"])
        self.assertNotIn("reset", result["conditions"])
        self.assertIsNone(result["transfer"]["overall"]["mean_gap_pp"])
        self.assertIsNone(result["conditions"]["inherit"]["descendants"]["early"]["accuracy"])
        self.assertIn("계산할 수 없습니다", self.text())
        self.assertNotIn("None", self.text())

    def test_missing_denominators_do_not_create_ties(self):
        missing = dict(hits=0, trials=0, early_hits=0, early_trials=0, correct=0, used=0, without_rule_hits=0)
        result = build([row(1), row(1, "reset"), row(2, **missing), row(2, "reset")], self.path)
        for item in result["transfer"].values():
            self.assertEqual((item["pairs"], item["eligible"], item["ties"]), (1, 0, 0))
            self.assertIsNone(item["mean_gap_pp"])
            self.assertIsNone(item["pooled_gap_pp"])
        self.assertIn("—", self.text())
        self.assertNotIn("nan", self.text().lower())

    def test_public_fields_only_and_no_double_count_of_inherited_remixes(self):
        first = row(1, events=["PRIVATE"], motifs=["012"], inherited_listeners=0, listener_pairs=0)
        first["discoveries"][0]["authors"] = ["PRIVATE"]
        second = row(
            2,
            new_works=4,
            remixes=3,
            inherited_works=2,
            active=2,
            inherited_listeners=2,
            listener_pairs=3,
            motifs=["012", "301"],
        )
        second["discoveries"][0]["meaning"] = 0
        result = build([first, second], self.path)
        totals = result["conditions"]["inherit"]
        self.assertEqual((totals["new_works"], totals["remixes"], totals["active"]), (6, 3, 2))
        self.assertEqual(totals["motifs"][0], {"word": "012", "generations": 2})
        self.assertEqual(totals["inherited_listeners"], 2)
        self.assertIn("| 1 | `2` | `0` |", self.text())
        self.assertIn("| 2 | `0` | `2` |", self.text())
        self.assertIn("새 작품 6개 중 3개", self.text())
        self.assertEqual(
            {p.name for p in self.path.iterdir()}, {"civilization.json", "generations.csv", "chronicle.md"}
        )
        for path in self.path.iterdir():
            self.assertNotIn(b"PRIVATE", path.read_bytes())

    def test_validation_failure_preserves_previous_files(self):
        build([row(1)], self.path)
        original = {p.name: p.read_bytes() for p in self.path.iterdir()}
        for broken in (
            [],
            [row(2)],
            [row(1), row(3)],
            [row(1), row(1)],
            [row(1), row(2), row(1, "reset")],
            [row(1), row(2, "reset")],
            [row(1), row(1, "reset", seed=0)],
            [row(1), row(1, "reset", agents=9)],
            [row(1, hits=30)],
            [row(1, remixes=3)],
            [row(1, without_rule_hits=4)],
            [row(1, generation_number="ignored", agents=True)],
            [row(1, motifs=["not-a-motif"])],
            [row(1, discoveries=[{"id": "bad"}])],
            [row(1, discoveries=[dict(row(1)["discoveries"][0], id="private note")])],
            [row(1, discoveries=[dict(row(1)["discoveries"][0], state="private note")])],
        ):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                build(iter(broken), self.path)
            self.assertEqual({p.name: p.read_bytes() for p in self.path.iterdir()}, original)

    def test_large_generator_has_bounded_json_but_complete_csv(self):
        result = build((row(i) for i in range(500, 0, -1)), self.path)
        self.assertEqual(result["conditions"]["inherit"]["discovery_count"], 500)
        self.assertEqual(len(result["discoveries"]), result["discovery_limit_per_condition"])
        self.assertEqual(
            [item["generation"] for item in result["timeline"]], [1, 2, 3, 4, 497, 498, 499, 500]
        )
        rows = self.csv_rows()
        self.assertEqual(len(rows), 500)
        self.assertEqual(json.loads(rows[-1]["discoveries"])[0]["id"], "g500.h1")
