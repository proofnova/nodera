"""No live network. Exercise the shared dispatcher, with deterministic clocks and inbound records."""

import json
import os
import re
import tomllib
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import UUID

from nodera import channels, social_channels
from nodera.inbox import envelope

NOW = 1_800_000_000
URL = "https://example.org/brief"
LINE_USER = "U" + "a" * 32
LINE_ACK = {"sentMessages": [{"id": "456"}]}


class SocialChannelTests(unittest.TestCase):
    def setUp(self):
        self.event = envelope({"kind": "frontier", "language": "ko", "text": "실험 결과", "url": URL})
        self.enterContext(patch.dict(os.environ, {"TOKEN": "mock-credential", "ACCOUNT": "412"}, clear=True))
        self.clock = self.enterContext(patch.object(social_channels.time, "time", return_value=NOW))
        self.https = self.enterContext(patch.object(channels.http.client, "HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = MagicMock()
        self.conn.getresponse.return_value.__enter__.return_value = self.response
        self.response.getheader.return_value = None

    def record(self, kind):
        if kind == "line":
            return dict(opt_in=True, id=LINE_USER, channel_id="123", friend=True)
        if kind == "viber":
            return dict(opt_in=True, id="A+BC/D==", subscribed=True)
        request = dict(opt_in=True, requested_event_id=self.event["id"])
        if kind == "whatsapp":
            msg = dict(from_user_id="KR.123ABC", timestamp=str(NOW - 1), id="wamid.request=", type="text")
            return dict(
                request, messaging_product="whatsapp", metadata={"phone_number_id": "412"}, messages=[msg]
            )
        return dict(
            request,
            sender={"id": "312"},
            recipient={"id": "412"},
            timestamp=NOW * 1000 - 1,
            message={"mid": "inbound-id"},
        )

    def target(self, kind, record):
        os.environ["RECORD"] = json.dumps(record)
        target = dict(name="lab", kind=kind, token_env="TOKEN")
        if kind in ("whatsapp", "messenger"):
            return dict(target, account_id_env="ACCOUNT", conversation_env="RECORD", version="v27.0")
        return dict(target, recipient_env="RECORD")

    def post(self, kind, record, answer, status=200):
        target = self.target(kind, record)
        self.assertIsNone(channels.preflight(target, self.event))
        self.response.status = status
        self.response.read.return_value = json.dumps(answer).encode()
        result = channels.send(target, self.event)
        self.assertNotIn("mock-credential", str(result))
        return result["status"]

    def request(self):
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual(method, "POST")
        self.assertNotIn(b"mock-credential", body)
        self.assertNotIn("mock-credential", path)
        return self.https.call_args.args[0], path, json.loads(body), headers

    def denied(self, kind, record):
        target = self.target(kind, record)
        self.assertTrue(channels.preflight(target, self.event))
        self.assertEqual(channels.send(target, self.event)["status"], "failed")
        self.https.assert_not_called()

    def test_toml_examples_cover_exactly_the_supported_social_providers(self):
        path = Path(__file__).resolve().parents[1] / "docs/social-channels.md"
        kinds = []
        for block in re.findall(r"```toml\n(.*?)\n```", path.read_text(encoding="utf-8"), re.DOTALL):
            for target in tomllib.loads(block)["channels"]:
                channels.validate(target)
                kinds.append(target["kind"])
        self.assertCountEqual(kinds, social_channels.FIELDS)
        self.https.assert_not_called()

    def test_consent_is_explicit_and_never_taken_from_duplicate_or_ambiguous_keys(self):
        for kind in social_channels.FIELDS:
            for flag in (False, None, 1, "true"):
                self.denied(kind, dict(self.record(kind), opt_in=flag))
            target = self.target(kind, self.record(kind))
            os.environ["RECORD"] = '{"opt_in":false,' + os.environ["RECORD"][1:]
            self.assertEqual(channels.preflight(target, self.event), "ambiguous_context")
            os.environ["RECORD"] = "{"
            self.assertEqual(channels.send(target, self.event)["status"], "failed")
        self.https.assert_not_called()

    def test_graph_request_scope_and_expiry(self):
        for kind in ("messenger", "whatsapp"):
            self.denied(kind, dict(self.record(kind), requested_event_id="b" * 64))
            for stamp in (NOW - 86400, NOW + 1):
                record = self.record(kind)
                if kind == "whatsapp":
                    record["messages"][0]["timestamp"] = str(stamp)
                else:
                    record["timestamp"] = stamp * 1000
                self.denied(kind, record)
            with patch.dict(os.environ, ACCOUNT="999"):
                self.denied(kind, self.record(kind))

    def test_whatsapp_prefers_bsuid_and_quotes_only_the_original_message_id(self):
        record = self.record("whatsapp")
        record["messages"][0]["from"] = "15550101"
        record["messages"][0]["text"] = {"body": "private request"}
        ack = {
            "messaging_product": "whatsapp",
            "contacts": [{"input": "KR.123ABC", "user_id": "KR.123ABC"}],
            "messages": [{"id": "wamid.ack"}],
        }
        self.assertEqual(self.post("whatsapp", record, ack), "sent")
        host, path, body, headers = self.request()
        self.assertEqual((host, path), ("graph.facebook.com", "/v27.0/412/messages"))
        self.assertEqual(headers["Authorization"], "Bearer mock-credential")
        self.assertEqual(body["recipient"], "KR.123ABC")
        self.assertNotIn("to", body)
        self.assertEqual(body["context"], {"message_id": "wamid.request="})
        self.assertEqual(body["text"], {"preview_url": False, "body": "실험 결과\n" + URL})
        self.assertNotIn("private request", str(body))
        ack["contacts"][0]["user_id"] = "KR.999"
        self.assertEqual(self.post("whatsapp", record, ack), "unknown")

    def test_whatsapp_phone_input_can_differ_from_returned_wa_id(self):
        record = self.record("whatsapp")
        msg = record["messages"][0]
        del msg["from_user_id"]
        msg["from"] = "15550101"
        ack = {
            "messaging_product": "whatsapp",
            "contacts": [{"input": "15550101", "wa_id": "155500101"}],
            "messages": [{"id": "wamid.sent"}],
        }
        self.assertEqual(self.post("whatsapp", record, ack), "sent")
        body = self.request()[2]
        self.assertEqual(body["to"], msg["from"])
        self.assertNotIn("recipient", body)
        ack["contacts"][0]["input"] = "999"
        self.assertEqual(self.post("whatsapp", record, ack), "unknown")

    def test_whatsapp_rejects_statuses_invalid_senders_and_multiple_records(self):
        record = self.record("whatsapp")
        self.denied("whatsapp", dict(record, statuses=[{"status": "read"}]))
        self.denied("whatsapp", dict(record, messages=record["messages"] * 2))
        msg = record["messages"][0]
        for change in (
            {"from_user_id": "invalid", "from": "15550101"},
            {"timestamp": True},
            {"id": "wrong"},
            {"type": "system"},
            {"is_echo": True},
        ):
            self.denied("whatsapp", dict(record, messages=[dict(msg, **change)]))

    def test_messenger_response_requires_psid_and_message_id(self):
        record = self.record("messenger")
        self.denied("messenger", dict(record, message={"mid": "id", "is_echo": True}))
        self.denied("messenger", dict(record, sender={"id": "412"}))
        ack = {"message_id": "sent", "recipient_id": "312"}
        self.assertEqual(self.post("messenger", record, ack), "sent")
        host, path, body, _ = self.request()
        self.assertEqual((host, path), ("graph.facebook.com", "/v27.0/412/messages"))
        self.assertEqual(
            body,
            dict(messaging_type="RESPONSE", recipient={"id": "312"}, message={"text": "실험 결과\n" + URL}),
        )
        self.assertEqual(self.post("messenger", record, dict(ack, recipient_id="400")), "unknown")
        self.assertEqual(self.post("messenger", record, {"error": {"code": 17}}, 400), "retry")

    def test_check_expiry_again_after_connecting_before_any_post(self):
        self.conn.connect.side_effect = lambda: setattr(self.clock, "return_value", NOW + 86400)
        self.assertEqual(self.post("whatsapp", self.record("whatsapp"), {}), "failed")
        self.conn.request.assert_not_called()

    def test_line_retry_keys_are_stable_for_one_channel_target_and_event(self):
        record = self.record("line")
        self.assertEqual(self.post("line", record, LINE_ACK), "sent")
        host, path, body, headers = self.request()
        self.assertEqual((host, path), ("api.line.me", "/v2/bot/message/push"))
        self.assertEqual(body, dict(to=LINE_USER, messages=[{"type": "text", "text": "실험 결과\n" + URL}]))
        key = headers["X-Line-Retry-Key"]
        self.assertEqual(str(UUID(key)), key)
        with patch.dict(os.environ, TOKEN="rotated"):
            self.assertEqual(self.post("line", record, LINE_ACK, 409), "sent")
            self.assertEqual(self.request()[3]["X-Line-Retry-Key"], key)
        self.assertEqual(self.post("line", record, {}, 409), "unknown")
        for item in (dict(record, channel_id="181"), dict(record, id="U" + "b" * 32)):
            self.assertEqual(self.post("line", item, LINE_ACK), "sent")
            self.assertNotEqual(self.request()[3]["X-Line-Retry-Key"], key)
        self.event = envelope(dict(self.event["data"], language="en"))
        self.assertEqual(self.post("line", record, LINE_ACK), "sent")
        self.assertNotEqual(self.request()[3]["X-Line-Retry-Key"], key)

    def test_line_only_pushes_to_friends_recent_direct_senders_or_joined_chats(self):
        record = dict(self.record("line"), friend=False)
        self.denied("line", record)
        self.denied("line", dict(record, last_direct_message_ms=(NOW - 7 * 86400) * 1000))
        self.denied("line", dict(record, last_direct_message_ms=NOW * 1000 + 1))
        self.denied("line", dict(record, friend=True, id="C" + "a" * 32))
        self.denied("line", dict(record, friend=True, id="U123"))
        self.assertEqual(
            self.post("line", dict(record, last_direct_message_ms=NOW * 1000 - 5), LINE_ACK), "sent"
        )
        for prefix in ("C", "R"):
            self.assertEqual(
                self.post("line", dict(record, id=prefix + "a" * 32, member=True), LINE_ACK), "sent"
            )

    def test_viber_requires_subscription_and_exact_numeric_ack(self):
        record = self.record("viber")
        self.denied("viber", dict(record, subscribed=False))
        self.denied("viber", dict(record, subscribed="yes"))
        self.assertEqual(
            self.post("viber", record, {"status": 0, "status_message": "ok", "message_token": 12}), "sent"
        )
        host, path, body, headers = self.request()
        self.assertEqual((host, path), ("chatapi.viber.com", "/pa/send_message"))
        self.assertEqual(headers["X-Viber-Auth-Token"], "mock-credential")
        self.assertNotIn("Authorization", headers)
        self.assertEqual(
            body,
            dict(receiver=record["id"], sender={"name": "NODERA"}, type="text", text="실험 결과\n" + URL),
        )
        for answer, result in (
            ({"status": False, "message_token": 1}, "unknown"),
            ({"status": 0}, "unknown"),
            ({"status": 6}, "failed"),
            ({"status": 12}, "retry"),
            ({"status": 2}, "failed"),
        ):
            self.assertEqual(self.post("viber", record, answer), result)
