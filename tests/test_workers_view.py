"""Published IPC explorer must stand alone and retain every paired observation."""

import csv
import io
import json
import re
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import build_workers_view as view
from tools.apprentice_view import _hash

ROOT = Path(__file__).resolve().parents[1] / "reports"
PAGE = ROOT / "batches" / "explorer.html"


class WorkerViewTests(unittest.TestCase):
    def test_complete_offline_page_and_integrity(self):
        page = PAGE.read_text(encoding="utf-8")
        self.assertEqual(page.encode(), view.render(ROOT))
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r"\bsrc=|\bhref=|\bfetch\(|\beval\(|localStorage|XMLHttpRequest")
        self.assertIn('role="status"', page)
        self.assertIn('aria-live="polite"', page)
        self.assertIn('select id="seed" aria-label=', page)
        for kind in ("script", "style"):
            (content,) = re.findall(f"<{kind}>(.*?)</{kind}>", page, re.S)
            self.assertIn(f"{kind}-src 'sha256-{_hash(content)}'", page)
        for attr, keys in (("family", ("mixed", "layered")), ("study", ("workers", "batches"))):
            for value in keys:
                self.assertRegex(page, f'data-{attr}="{value}" aria-pressed="(true|false)"')

    def test_all_512_runs_and_filters_match_original_csv_and_findings(self):
        page = PAGE.read_text(encoding="utf-8")
        (payload,) = re.findall('<div hidden id="data">(.*?)</div>', page)
        data = json.loads(payload)
        self.assertEqual(set(data), {"workers", "batches"})
        for name, families in data.items():
            with (ROOT / name / "trials.csv").open(encoding="ascii", newline="") as stream:
                trials = list(csv.DictReader(stream))
            report = json.loads((ROOT / name / "summary.json").read_bytes())
            self.assertEqual(set(families), {"layered", "mixed"})
            seen = []
            for family, cases in families.items():
                self.assertEqual(len(cases), 32)
                wins = 0
                for case in cases:
                    runs = case["runs"]
                    self.assertEqual(len(runs), 4)
                    a, b, c, d = [r["ledger"] for r in runs]
                    self.assertTrue(a != b and (a, b) == (d, c))
                    for r in runs:
                        seen.append(r["run"])
                        source = trials[r["run"] - 1]
                        self.assertEqual((family, case["seed"]), (source["family"], int(source["seed"])))
                        self.assertEqual(r["ledger"], source["arm"] == "ledger")
                        self.assertEqual(r["ns"], int(source["elapsed_ns"]))
                        self.assertEqual(r["proposals"], int(source["proposals"]))
                        self.assertEqual(r["requests"], int(source["requests"]))
                        self.assertEqual(
                            r["bytes"], int(source["request_bytes"]) + int(source["reply_bytes"])
                        )
                        self.assertEqual(r["solved"], int(source["cumulative"].split("|")[-1]))
                    wins += sum(r["ns"] if r["ledger"] else -r["ns"] for r in runs) > 0
                self.assertEqual(wins, report["families"][family]["wins"])
            self.assertEqual(sorted(seen), list(range(1, 257)))

    def test_tampered_inputs_and_output_rejected(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        for study in ("workers", "batches"):
            (root / study).mkdir()
            for name in ("summary.json", "trials.csv"):
                shutil.copyfile(ROOT / study / name, root / study / name)
        for study in ("workers", "batches"):
            path = root / study / "trials.csv"
            clean = path.read_bytes()
            path.write_bytes(clean + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                view.render(root)
            path.write_bytes(clean)
        path = root / "copy.html"
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(view.main(["--out", str(path)]), 0)
            self.assertEqual(view.main(["--check", str(path)]), 0)
            path.write_bytes(b"local edit")
            for mode in ("--out", "--check"):
                with self.assertRaises(SystemExit):
                    view.main([mode, str(path)])
                self.assertEqual(path.read_bytes(), b"local edit")
