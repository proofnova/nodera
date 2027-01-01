"""The offline explorer exposes only the six checked aggregate flow diagrams."""

import base64
import hashlib
import io
import json
import re
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import build_advice_view as view

REPORTS = Path(__file__).resolve().parents[1] / "reports"


class AdviceViewTests(unittest.TestCase):
    def test_every_filter_conserves_counts_and_matches_the_study(self):
        cases = view.views(REPORTS)
        self.assertEqual(set(cases), {"unlimited", "seven_seconds"})
        expected = {
            "unlimited": [(2400, 1233, 1600, 1987, 764, 10), (1039, 864, 864, 896, 37, 5)],
            "seven_seconds": [(2400, 1286, 1600, 1917, 659, 28), (1060, 899, 899, 899, 15, 15)],
        }
        for time, by_group in cases.items():
            self.assertEqual(set(by_group), {"all", "same", "different"})
            for key, count in by_group["all"].items():
                self.assertEqual(count, by_group["same"][key] + by_group["different"][key])
            for group, wanted in zip(("all", "same"), expected[time], strict=True):
                row = by_group[group]
                kept, fixed, lost, missed = [
                    row[key] for key in ("retained", "recoveries", "losses", "missed")
                ]
                self.assertEqual(
                    (kept + fixed + lost + missed, kept + lost, row["advice"], kept + fixed, fixed, lost),
                    wanted,
                )

    def test_bundled_page_pins_style_script_and_only_contains_aggregates(self):
        raw = view.render(REPORTS)
        self.assertEqual(raw, (REPORTS / "advice/explorer.html").read_bytes().replace(b"\r\n", b"\n"))
        self.assertLess(len(raw), 30000)
        source = raw.decode()
        self.assertIn("default-src 'none'", source)
        self.assertNotRegex(
            source, r"\bsrc=|\bhref=|\bfetch\(|\beval\(|localStorage|innerHTML|Participant_ID"
        )
        self.assertIn('role="status"', source)
        for kind in ("script", "style"):
            (block,) = re.findall(f"<{kind}>(.*?)</{kind}>", source, re.S)
            stamp = base64.b64encode(hashlib.sha256(block.encode()).digest()).decode()
            self.assertIn(f"{kind}-src 'sha256-{stamp}'", source)
        (data,) = re.findall('<div hidden id="data">(.*?)</div>', source)
        self.assertEqual(json.loads(data), view.views(REPORTS))
        for field in ("unlimited", "seven_seconds", "all", "same", "different"):
            self.assertRegex(source, f'<button id="{field}" aria-pressed="(true|false)">')

    def test_modified_reports_fail_before_page_generation(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        target = root / "advice"
        target.mkdir()
        files = [target / name for name in ("summary.json", "trials.csv")]
        for path in files:
            shutil.copyfile(REPORTS / "advice" / path.name, path)
        for path in files:
            clean = path.read_bytes()
            path.write_bytes(clean + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                view.render(root)
            path.write_bytes(clean)

    def test_cli_compares_rebuilt_file_and_does_not_replace_existing_work(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "copy.html"
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(view.main(["--out", str(path)]), 0)
            self.assertEqual(view.main(["--check", str(path)]), 0)
            path.write_text("local changes", encoding="utf-8")
            for action in ("--out", "--check"):
                with self.assertRaises(SystemExit):
                    view.main([action, str(path)])
                self.assertEqual(path.read_text(encoding="utf-8"), "local changes")
