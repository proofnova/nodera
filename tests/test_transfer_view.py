"""Verify the offline explorer, its CSP and the source-to-display mapping."""

import base64
import csv
import hashlib
import json
import re
import unittest
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from tools.build_transfer_view import ROOT, render


class TransferViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = render(ROOT).decode()
        cls.data = json.loads(cls.page.split("const data=")[1].split(";\n")[0])

    def test_shipped_page_is_reproducible_and_self_contained(self):
        self.assertEqual(self.page, (ROOT / "transmission/explorer.html").read_text(encoding="utf8"))
        self.assertLess(len(self.page.encode()), 50_000)
        self.assertIn("default-src 'none'", self.page)
        for tag in ("script", "style"):
            (body,) = re.findall(f"<{tag}>(.*?)</{tag}>", self.page, re.DOTALL)
            digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'", self.page)
        self.assertNotRegex(
            self.page,
            r"(?i)https?:|<form|<input|fetch\(|XMLHttpRequest|localStorage|sessionStorage|indexedDB|\.innerHTML",
        )
        ids = re.findall(' id="([^"]+)"', self.page)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(set(re.findall(r'(?:put|el)\("(\w+)"', self.page)) <= set(ids))
        choices = set(re.findall('<select id="([^"]+)"', self.page))
        self.assertEqual(choices, {"episode", "domain", "fold"})
        self.assertEqual(choices, set(re.findall('<label for="([^"]+)"', self.page)))

    def test_every_episode_preserves_powers_costs_and_overhead(self):
        episodes = self.data["episodes"]
        self.assertEqual(len(episodes), 64)
        with (ROOT / "transmission/trials.csv").open() as fp:
            for item, source in zip(episodes, csv.DictReader(fp), strict=True):
                for field, key in [("sent", "source_rule"), ("found", "different_rule")]:
                    self.assertEqual([2 * x for x in item[field]], list(map(int, source[key].split("|"))))
                for key in ("source", "same", "same_solo", "different", "different_solo"):
                    self.assertEqual(item[key], int(source[key + "_probes"]))
        self.assertEqual(sum(e["different"] - e["different_solo"] for e in episodes), 31)
        for suffix, expected in [("_solo", 17314), ("", 11603)]:
            self.assertEqual(
                sum(e["source"] + e["same" + suffix] + e["different" + suffix] for e in episodes), expected
            )
            self.assertIn(f"{expected:,}회", self.page)

    def test_all_rows_and_failure_are_visible_with_correct_units(self):
        for key, count, unit in (("trees", 31, "세제곱피트"), ("diamonds", 53920, "캐럿")):
            domain = self.data["domains"][key]
            folds = domain["folds"]
            self.assertEqual(len(folds), 5)
            self.assertEqual(sum(r["test"] for r in folds), count)
            self.assertIn(unit, self.page)
            for method in ("local", "transfer"):
                self.assertAlmostEqual(
                    sum(r["test"] * r[method] for r in folds) / count, domain["mae"][method]
                )
        trees = self.data["domains"]["trees"]
        self.assertIn("26.77%", self.page)
        self.assertEqual([i for i, r in enumerate(trees["folds"]) if r["transfer"] > r["local"]], [2])
        fold = trees["folds"][2]
        self.assertEqual(round(100 * (fold["transfer"] / fold["local"] - 1), 2), 77.13)

    def test_changed_source_cannot_be_published(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        files = [
            "transmission/trials.csv",
            "measurements/trials.csv",
            "measurements/satellites.csv",
            "transmission/summary.json",
            "measurements/summary.json",
        ]
        for name in files:
            (root / name).parent.mkdir(exist_ok=True)
            copyfile(ROOT / name, root / name)
        for name in files:
            with self.subTest(name=name):
                path = root / name
                path.write_bytes(path.read_bytes() + b" ")
                with self.assertRaises(ValueError):
                    render(root)
                copyfile(ROOT / name, path)
