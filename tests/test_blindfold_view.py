"""Verify the offline cards against predictions, anonymized visits, and published totals."""

import csv
import hashlib
import html
import json
import unittest
from pathlib import Path

from nodera import paired
from tools import build_blindfold_view as view
from tools.apprentice_view import _hash

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def rows(name):
    with (REPORTS / name / "trials.csv").open(encoding="ascii", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


class BlindfoldViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (REPORTS / "blindfold/explorer.html").read_text(encoding="utf-8")
        data = cls.page.split('<template id="data">')[1].split("</template>")[0]
        cls.cards = json.loads(html.unescape(data))

    def test_self_contained_and_reproducible(self):
        page = self.page
        license_text = html.unescape(page.split("<pre>")[1].split("</pre>")[0])
        self.assertEqual(hashlib.sha256(license_text.encode()).hexdigest(), view.LICENSE)
        self.assertEqual(view.render(self.cards, license_text), page.encode())
        self.assertEqual(page.count("<script"), 1)
        self.assertNotIn(" src=", page)
        self.assertIn("default-src 'none'", page)
        for kind in ("script", "style"):
            content = page.split("<" + kind + ">")[1].split("</" + kind + ">")[0]
            self.assertIn(kind + "-src 'sha256-" + _hash(content) + "'", page)
        self.assertNotIn(b"</template><script>", view.render(["</template><script>"], "<test>"))

    def test_each_prediction_and_input_count_is_traceable(self):
        visits = {(r["task"], int(r["index"])): r for r in rows("bounds") if r["split"] == "evaluation"}
        for name, prediction, solved, fit, totals in (
            ("blindfold", "prediction", "solved", "fit", (14, 20, 34)),
            ("paired", "visible", "visibleSolved", "visibleFit", (23, 33, 34)),
        ):
            complete = right = count = 0
            for card, r in zip(self.cards, rows(name), strict=True):
                self.assertEqual((card["id"], card["name"] + ".json"), (r["label"], r["task"]))
                self.assertEqual((card[fit], card[solved]), (int(r["fit"]), int(r["first"])))
                bits = []
                for i, t in enumerate(card["tests"]):
                    for key in ("visits", "empty", "lower", "upper"):
                        self.assertEqual(t[key], int(visits[r["task"], i][key]))
                    bits.append(int(t[prediction] == t["output"]))
                self.assertEqual("|".join(map(str, bits)), r["hits"])
                complete += all(bits)
                right += sum(bits)
                count += len(bits)
            self.assertEqual((complete, right, count), totals)

    def test_paired_design_retains_every_task_in_order(self):
        after, before, archive = rows("paired"), rows("blindfold"), rows("bounds")
        stats = paired.summarize(after, before, archive)
        self.assertEqual((len(stats["won"]), stats["lost"], stats["tied"], stats["net"]), (9, [], 15, 9))
        self.assertTrue(stats["criterion_met"])
        self.assertFalse(paired.summarize(before, before, archive)["gain_met"])
        for changed in (after[:-1], after[::-1], [dict(after[0], inputs="1"), *after[1:]]):
            with self.assertRaises(ValueError):
                paired.summarize(changed, before, archive)
        with self.assertRaises(ValueError):
            paired.summarize(after, before[::-1], archive)
