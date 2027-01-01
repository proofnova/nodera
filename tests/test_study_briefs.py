"""Only exact, published summaries are eligible for study sharing."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import academy, briefs, channels
from nodera.__main__ import main
from nodera.inbox import Inbox

REPORTS = Path(__file__).resolve().parents[1] / "reports"
STUDIES = ("relay", "confirmation", "transfer")


class StudyBriefTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "summary.json"

    def test_exact_published_results_and_independent_decisions(self):
        for key, counts, details in zip(STUDIES, ("7/8", "8/8", "0/6"), (8, 8, 6), strict=True):
            with self.subTest(key=key):
                data = briefs.bilingual(REPORTS / key)
                for lang, result in data.items():
                    self.assertEqual((result["kind"], result["language"]), ("research", lang))
                    self.assertIn(counts, result["text"])
                    self.assertLessEqual(len(result["text"]), 850)
                    self.assertEqual(len(result["details"]), details)
                    self.assertIn(result["caution"], result["text"])
                    self.assertNotIn("https://", json.dumps(result))
                ko, en = data["ko"]["text"], data["en"]["text"]
                self.assertNotRegex(json.dumps(data["en"], ensure_ascii=False), r"[가-힣]")
                self.assertIn("개별 기록은 확인하지 않았습니다", ko)
                self.assertIn("individual records were not checked", en)
                if key != "transfer":
                    self.assertIn("실제 소요 시간", ko)
                    self.assertIn("elapsed time", en)
                if key == "relay":
                    self.assertIn("19승, 39동점, 6패", ko)
                    self.assertIn("failed overall", en)
                    self.assertIn("0.01463", en)
                elif key == "confirmation":
                    self.assertIn("571승, 399동점, 54패", ko)
                    self.assertIn("7/8", ko)
                    self.assertIn("first study fell short at 7/8", en)
                    self.assertIn("1,024", en)
                else:
                    self.assertIn("허리케인", ko)
                    self.assertIn("30-year mean", en)
                    self.assertIn("revised historical", en)

    def test_only_summary_bytes_are_needed_including_crlf_checkouts(self):
        for key in STUDIES:
            with self.subTest(key=key):
                source = REPORTS / key / "summary.json"
                self.path.write_bytes(source.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
                self.assertEqual(briefs.bilingual(self.root), briefs.bilingual(source))
                for name in ("trials.csv", "annual.csv", "forecasts.csv"):
                    (self.root / name).write_text("not evidence", encoding="ascii")
                self.assertEqual(briefs.explain(self.path), briefs.explain(source))

    def test_reject_tampering_unpublished_metadata_and_wrong_entry_point(self):
        for key in STUDIES:
            raw = (REPORTS / key / "summary.json").read_bytes()
            obj = json.loads(raw)
            for altered in (
                raw + b" ",
                json.dumps(obj).encode(),
                json.dumps(dict(obj, private="secret-text")).encode(),
                json.dumps(dict(obj, criterion_met=not obj["criterion_met"])).encode(),
            ):
                self.path.write_bytes(altered)
                with self.subTest(key=key), self.assertRaises(ValueError) as caught:
                    briefs.explain(self.path)
                self.assertNotIn("secret-text", str(caught.exception))
            self.path.write_bytes(raw)
            with patch.object(academy, "findings", return_value={"items": []}), self.assertRaises(ValueError):
                briefs.explain(self.path)
            wrong = self.root / "t18-summary.json"
            wrong.write_bytes(raw)
            with self.assertRaises(ValueError):
                briefs.explain(wrong)

    def test_ordinary_world_summaries_keep_their_own_reader(self):
        original = REPORTS / "t18-summary.json"
        self.path.write_bytes(original.read_bytes())
        with patch.object(academy, "findings", side_effect=AssertionError):
            self.assertEqual(briefs.explain(original), briefs.explain(self.path))
            self.assertEqual(briefs.explain(self.path)["kind"], "world")

    def test_share_to_local_inbox_only(self):
        inbox = self.root / "inbox"
        sources = [str(REPORTS / key / "summary.json") for key in STUDIES]
        with (
            patch.object(sys, "argv", ["nodera", "share", *sources, "--lang", "en", "--inbox", str(inbox)]),
            patch.object(channels, "send", side_effect=AssertionError) as send,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(main(), 0)
        send.assert_not_called()
        with Inbox(inbox) as box:
            events = box.list_events()
        self.assertEqual(len(events), 3)
        self.assertEqual({e["type"] for e in events}, {"org.nodera.research.brief"})
        self.assertEqual(
            {e["data"]["text"] for e in events}, {briefs.explain(s, "en")["text"] for s in sources}
        )
