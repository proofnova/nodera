"""Adapter contract tests. Even a regression in request construction cannot open a socket."""

import io
import json
import os
import re
import ssl
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from email.utils import formatdate
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs

from nodera import channels
from nodera.inbox import envelope

REPORT = "https://example.org/report"
SLACK = "https://hooks.slack.com/services/team/channel/fake-secret"
TEAMS = (
    "https://mock.environment.api.powerplatform.com/powerautomate/automations/direct/"
    "cu/20/workflows/workflow/triggers/manual/paths/invoke?api-version=1&sig=fake-secret"
)
DISCORD = "https://discord.com/api/webhooks/12345/fake-secret"
NOW = 1_800_000_000
INBOUND = {
    "sender": {"id": "113"},
    "recipient": {"id": "200"},
    "timestamp": NOW * 1000 - 1000,
    "message": {"mid": "example-message"},
}


def channel(kind, **fields):
    return dict(name="test", kind=kind, **fields)


class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.event = envelope(dict(text="연구 요약", url=REPORT, kind="frontier", language="ko"))
        self.enterContext(patch.dict(os.environ, {"TOKEN": "fake-secret"}, clear=True))
        self.enterContext(patch.object(channels.time, "time", return_value=NOW))
        self.https = self.enterContext(patch.object(channels.http.client, "HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = MagicMock()
        self.conn.getresponse.return_value.__enter__.return_value = self.response

    def post(self, destination, status=200, raw=b"", retry_after=None):
        self.response.status = status
        self.response.getheader.return_value = retry_after
        self.response.read.return_value = raw if isinstance(raw, bytes) else json.dumps(raw).encode()
        result = channels.send(destination, self.event)
        self.assertEqual(set(result), {"status", "code", "retry_after"})
        self.assertRegex(result["code"], r"^[A-Za-z0-9_.-]{1,64}$")
        self.assertIs(type(result["retry_after"]), int)
        self.assertNotIn("fake-secret", str(result))
        return result

    def request(self):
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual(method, "POST")
        self.assertGreater(self.https.call_args.kwargs["timeout"], 0)
        self.assertLessEqual(self.https.call_args.kwargs["timeout"], 15)
        self.response.read.assert_called_with(65537)
        return path, body, headers

    def test_config_is_structural_and_examples_validate_without_secrets(self):
        folder = Path(__file__).resolve().parents[1] / "docs"
        document = "\n".join(path.read_text(encoding="utf-8") for path in sorted(folder.glob("*channels.md")))
        kinds = set()
        with patch.dict(os.environ, {}, clear=True):
            for block in re.findall(r"```toml\n(.*?)\n```", document, flags=re.DOTALL):
                for item in tomllib.loads(block).get("channels", []):
                    channels.validate(item)
                    kinds.add(item["kind"])
        self.assertEqual(kinds, set(channels._FIELDS))
        for entry in (
            None,
            {},
            channel("slack", url_env=SLACK),
            channel("unknown"),
            channel("teams", url_env="URL", token="fake-secret"),
            channel("telegram", token_env="TOKEN"),
            channel("webhook", url_env=["URL"]),
            channel("slack", url_env="A-B"),
            {"name": "a/b", "kind": "slack", "url_env": "URL"},
            channel(
                "instagram",
                version="../fake-secret",
                token_env="TOKEN",
                account_id_env="ID",
                conversation_env="INBOUND",
            ),
        ):
            with self.assertRaisesRegex(ValueError, "^invalid_settings$"):
                channels.validate(entry)
        self.https.assert_not_called()

    def test_structured_cloudevent_preserves_large_details_and_id(self):
        os.environ["URL"] = "https://receiver.example:8443/brief?mode=test"
        dest = channel("webhook", url_env="URL", token_env="TOKEN")
        self.event = envelope(dict(self.event["data"], details=[dict(text="a" * 100000)]))
        self.assertEqual(self.post(dest, 202)["status"], "sent")
        path, body, headers = self.request()
        self.assertEqual(self.https.call_args.args, ("receiver.example", 8443))
        self.assertEqual(path, "/brief?mode=test")
        self.assertEqual(json.loads(body), self.event)
        self.assertEqual(headers["Idempotency-Key"], self.event["id"])
        self.assertEqual(headers["Authorization"], "Bearer fake-secret")
        self.assertTrue(headers["Content-Type"].startswith("application/cloudevents+json"))
        self.assertNotIn(b"fake-secret", body)
        del dest["token_env"]
        self.assertEqual(self.post(dest, 204)["status"], "sent")
        self.assertNotIn("Authorization", self.request()[2])
        self.event["data"]["details"] = ["x" * (1 << 20)]
        self.assertEqual(self.post(dest)["code"], "payload_too_large")
        self.assertEqual(self.conn.request.call_count, 2)

    def test_slack_escape_and_acknowledgement(self):
        os.environ["URL"] = SLACK
        dest = channel("slack", url_env="URL")
        self.event["data"]["text"] = "<!channel> & test"
        self.assertEqual(self.post(dest, raw=b"ok\n")["status"], "sent")
        path, body, headers = self.request()
        self.assertEqual(path, "/services/team/channel/fake-secret")
        self.assertEqual(json.loads(body)["text"], "&lt;!channel&gt; &amp; test\n" + REPORT)
        self.assertNotIn("Authorization", headers)
        self.assertEqual(self.post(dest, raw=b"not-ok")["status"], "unknown")

    def test_teams_workflow_card_and_tenant_auth(self):
        os.environ["URL"] = TEAMS
        dest = channel("teams", url_env="URL")
        self.assertEqual(self.post(dest, 202)["status"], "sent")
        path, body, headers = self.request()
        self.assertTrue(path.endswith("?api-version=1&sig=fake-secret"))
        self.assertNotIn("Authorization", headers)
        (attachment,) = json.loads(body)["attachments"]
        self.assertEqual(attachment["contentType"], "application/vnd.microsoft.card.adaptive")
        self.assertIsNone(attachment["contentUrl"])
        self.assertEqual(attachment["content"]["type"], "AdaptiveCard")
        (block,) = attachment["content"]["body"]
        self.assertTrue(block["text"].endswith(REPORT))
        self.assertEqual(self.post(dict(dest, token_env="TOKEN"), 200)["status"], "sent")
        self.assertEqual(self.request()[2]["Authorization"], "Bearer fake-secret")
        self.assertEqual(self.post(dest, raw={"error": "fake-secret"})["status"], "unknown")

    def test_kakao_self_form_limit_and_public_link(self):
        dest = channel("kakao_memo", token_env="TOKEN")
        self.event["data"]["text"] = "한" * 210
        self.assertEqual(self.post(dest, raw={"result_code": 0})["status"], "sent")
        self.assertEqual(self.https.call_args.args[0], "kapi.kakao.com")
        path, body, headers = self.request()
        self.assertEqual(path, "/v2/api/talk/memo/default/send")
        self.assertIn("application/x-www-form-urlencoded", headers["Content-Type"])
        form = parse_qs(body.decode())
        self.assertEqual(set(form), {"template_object"})
        template = json.loads(form["template_object"][0])
        self.assertEqual(template["text"], "한" * 199 + "…")
        self.assertEqual(template["link"], {"web_url": REPORT, "mobile_web_url": REPORT})
        self.assertEqual(self.post(dest, raw={"result_code": False})["status"], "unknown")
        del self.event["data"]["url"]
        self.assertEqual(self.post(dest)["status"], "failed")
        os.environ["LINK"] = REPORT
        self.assertEqual(self.post(dict(dest, link_env="LINK"), raw={"result_code": 0})["status"], "sent")

    def test_kakao_friend_requires_one_event_bound_selection_and_exact_ack(self):
        dest = channel("kakao_friend", token_env="TOKEN", selection_env="CHOICE")
        self.assertEqual(self.post(dest)["status"], "failed")
        for value in (
            ["one", "two"],
            {"uuid": "selected", "event_id": "wrong"},
            {"uuid": "one,two", "event_id": self.event["id"]},
        ):
            os.environ["CHOICE"] = json.dumps(value)
            self.assertEqual(self.post(dest)["status"], "failed")
        self.https.assert_not_called()
        os.environ["CHOICE"] = json.dumps({"uuid": "selected", "event_id": self.event["id"]})
        self.assertEqual(self.post(dest, raw={"successful_receiver_uuids": ["selected"]})["status"], "sent")
        path, body, _ = self.request()
        self.assertEqual(path, "/v1/api/talk/friends/message/default/send")
        self.assertEqual(json.loads(parse_qs(body.decode())["receiver_uuids"][0]), ["selected"])
        self.assertEqual(self.post(dest, raw={"successful_receiver_uuids": ["other"]})["status"], "unknown")
        self.assertEqual(self.post(dest, 400, {"code": -532})["code"], "daily_quota")

    def instagram(self):
        os.environ.update(ID="200", INBOUND=json.dumps(INBOUND))
        return channel(
            "instagram", version="v25.0", account_id_env="ID", token_env="TOKEN", conversation_env="INBOUND"
        )

    def test_ambiguous_recipient_fields_fail_before_connecting(self):
        friend = channel("kakao_friend", token_env="TOKEN", selection_env="CHOICE")
        instagram = self.instagram()
        for raw in ('"uuid":"first","uuid":"selected"', '"uuid":"selected","uuid":"selected"'):
            os.environ["CHOICE"] = "{" + raw + ',"event_id":"' + self.event["id"] + '"}'
            self.assertEqual(channels.preflight(friend, self.event), "ambiguous_context")
            self.assertEqual(self.post(friend)["status"], "failed")
        os.environ["INBOUND"] = json.dumps(INBOUND).replace('"113"', '"112","id":"113"')
        self.assertEqual(channels.preflight(instagram, self.event), "ambiguous_context")
        self.assertEqual(self.post(instagram)["status"], "failed")
        self.https.assert_not_called()

    def test_ambiguous_provider_ack_is_never_treated_as_acceptance_or_a_retry(self):
        raw = b'{"recipient_id":"114","recipient_id":"113","message_id":"accepted"}'
        answer = self.post(self.instagram(), raw=raw)
        self.assertEqual(answer, {"status": "unknown", "code": "ambiguous_response", "retry_after": 0})
        self.conn.request.assert_called_once()

    def test_instagram_reply_only_in_matching_active_inbound_conversation(self):
        dest = self.instagram()
        for changes in (
            {"sender": {"id": "200"}},
            {"recipient": {"id": "333"}},
            {"sender": {"id": "../../"}},
            {"timestamp": (NOW - 86400) * 1000},
            {"timestamp": NOW * 1000 + 1},
            {"timestamp": True},
            {"message": {"mid": "id", "is_echo": True}},
            {"message": {"mid": "id", "is_deleted": True}},
            {"message": {}},
            {"is_self": True},
        ):
            os.environ["INBOUND"] = json.dumps(dict(INBOUND, **changes))
            self.assertEqual(self.post(dest)["status"], "failed")
        self.https.assert_not_called()
        os.environ["INBOUND"] = json.dumps(dict(INBOUND, timestamp=(NOW - 86400) * 1000 + 1))
        self.conn.connect.side_effect = lambda: setattr(channels.time.time, "return_value", NOW + 1)
        self.assertEqual(self.post(dest)["code"], "outside_reply_window")
        self.conn.request.assert_not_called()

    def test_instagram_text_limit_and_recipient_ack(self):
        dest = self.instagram()
        self.event["data"]["text"] = "🙂" * 850
        ack = {"recipient_id": "113", "message_id": "accepted"}
        self.assertEqual(self.post(dest, raw=ack)["status"], "sent")
        path, body, headers = self.request()
        self.assertEqual(self.https.call_args.args[0], "graph.instagram.com")
        self.assertEqual(path, "/v25.0/200/messages")
        self.assertEqual(headers["Authorization"], "Bearer fake-secret")
        data = json.loads(body)
        self.assertEqual(data["recipient"], {"id": "113"})
        message = data["message"]["text"]
        self.assertTrue(message.endswith("…\n" + REPORT))
        self.assertLessEqual(len(message.encode()), 1000)
        self.assertEqual(self.post(dest, raw=dict(ack, recipient_id="300"))["status"], "unknown")
        self.assertEqual(self.post(dest, 400, {"error": {"code": 17}})["status"], "retry")

    def test_discord_waits_for_id_disables_mentions_and_rounds_up(self):
        os.environ["URL"] = DISCORD
        dest = channel("discord", url_env="URL")
        self.assertEqual(self.post(dest, raw={"id": "88"})["status"], "sent")
        path, body, _ = self.request()
        self.assertTrue(path.endswith("?wait=true"))
        self.assertEqual(json.loads(body)["allowed_mentions"], {"parse": []})
        self.assertEqual(self.post(dest, 204)["status"], "unknown")
        self.assertEqual(self.post(dest, 429, {"retry_after": 2.01}, "1")["retry_after"], 3)

    def test_telegram_bot_api_ack_and_flood_control(self):
        os.environ.update(BOT="12345:fake-secret", CHAT="-123456")
        dest = channel("telegram", token_env="BOT", chat_id_env="CHAT")
        ack = {"ok": True, "result": {"message_id": 45}}
        self.assertEqual(self.post(dest, raw=ack)["status"], "sent")
        path, body, headers = self.request()
        self.assertEqual(self.https.call_args.args[0], "api.telegram.org")
        self.assertEqual(path, "/bot12345:fake-secret/sendMessage")
        self.assertEqual(json.loads(body)["chat_id"], "-123456")
        self.assertNotIn("Authorization", headers)
        self.assertEqual(self.post(dest, raw={"ok": False})["status"], "failed")
        self.assertEqual(self.post(dest, raw={"ok": True})["status"], "unknown")
        flood = {"ok": False, "error_code": 429, "parameters": {"retry_after": 95}}
        self.assertEqual(self.post(dest, 429, flood)["retry_after"], 95)

    def test_bad_secrets_endpoints_and_protocols_never_connect(self):
        for kind, url in (
            ("webhook", "http://receiver.example"),
            ("webhook", "https://me:pass@receiver.example"),
            ("webhook", "https://receiver.example/#secret"),
            ("webhook", "https://receiver.example/\nHeader:test"),
            ("slack", SLACK.replace(".com/", ".com.bad.example/")),
            ("teams", TEAMS.replace(".com/", ".com.bad.example/")),
            ("discord", DISCORD + "?wait=false"),
        ):
            os.environ["URL"] = url
            self.assertEqual(self.post(channel(kind, url_env="URL"))["status"], "failed")
        os.environ.update(URL=REPORT, TOKEN="fake-secret\r\nHeader:test")
        self.assertEqual(self.post(channel("webhook", url_env="URL", token_env="TOKEN"))["status"], "failed")
        self.event["data"]["url"] = "http://bad.example"
        self.assertEqual(self.post(channel("webhook", url_env="URL"))["status"], "failed")
        self.https.assert_not_called()

    def test_retry_after_date_redirect_and_uncertain_server_outcomes(self):
        os.environ["URL"] = SLACK
        dest = channel("slack", url_env="URL")
        for hint, delay in (("19", 19), (formatdate(NOW + 42, usegmt=True), 42), ("invalid", 60)):
            result = self.post(dest, 429, b"fake-secret", hint)
            self.assertEqual((result["status"], result["retry_after"]), ("retry", delay))
        for status, expected in ((307, "failed"), (401, "failed"), (408, "unknown"), (503, "unknown")):
            self.conn.request.reset_mock()
            self.assertEqual(self.post(dest, status, b"fake-secret")["status"], expected)
            self.conn.request.assert_called_once()
        self.assertEqual(self.post(dest, raw=b"x" * 65537)["status"], "unknown")

    def test_timeout_is_retryable_only_before_request_and_never_leaks(self):
        os.environ["URL"] = SLACK
        dest = channel("slack", url_env="URL")
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            self.conn.close.side_effect = RuntimeError("fake-secret")
            self.conn.connect.side_effect = ssl.SSLCertVerificationError("fake-secret")
            self.assertEqual(self.post(dest)["status"], "failed")
            self.conn.connect.side_effect = TimeoutError("fake-secret")
            self.assertEqual(self.post(dest)["status"], "retry")
            self.conn.request.assert_not_called()
            self.conn.connect.side_effect = None
            self.conn.request.side_effect = TimeoutError("fake-secret")
            self.assertEqual(self.post(dest)["status"], "unknown")
            self.conn.request.assert_called_once()
            self.conn.request.side_effect = None
            self.response.read.side_effect = TimeoutError("fake-secret")
            self.assertEqual(self.post(dest)["status"], "unknown")
            self.assertEqual(self.conn.request.call_count, 2)
        self.assertEqual(output.getvalue(), "")
