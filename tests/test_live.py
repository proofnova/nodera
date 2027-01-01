"""Synthetic outcomes check the design and the arithmetic. None is research evidence."""

import copy
import json
import unittest
from fractions import Fraction
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import live

ROOT = Path(__file__).resolve().parents[1]


def session(design, n):
    return dict(
        version=1,
        bank=design["bank"],
        session=f"{n:032x}",
        mask=n % 64,
        consent=True,
        responses=[
            dict(
                id=t["id"],
                first=(t["correct"] + 1) % 3,
                final=t["correct"] if live.assigned(n % 64, i) else (t["correct"] + 1) % 3,
            )
            for i, t in enumerate(design["tasks"])
        ],
    )


class LiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = live.bank()

    def test_bank_is_frozen_distinct_and_has_imperfect_advice_in_both_arms(self):
        d = self.design
        self.assertEqual(d["bank"], "46c9e872e93b3322f20b6c00ed22d902f9253badcf718ecdb1568d1556f74e7e")
        self.assertEqual(live.render(), (ROOT / "reports/live/pilot.html").read_text(encoding="utf8"))
        self.assertEqual(len({t["id"] for t in d["tasks"]}), 12)
        for i, t in enumerate(d["tasks"]):
            self.assertEqual(len({json.dumps(g) for g in t["choices"]}), 3)
            self.assertEqual(t["choices"][t["correct"]], live._design(i % 6, t["query"]))
        for mask in range(64):
            shown = [t for i, t in enumerate(d["tasks"]) if live.assigned(mask, i)]
            self.assertEqual(len(shown), 6)
            self.assertEqual(sum(t["correct"] != t["proposal"] for t in shown), 2)
            self.assertTrue(all(live.assigned(mask, j) != live.assigned(mask, j + 6) for j in range(6)))

    def test_sign_swap_matches_exhaustive_enumeration_including_ties(self):
        for vals in ([2, 1, 0, -1, 2, -2], [-1, 1], [0, 0], [1] * 8, [-1] * 8):
            totals = [
                sum(x * s for x, s in zip(vals, signs, strict=True))
                for signs in product((-1, 1), repeat=len(vals))
            ]
            self.assertEqual(live._tail(vals), Fraction(sum(v >= sum(vals) for v in totals), len(totals)))

    def test_fixed_sample_stops_early_peeking_and_never_authenticates(self):
        records = [session(self.design, n) for n in range(64)]
        for n in (0, 1, 63):
            r = live.analyze(records[:n], self.design)
            self.assertEqual(r["status"], "pending")
            self.assertIsNone(r["criterion_met"])
            self.assertNotIn("advice", r)
        result = live.analyze(records, self.design)
        self.assertEqual(result["advice"]["corrected"], 384)
        self.assertEqual(result["difference"], 1)
        self.assertEqual(Fraction(result["randomization_p_exact"]), Fraction(1, 2**384))
        self.assertTrue(result["criterion_met"])
        self.assertFalse(result["live_effect_established"])
        self.assertEqual(result["status"], "complete_unverified")
        self.assertNotIn(records[2]["session"], json.dumps(result))
        for bad in (records + [records[0]], records[:1] * 2):
            with self.assertRaises(ValueError):
                live.analyze(bad, self.design)
        for r in records:
            for response in r["responses"]:
                response["final"] = response["first"]
        result = live.analyze(records, self.design)
        self.assertEqual(result["randomization_p"], 1)
        self.assertFalse(result["criterion_met"])

    def test_a_positive_effect_fails_if_it_destroys_extra_correct_answers(self):
        records = [session(self.design, n) for n in range(64)]
        entry = records[1]["responses"][0]
        target = self.design["tasks"][0]["correct"]
        entry.update(first=target, final=(target + 1) % 3)
        result = live.analyze(records, self.design)
        self.assertGreater(result["difference"], 0.9)
        self.assertLess(result["randomization_p"], 0.05)
        self.assertEqual(result["advice"]["lost"], 1)
        self.assertFalse(result["criterion_met"])

    def test_invalid_records_and_symlinks_fail_closed(self):
        src = session(self.design, 0)
        for change in (
            dict(consent=1),
            dict(consent=False),
            dict(version=True),
            dict(mask=True),
            dict(mask=64),
            dict(session="x"),
            dict(bank="x"),
            dict(responses=[]),
            dict(name="PRIVATE"),
        ):
            with self.assertRaises(ValueError):
                live.analyze([dict(src, **change)], self.design)
        for change in (dict(first=False), dict(final=3), dict(id="p02"), dict(correct=2)):
            r = copy.deepcopy(src)
            r["responses"][0].update(change)
            with self.assertRaises(ValueError):
                live.analyze([r], self.design)
        folder = Path(self.enterContext(TemporaryDirectory()))
        path = folder / "a.json"
        path.write_text(json.dumps(src))
        self.assertEqual(live.summarize(folder)["sessions"], 1)
        (folder / "b.json").symlink_to(path)
        with self.assertRaises(ValueError):
            live.summarize(folder)
