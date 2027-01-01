"""Water summaries expose losses by village, even when aggregate supply improves."""

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import basin, commons
from nodera.briefs import bilingual, explain
from nodera.store import encode

STUDY = Path(__file__).resolve().parents[1] / "reports" / "commons" / "study" / "commons-study.csv"


class CommonsBriefTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.single = self.root / "commons.json"
        self.study = self.root / "commons-study.csv"

    def report(self, *, sharing=True):
        config = dict(
            seed=3,
            villages=3,
            trials=4,
            drought_at=2,
            heritage=None,
            charters=[dict(generation=1, rules=dict(basin.DEFAULT, sharing=sharing))],
        )
        report = commons.simulate(config, 4)
        self.single.write_text(encode(report))
        return report

    def check(self, path, lang, kind):
        brief = explain(path, lang)
        self.assertEqual(brief["kind"], kind)
        self.assertEqual(brief["language"], lang)
        self.assertLessEqual(len(brief["text"]), 850)
        self.assertIn(brief["evidence"][0], brief["text"])
        self.assertNotIn(str(self.root), str(brief))
        self.assertTrue(brief["details"])
        if lang == "en":
            self.assertNotRegex(str(brief), "[가-힣]")
        for key in ("title", "summary", "impact", "caution", "next_step"):
            self.assertIn(brief[key], brief["text"])
        return brief

    def test_verified_run_surfaces_one_village_loss_under_an_overall_gain(self):
        rows = self.report()["timeline"]
        self.assertEqual(sum(r["commons"]["served"] - r["local"]["served"] for r in rows), 65)
        with patch.object(commons, "verify", wraps=commons.verify) as verify:
            ko = self.check(self.root, "ko", "commons")
            verify.assert_called_once_with(self.single)
        self.assertIn("1번 마을은 10단위 덜", ko["text"])
        self.assertIn("줄어든 마을은 1곳", ko["text"])
        en = self.check(self.single, "en", "commons")
        self.assertIn("Village 1 had the largest loss at 10 units", en["text"])
        self.assertTrue(any(d["title"] == "Generation 2 · Drought" for d in en["details"]))
        self.assertTrue(any("-10 units" in d["text"] for d in en["details"]))

    def test_automatic_handouts_reuse_one_replay_and_check_again_on_each_publication(self):
        self.report()
        with patch.object(commons, "verify", wraps=commons.verify) as verify:
            pair = bilingual(self.root)
            verify.assert_called_once_with(self.single)
            self.single.write_text("{}")
            with self.assertRaises(ValueError):
                bilingual(self.root)
            self.assertEqual(verify.call_count, 2)
        self.report()
        for language in ("ko", "en"):
            self.assertEqual(pair[language], explain(self.root, language))

    def test_no_transfers_and_an_amended_charter(self):
        config = self.report(sharing=False)["config"]
        text = explain(self.single, "en")["text"]
        self.assertIn("No village received less", text)
        self.assertIn("transferred 0 units", text)
        config["charters"].append(dict(generation=3, rules=dict(basin.DEFAULT, priority=2, withhold=[3])))
        self.single.write_text(encode(commons.simulate(config, 4)))
        details = {d["title"]: d["text"] for d in explain(self.single, "en")["details"]}
        self.assertIn("disabled", details["Rules from generation 1"])
        self.assertIn("preferred village 2", details["Rules from generation 3"])
        self.assertIn("exempt from giving 3", details["Rules from generation 3"])

    def test_forged_or_oversize_data_never_becomes_chat_content(self):
        report = self.report()
        report["timeline"][1]["commons"]["villages"][0]["design"] = "sensitive-string"
        self.single.write_text(encode(report))
        with self.assertRaises(ValueError) as caught:
            explain(self.root)
        self.assertNotIn("sensitive-string", str(caught.exception))
        with self.single.open("wb") as f:
            f.truncate((4 << 20) + 1)
        with patch.object(commons, "verify", side_effect=AssertionError), self.assertRaises(ValueError):
            explain(self.single)

    def test_published_paired_study_reports_hidden_losses_in_both_languages(self):
        ko = self.check(STUDY.parent, "ko", "commons_study")
        en = self.check(STUDY, "en", "commons_study")
        self.assertIn("+214.31", ko["summary"])
        self.assertIn("64회 중 33회", ko["evidence"][0])
        self.assertIn("384건 중 45건", ko["text"])
        self.assertIn("33 of the 64", en["text"])
        self.assertIn("45 of 384", en["text"])
        self.assertEqual(len(en["details"]), 4)
        self.assertIn("137.95", en["details"][0]["text"])

    def fixture(self):
        with STUDY.open(encoding="utf-8") as file:
            source = csv.DictReader(file)
            return [next(source) for _ in range(4)]

    def write(self, rows):
        with self.study.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

    def test_negative_aggregate_is_not_reported_as_a_gain(self):
        rows = self.fixture()
        # Synthetic counterexample with a ten-unit loss and no winning runs.
        rows[1].update(served="5512", unmet="428", commons_gain="-10")
        self.write(rows)
        en = self.check(self.root, "en", "commons_study")
        self.assertIn("-10.00", en["summary"])
        self.assertIn("No run showed an increase", en["evidence"][0])
        self.assertIn("2 of 6 matched", en["text"])

    def test_study_rejects_incomplete_repeated_and_inconsistent_pairs(self):
        sample = self.fixture()
        for bad in (sample[:3], sample + sample, sample + sample[:1]):
            self.write(bad)
            with self.assertRaises(ValueError):
                explain(self.study)
        for idx, field, value in (
            (0, "villages_worse", "1"),
            (1, "villages_worse", "7"),
            (1, "commons_gain", "0"),
            (1, "served", "5400"),
            (1, "sent", "1"),
            (1, "learned", "29"),
            (1, "reused", "NaN"),
            (2, "reused", "1"),
            (2, "drought_need", "-1"),
            (2, "drought_served", "99999"),
            (2, "drought_sent", "211"),
            (2, "worst", "101"),
            (2, "drought_worst", "1"),
            (2, "seed", "2"),
            (3, "arm", "sensitive-string"),
        ):
            rows = self.fixture()
            rows[idx][field] = value
            self.write(rows)
            with self.subTest(field=field, value=value), self.assertRaises(ValueError) as caught:
                explain(self.study)
            self.assertNotIn("sensitive-string", str(caught.exception))
