"""The boundary between a finished simulation, a readable local copy and a real send."""

import io
import json
import os
import re
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import briefs, channels, messenger, sharing
from nodera.__main__ import main
from nodera.inbox import Inbox, digest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    "frontier/example",
    "frontier/study",
    "commons/example",
    "commons/study",
    "civilization/example",
    "civilization/shift",
    "reference",
    "t18-summary.json",
)
REPORT = ROOT / "reports/frontier/example"
BRIDGE = """
[[channels]]
name = "bridge"
kind = "webhook"
url_env = "TEST_BRIDGE"
"""
SENT = {"status": "sent", "code": "accepted"}


def embedded(page):
    return json.loads(re.search(r'<script id="events" type="application/json">(.*?)</script>', page)[1])


class SharingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.dest = self.tmp / "box"
        self.config = self.tmp / "local.toml"
        self.configure(BRIDGE)
        self.enterContext(
            patch.dict(os.environ, NODERA_SHARE_CONFIG="", TEST_BRIDGE="https://example.invalid/secret-key")
        )
        self.net = self.enterContext(patch("http.client.HTTPSConnection", side_effect=AssertionError))
        self.send = self.enterContext(patch("nodera.channels.send", return_value=SENT))

    def tearDown(self):
        self.net.assert_not_called()

    def configure(self, channels, automatic=True):
        self.config.write_text(
            f'inbox="box"\nautomatic={str(automatic).lower()}\n' + channels, encoding="utf-8"
        )

    def run_cli(self, *args, expected=0):
        output, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["nodera", *map(str, args)]),
            redirect_stdout(output),
            redirect_stderr(err),
        ):
            try:
                rc = main()
            except SystemExit as exc:
                rc = exc.code
        self.assertEqual(rc, expected, err.getvalue())
        self.assertNotIn("secret-key", output.getvalue() + err.getvalue())
        return output.getvalue() + err.getvalue()

    def share(self, *args, expected=0):
        return self.run_cli("share", REPORT, "--config", self.config, *args, expected=expected)

    def dispatch(self, *args, expected=0):
        return self.run_cli("dispatch", "--config", self.config, *args, expected=expected)

    def test_settings_and_public_link_reject_unsafe_values(self):
        template = (ROOT / "examples/channels.toml").read_text()
        self.assertEqual(sharing.settings(ROOT / "examples/channels.toml")["channels"], {})
        self.config.write_text(template.replace("enabled = false", "enabled = true"))
        targets = sharing.settings(self.config)["channels"]
        self.assertEqual({c["kind"] for c in targets.values()}, set(channels._FIELDS))
        self.assertEqual(len(targets), len(channels._FIELDS))
        for text in (
            BRIDGE + BRIDGE,
            'automatic = "true"',
            'access_token = "secret-key"',
            "inbox=42",
            'namespace="../unsafe"',
            'url="https://user:secret-key@example.org"',
            'url="https://example.org/?pass=secret-key"',
            'url="http://example.org/"',
            BRIDGE.replace("TEST_BRIDGE", "https://example.org/secret-key"),
            "channels = 6",
        ):
            self.config.write_text(text)
            with self.assertRaises(ValueError) as info:
                sharing.settings(self.config)
            self.assertNotIn("secret-key", str(info.exception))

    def test_catalog_is_public_schema_and_never_opens_a_database(self):
        listing = json.loads(self.run_cli("channels", "--format", "json"))
        self.assertEqual(set(listing), set(channels._FIELDS))
        self.assertIn("recipient_env", listing["line"]["required"])
        self.assertIn("secret_env", listing["lark"]["optional"])
        self.assertIn("whatsapp", self.run_cli("channels"))
        self.send.assert_not_called()

    def test_check_neither_writes_nor_sends_and_reports_each_local_error(self):
        self.configure(
            'store="postgres"\n'
            + BRIDGE
            + BRIDGE.replace('"bridge"', '"other"').replace("TEST_BRIDGE", "TEST_MISSING")
        )
        with patch.dict(os.environ, TEST_MISSING="", NODERA_DATABASE_URL=""):
            result = self.share("--check", expected=3)
            self.assertIn("bridge  webhook  valid_locally", result)
            self.assertIn("other  webhook  missing_or_invalid_env", result)
            self.assertFalse(self.dest.exists())
            selected = self.share("--check", "--channel", "bridge")
            self.assertNotIn("other", selected)
            self.share("--send", "--check", expected=2)
            self.share("--queue", "--check", expected=2)
        self.send.assert_not_called()

    def test_only_named_destinations_are_selected_and_unknown_names_fail_closed(self):
        self.configure(BRIDGE + BRIDGE.replace('"bridge"', '"other"') + BRIDGE.replace('"bridge"', '"third"'))
        only = ("--channel", "other")
        self.share("--send", *only, "--channel", "missing", expected=2)
        self.send.assert_not_called()
        self.assertIn("preview  other", self.share(*only))
        self.share("--send", *only, *only)
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[0]["name"], "other")
        self.share("--queue", *only, "--channel", "third")
        self.dispatch()
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.send.call_args.args[0]["name"], "third")
        with Inbox(self.dest) as box:
            self.assertEqual({r["channel"] for r in box.receipts()}, {"other", "third"})

    def test_new_kinds_use_the_existing_queue_and_do_not_follow_changed_recipients(self):
        self.configure('[[channels]]\nname="classroom"\nkind="google_chat"\nurl_env="TEST_ROOM"')
        with patch.dict(
            os.environ, TEST_ROOM="https://chat.googleapis.com/v1/spaces/AAA/messages?key=x&token=secret-key"
        ):
            self.assertIn("valid_locally", self.share("--check"))
            self.share("--queue")
            original = os.environ["TEST_ROOM"]
            os.environ["TEST_ROOM"] = original.replace("/AAA/", "/BBB/")
            self.assertIn("destination_changed", self.dispatch(expected=3))
            self.send.assert_not_called()
            os.environ["TEST_ROOM"] = original
            self.dispatch()
            self.send.assert_called_once()
            self.assertNotIn("secret-key", (self.dest / "index.html").read_text())
            self.assertNotIn(
                "secret-key", self.run_cli("inbox", "--config", self.config, "--format", "receipts")
            )

    def test_direct_share_is_a_preview_even_for_automatic_configs(self):
        self.assertIn("preview  bridge", self.share("--lang", "en", "--url", "https://example.org/report"))
        self.send.assert_not_called()
        page = (self.dest / "index.html").read_text()
        self.assertNotIn("secret-key", page)
        (event,) = embedded(page)
        self.assertEqual(event["data"]["language"], "en")
        self.assertEqual(event["data"]["url"], "https://example.org/report")
        self.assertEqual(
            json.loads(self.run_cli("inbox", "--config", self.config, "--format", "jsonl")), event
        )
        self.assertEqual(self.run_cli("inbox", "--config", self.config, "--format", "receipts"), "")

    def test_malformed_batch_and_bad_flags_do_not_send(self):
        self.run_cli("share", REPORT, self.tmp, "--config", self.config, "--send", expected=2)
        self.share("--queue", "--send", expected=2)
        self.dispatch("--allow-duplicate", expected=2)
        self.send.assert_not_called()

    def test_brief_formats_and_bilingual_auto_delivery_after_completion(self):
        self.assertIn("근거", self.run_cli("brief", REPORT, "--format", "md"))
        self.assertEqual(
            json.loads(self.run_cli("brief", REPORT, "--lang", "en", "--format", "json")),
            briefs.explain(REPORT, "en"),
        )
        output = self.tmp / "experiment"
        self.run_cli(
            "frontier",
            "--store",
            "sqlite",
            "--generations",
            2,
            "--out",
            output,
            "--share-config",
            self.config,
        )
        self.send.assert_called_once()
        for lang in ("en", "ko"):
            self.assertEqual(
                (output / f"brief.{lang}.md").read_text(),
                self.run_cli("brief", output, "--format", "md", "--lang", lang),
            )
        self.assertEqual(self.send.call_args.args[1]["data"], briefs.explain(output))
        self.share()
        self.send.assert_called_once()

    def test_env_opt_in_local_only_and_failed_delivery_preserve_results(self):
        self.configure(BRIDGE, automatic=False)
        out = self.tmp / "experiment"
        with patch.dict(os.environ, NODERA_SHARE_CONFIG=str(self.config)):
            self.run_cli("frontier", "--store", "sqlite", "--generations", 1, "--out", out)
        self.send.assert_not_called()
        self.assertTrue((self.dest / "index.html").is_file())
        self.configure(BRIDGE)
        self.send.side_effect = OSError("secret-key")
        self.run_cli("resume-frontier", out, "--extend", 1, "--share-config", self.config, expected=3)
        self.assertTrue((out / "frontier.json").is_file())
        self.run_cli("verify-frontier", out)
        self.dispatch()
        self.send.assert_called_once()

    def test_each_destination_retries_independently_with_explicit_consent(self):
        self.configure(BRIDGE + BRIDGE.replace('"bridge"', '"second"'))

        def mixed(channel, event):
            return SENT if channel["name"] == "bridge" else {"status": "unknown", "code": "unconfirmed"}

        self.send.side_effect = mixed
        self.assertIn("queued", self.share("--queue"))
        self.send.assert_not_called()
        self.dispatch(expected=3)
        self.dispatch()
        self.assertIn("unknown", self.share("--queue", expected=3))
        self.share("--send", expected=3)
        self.assertEqual(self.send.call_count, 2)
        self.send.side_effect = None
        args = ["--event", digest(briefs.explain(REPORT)), "--channel", "second"]
        self.dispatch(*args, expected=3)
        self.dispatch(*args, "--allow-duplicate")
        self.assertEqual(self.send.call_count, 3)
        self.assertIn("sent", self.share("--queue"))
        self.dispatch(*args, "--allow-duplicate")
        self.assertEqual(self.send.call_count, 3)

    def test_invalid_env_never_pins_an_unusable_destination(self):
        with patch.dict(os.environ, TEST_BRIDGE=""):
            self.assertIn("missing_or_invalid_env", self.share("--queue", expected=3))
        self.assertIn("queued", self.share("--queue"))
        self.dispatch()
        self.send.assert_called_once()

    def test_changed_memo_account_cannot_receive_previous_messages(self):
        self.configure(
            '[[channels]]\nname="me"\nkind="kakao_memo"\ntoken_env="TEST_ME"\nlink_env="TEST_LINK"'
        )
        with patch.dict(os.environ, TEST_ME="secret-key", TEST_LINK="https://example.org"):
            self.share("--queue")
            os.environ["TEST_ME"] = "second-account"
            self.assertIn("destination_changed", self.dispatch(expected=3))
            self.send.assert_not_called()
            os.environ["TEST_ME"] = "secret-key"
            self.dispatch()
            self.send.assert_called_once()
        self.assertNotIn(b"secret-key", (self.dest / "inbox.sqlite").read_bytes())

    def test_manual_kakao_choice_is_never_queued_or_automatic(self):
        self.configure(
            '[[channels]]\nname="friend"\nkind="kakao_friend"\ntoken_env="TEST_ME"\nlink_env="TEST_LINK"\nselection_env="TEST_PICK"'
        )
        choice = json.dumps({"uuid": "selected", "event_id": digest(briefs.explain(REPORT))})
        with patch.dict(os.environ, TEST_ME="secret-key", TEST_LINK="https://example.org", TEST_PICK=choice):
            self.assertIn("requires_manual_recipient", self.share("--queue", expected=3))
            with Inbox(self.dest) as box, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(
                    sharing.publish(
                        box,
                        briefs.explain(REPORT),
                        sharing.settings(self.config),
                        mode="send",
                        automatic=True,
                    ),
                    3,
                )
                self.assertFalse(box.receipts())
            self.send.assert_not_called()
            self.share("--send")
            self.send.assert_called_once()

    def test_dispatch_advances_past_a_full_page_of_changed_targets(self):
        binding = sharing._binding(sharing.settings(self.config)["channels"]["bridge"])
        entries = sorted((digest({"kind": "world", "n": i}), i) for i in range(105))
        with Inbox(self.dest) as box:
            for index, (_, i) in enumerate(entries):
                box.publish({"kind": "world", "n": i}, [("bridge", binding if index >= 100 else "0" * 64)])
        self.dispatch(expected=3)
        self.assertEqual(self.send.call_count, 5)

    def test_snapshot_writer_concurrency_and_escaping(self):
        with Inbox(self.dest) as box:

            def publish(i):
                box.publish({"kind": "world", "n": i, "title": "</script><script>fake()</script>\u2028"})
                messenger.snapshot(box)

            with ThreadPoolExecutor(4) as pool:
                list(pool.map(publish, range(55)))
            page = (self.dest / "index.html").read_text()
            self.assertNotIn("<script>fake()", page)
            self.assertEqual(embedded(page), box.list_events(limit=50))
            self.assertNotIn("__SCRIPT_HASH__", page)

    def test_downloadable_demo_matches_all_public_sources_in_both_languages(self):
        folder = ROOT / "reports/human"
        page = (folder / "index.html").read_text(encoding="utf-8")
        events = embedded(page)
        self.assertEqual(messenger.render(events), page)
        self.assertEqual(events[0], json.loads((folder / "example.json").read_text()))
        self.assertEqual(len(events), len(SOURCES) * 2)
        expected = [briefs.explain(ROOT / "reports" / s, lang) for lang in ("ko", "en") for s in SOURCES]
        for event, data in zip(events, expected, strict=True):
            self.assertEqual(event["data"], data)
            self.assertEqual(event["id"], digest(data))
