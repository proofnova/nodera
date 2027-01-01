"""Only verified aggregate comparisons should reach the human inbox."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import academy, briefs, channels, research
from nodera.__main__ import main
from nodera.inbox import Inbox

SECRET = "private-study-canary"
EXAMPLE = Path(__file__).resolve().parents[1] / "reports" / "research" / "learning-record.json"


class ResearchBriefTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "research-record.json"
        self.inbox = self.root / "inbox"
        sources = [
            dict(
                id=f"{SECRET}-{field}",
                field=field,
                topic=SECRET,
                title=SECRET,
                url=f"https://example.org/{SECRET}/{field}",
                lesson=SECRET,
                question=SECRET,
                tags=[SECRET],
            )
            for field in ("agriculture", "humanities")
        ]
        self.note = dict(
            schema_version=1,
            sources=[r["id"] for r in sources],
            question=SECRET,
            method=SECRET,
            falsifier=SECRET,
        )
        self.plan = research.register(academy.review(self.note, sources), SECRET, "lower", 8)

    def batch(self, plan, marker, value):
        source = self.root / "input.csv"
        lines = [f"{SECRET}-{marker}-{i},41928376,{value}" for i in range(8)]
        source.write_text("pair,control,candidate\n" + "\n".join(lines) + "\n", encoding="utf-8")
        return research.record_evidence(plan, source)

    def write(self, record):
        self.path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return self.path

    def private(self, value):
        for forbidden in (
            SECRET,
            self.plan["plan_id"],
            "41928376",
            "agriculture",
            "humanities",
            "example.org",
        ):
            self.assertNotIn(forbidden, value)

    def call(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with (
            redirect_stdout(out),
            redirect_stderr(err),
            patch.object(sys, "argv", ["nodera", *map(str, args)]),
            patch.object(channels, "send", side_effect=AssertionError) as send,
        ):
            try:
                result = main()
            except SystemExit as exc:
                result = exc.code
        self.assertEqual(result, code, err.getvalue())
        send.assert_not_called()
        self.private(out.getvalue() + err.getvalue())
        return out.getvalue()

    def test_public_example_retains_all_ties_in_both_languages(self):
        with patch.object(research, "status", wraps=research.status) as verify:
            ko = briefs.explain(EXAMPLE)
            verify.assert_called_once()
        en = briefs.explain(EXAMPLE, "en")
        self.assertIn("128쌍", ko["summary"])
        self.assertIn("29승, 99동점, 0패", ko["summary"])
        self.assertIn("128 pairs", en["summary"])
        self.assertIn("29 wins, 99 ties and 0 losses", en["summary"])
        self.assertIn("다른 환경", ko["caution"])
        self.assertIn("Only the registered contrast", en["caution"])
        self.assertIn("generalize", en["caution"])
        for language, data in (("ko", ko), ("en", en)):
            self.assertEqual((data["language"], data["kind"]), (language, "research"))
            self.assertLessEqual(len(data["text"]), 850)
            for key in ("title", "summary", "caution", "impact", "next_step"):
                self.assertIn(data[key], data["text"])
            self.assertTrue(data["details"])
        self.assertNotRegex(json.dumps(en, ensure_ascii=False), "[가-힣]")

    def test_disagreement_is_visible_without_source_plan_or_pair_information(self):
        record = self.batch(self.plan, "opposed", "41928377")
        record = self.batch(record, "supported", "41928375")
        record = self.batch(record, "tied", "41928376")
        self.write(record)
        result = briefs.bilingual(self.root)
        self.assertEqual(result["ko"], briefs.explain(self.path))
        self.assertIn("8승, 8동점, 8패", result["ko"]["text"])
        self.assertIn("대조 조건 우세 1회, 판단 보류 1회", result["ko"]["text"])
        self.assertIn("8 wins, 8 ties and 8 losses", result["en"]["text"])
        rendered = json.dumps(result, ensure_ascii=False)
        self.private(rendered)
        for batch in record["studies"]:
            self.assertNotIn(batch["observations_id"], rendered)
        self.assertNotIn("41928377", rendered)

    def test_plans_altered_reports_and_unrecognized_names_never_publish(self):
        record = self.batch(self.plan, "evidence", "41928375")
        for key in ("improved", "sign_p", "observations", "metric", "duplicate"):
            altered = deepcopy(record)
            study = altered["studies"][0]
            if key == "metric":
                altered["plan"]["metric"] += "!"
            elif key == "observations":
                study["observations"][0]["candidate"] = "0"
            elif key == "duplicate":
                altered["studies"] *= 2
            else:
                study[key] = 1
            with self.subTest(key=key), self.assertRaises(ValueError) as caught:
                briefs.explain(self.write(altered))
            self.private(str(caught.exception))
        self.write(self.plan)
        self.call("brief", self.path, code=2)
        self.call("share", EXAMPLE, self.path, "--inbox", self.inbox, code=2)
        self.assertFalse(self.inbox.exists())
        self.write(record)
        other = self.root / "notebook.json"
        other.write_bytes(self.path.read_bytes())
        with self.assertRaises(ValueError):
            briefs.explain(other)
        second = self.root / "learning-record.json"
        second.write_bytes(self.path.read_bytes())
        self.assertEqual(briefs.explain(second), briefs.explain(self.path))
        with self.assertRaises(ValueError):
            briefs.explain(self.root)

    def test_cli_brief_markdown_and_local_share_use_only_the_sanitized_digest(self):
        self.write(self.batch(self.plan, "tie", "41928376"))
        rendered = json.loads(self.call("brief", self.path, "--lang", "en", "--format", "json"))
        self.assertIn("0 wins, 8 ties and 0 losses", rendered["summary"])
        self.assertIn("inconclusive", rendered["text"])
        self.assertIn(rendered["caution"], self.call("brief", self.path, "--lang", "en", "--format", "md"))
        self.call("share", self.path, "--lang", "en", "--inbox", self.inbox)
        self.call("share", self.root, "--lang", "en", "--inbox", self.inbox)
        with Inbox(self.inbox) as box:
            (event,) = box.list_events()
            self.assertEqual(event["data"], rendered)
            self.assertEqual(event["type"], "org.nodera.research.brief")
        snapshot = (self.inbox / "index.html").read_text(encoding="utf-8")
        self.private(snapshot)
        self.assertIn("Research record", snapshot)
        self.assertIn(rendered["summary"], snapshot)
        self.assertEqual(event, json.loads(self.call("inbox", "--inbox", self.inbox, "--format", "jsonl")))


if __name__ == "__main__":
    unittest.main()
