"""No dependence on downloaded benchmark data."""

import csv
import io
import json
import unittest
from pathlib import Path

from tools import study_unseen as study

ROOT = Path(__file__).resolve().parents[1]
A, B = ((1,),), ((2,),)


def task(a, b):
    return dict(
        train=[dict(input=[[a]], output=[[b]]), dict(input=[[b]], output=[[a]])],
        test=[dict(input=[[a]], output=[[0]]), dict(input=[[b]], output=[[0]])],
    )


class UnseenTests(unittest.TestCase):
    def test_overlap_ignores_order_and_never_needs_labels(self):
        t = task(1, 2)
        swap = dict(train=t["train"][::-1], test=[dict(input=x["input"]) for x in t["test"][::-1]])
        kept, stats = study._eligible({"a": t}, {"split": {"a": task(3, 4), "b": swap, "c": task(5, 6)}})
        self.assertEqual(list(kept["split"]), ["c"])
        self.assertEqual(stats["split"], dict(original=3, same_prompt=1, same_name=1, excluded=2))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            study._eligible({}, {"one": {"a": t}, "two": {"b": swap}})

    def test_credit_only_if_all_new_answers_are_targeted_and_every_query_matches(self):
        prev = (True, (A,), "old")
        hit = (False, (A,), "overlap_left_right")
        other = (False, (A,), "enclosures")
        late = (False, (B, A), "detour_right_through")
        for answers, expected in (
            ([prev, hit], (1, 0)),
            ([other, hit], (0, 1)),
            ([hit, late], (0, 0)),
            ([prev, prev], (0, 0)),
        ):
            r = study._row("split", "task", answers, [A, A])
            self.assertEqual((r["targeted_gain"], r["other_gain"]), expected)
            self.assertEqual(r["extended_three"], 1)
            self.assertEqual(study._block([r])["criterion_met"], bool(expected[0]))

    def test_original_failures_remain_visible(self):
        src = ROOT / "reports/unseen"
        summary = json.loads((src / "summary.json").read_bytes())
        raw = (src / "trials.csv").read_text()
        self.assertEqual(study._digest(raw.encode()), summary["trials_sha256"])
        self.assertFalse(summary["criterion_met"])
        rows = list(csv.DictReader(io.StringIO(raw)))
        self.assertEqual(len(set(row["task"] for row in rows)), 347)
        for split, (original, n, queries) in study.EXPECTED.items():
            block = [r for r in rows if r["split"] == split]
            self.assertEqual((len(block), sum(int(r["inputs"]) for r in block)), (n, queries))
            self.assertEqual(summary["overlap"][split]["excluded"], original - n)
            self.assertTrue(all(r["extended_coverage"] == r["extended_first"] == "0" for r in block))
