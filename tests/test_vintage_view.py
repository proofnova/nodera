"""Rebuild the self-contained viewer and check every selectable weight."""

import base64
import hashlib
import io
import json
import re
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import vintage_bounds, vintages
from tools import build_vintage_view as view

REPORTS = Path(__file__).resolve().parents[1] / "reports"


class VintageViewTests(unittest.TestCase):
    def test_each_slider_position_matches_the_exact_open_intervals(self):
        rows = view.views(REPORTS)
        self.assertEqual(len(rows), 40)
        self.assertEqual(rows[0], [2220, 1784, 2010])
        limits = vintage_bounds.verify(REPORTS)["periods"]
        published = vintages.verify(REPORTS)["periods"]
        for i, (name, stats) in enumerate(limits.items()):
            block = rows[20 * i : 20 * (i + 1)]
            low, high = map(Fraction, stats["weight_interval_open"])
            prior = sum(abs(lag - actual) for lag, _, actual in block) * 10000
            mean = sum(abs(m - actual) for _, m, actual in block) * 10000
            for b in range(10001):
                total = sum(abs(lag * (10000 - b) + m * b - actual * 10000) for lag, m, actual in block)
                self.assertEqual(total < min(prior, mean), low < Fraction(b, 10000) < high)
                if b == 2500:
                    for key, value in (("prior", prior), ("mean30", mean), ("blend", total)):
                        self.assertEqual(str(Fraction(value, 60000000)), published[name]["mae_exact"][key])

    def test_scoped_csp_controls_and_embedded_aggregates(self):
        raw = view.render(REPORTS)
        self.assertEqual(raw, (REPORTS / "vintages/explorer.html").read_bytes().replace(b"\r\n", b"\n"))
        self.assertLess(len(raw), 30000)
        page = raw.decode()
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r"\bsrc=|\bhref=|\bfetch\(|\beval\(|localStorage|innerHTML|sessionStorage")
        self.assertIn('role="status"', page)
        self.assertIn("사전 판정 미달", page)
        self.assertIn("120/1271", page)
        for kind in ("script", "style"):
            (block,) = re.findall(f"<{kind}>(.*?)</{kind}>", page, re.S)
            stamp = base64.b64encode(hashlib.sha256(block.encode()).digest()).decode()
            self.assertIn(f"{kind}-src 'sha256-{stamp}'", page)
        for kind in ("number", "range"):
            self.assertIn(f'type="{kind}" min="0" max="100" step="0.01" value="25"', page)
        self.assertIn('<select id="year" aria-label=', page)
        (body,) = re.findall('<div hidden id="data">(.*?)</div>', page)
        self.assertEqual(json.loads(body), view.views(REPORTS))

    def test_edited_reports_cannot_generate_a_new_page(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(REPORTS / "vintages", root / "vintages")
        for filename in ("trials.csv", "summary.json"):
            path = root / "vintages" / filename
            content = path.read_bytes()
            path.write_bytes(content + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                view.render(root)
            path.write_bytes(content)

    def test_cli_refuses_overwrite_or_edited_page(self):
        page = Path(self.enterContext(TemporaryDirectory())) / "copy.html"
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            self.assertEqual(view.main(["--out", str(page)]), 0)
            self.assertEqual(view.main(["--check", str(page)]), 0)
            page.write_bytes(b"changed")
            for flag in ("--check", "--out"):
                with self.assertRaises(SystemExit):
                    view.main([flag, str(page)])
                self.assertEqual(page.read_bytes(), b"changed")
