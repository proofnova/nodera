"""Check the offline explorer against the historical replay and verify its publication boundary."""

import base64
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from tests.test_observatory import Document
from tools import history_view, study_history


class HistoryViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = history_view.render()
        cls.document = Document(cls.page)
        cls.data = json.loads(cls.document.payloads[1])

    def test_full_chronology_and_preceding_scores(self):
        report = self.data
        self.assertEqual(report["windows"], [1, 5, 10, 30])
        self.assertEqual(report["first"], 1911)
        self.assertEqual(len(report["annual"]), 110)
        self.assertEqual(len(report["errors"]), 110)
        self.assertEqual([r["year"] for r in report["rows"]], list(range(1921, 2021)))
        for i, row in enumerate(report["rows"]):
            self.assertEqual(row["actual"], report["annual"][i + 10])
            self.assertEqual(row["errors"], report["errors"][i + 10])
            for j, value in enumerate(row["prior"]):
                self.assertAlmostEqual(value, sum(e[j] for e in report["errors"][i : i + 10]) / 10)
            selected = report["windows"].index(row["choice"])
            self.assertEqual(row["prior"][selected], min(row["prior"]))
            self.assertAlmostEqual(row["chosen"], row["means"][selected])
            self.assertAlmostEqual(abs(row["chosen"] - row["actual"]), row["errors"][selected])

    def test_hindsight_is_distinct_from_selection_and_the_first_block_fails(self):
        row = self.data["rows"][1998 - 1921]
        self.assertEqual((row["choice"], row["closest"]), (10, [1]))
        self.assertEqual((row["chosen"], row["actual"], row["errors"][2]), (0.351, 0.61, 0.259))
        self.assertEqual(self.data["rows"][1963 - 1921]["closest"], [1, 5])
        self.assertFalse(self.data["passed"])
        self.assertEqual([b["criterion_met"] for b in self.data["blocks"]], [False, True])
        published = json.loads((history_view.SOURCE / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(self.data["blocks"], published["blocks"])

    def test_offline_document_only_links_out_on_request(self):
        style, payload, script = self.document.payloads
        self.assertNotRegex(payload, r"[<>&]")
        self.assertNotIn("@import", style)
        self.assertNotRegex(script, r"\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|eval|innerHTML)\b")
        for tag, attrs in self.document.elements:
            self.assertNotIn("src", attrs)
            self.assertFalse(any(key.startswith("on") for key in attrs))
            if "href" in attrs and not attrs["href"].startswith("#"):
                self.assertEqual(tag, "a")
                link = urlsplit(attrs["href"])
                self.assertEqual(link.scheme, "https")
                self.assertIn(link.netloc, {"www.nasa.gov", "data.giss.nasa.gov", "github.com"})
                self.assertEqual(attrs["rel"], "noopener noreferrer")
        (policy,) = [
            a["content"]
            for t, a in self.document.elements
            if t == "meta" and a.get("http-equiv") == "Content-Security-Policy"
        ]
        self.assertIn("default-src 'none'", policy)
        self.assertNotIn("unsafe", policy)
        for kind, text in [("style", style), ("script", script)]:
            digest = base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()
            self.assertIn(f"{kind}-src 'sha256-{digest}'", policy)

    def test_refuse_mismatched_files_before_embedding(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "history"
            study_history.study(root)
            for name in ("annual.csv", "forecasts.csv", "results.json"):
                with self.subTest(name=name):
                    path = root / name
                    original = path.read_bytes()
                    path.write_bytes(original + b"</script>")
                    with self.assertRaisesRegex(ValueError, name):
                        history_view.render(root)
                    path.write_bytes(original)

    def test_checked_in_page_matches_standalone_command_without_overwrite(self):
        self.assertEqual((history_view.SOURCE / "explorer.html").read_text(encoding="utf-8"), self.page)
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "subdir" / "explorer.html"
            args = [sys.executable, str(Path(history_view.__file__).resolve()), "--out", str(dest)]
            subprocess.run(args, cwd=tmp, capture_output=True, check=True)
            self.assertEqual(dest.read_text(encoding="utf-8"), self.page)
            dest.write_bytes(b"existing file")
            self.assertNotEqual(subprocess.run(args, cwd=tmp, capture_output=True).returncode, 0)
            self.assertEqual(dest.read_bytes(), b"existing file")
