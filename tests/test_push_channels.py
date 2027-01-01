"""Check the device notification API contracts without real accounts or DNS."""

import base64
import json
import os
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs

from nodera import channels
from nodera.inbox import envelope
from nodera.push_channels import FIELDS
from nodera.sharing import _binding


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(
            TOKEN="T" * 30,
            DEVICE="device7",
            USER_KEY="K" * 30,
            SERVER="https://chat.example.org/apps/",
            USER="bot",
            ROOM_ID="abc123",
            TOPIC="science",
        )
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.connection = self.enterContext(patch("http.client.HTTPSConnection"))
        self.conn = self.connection.return_value
        self.response = MagicMock()
        self.conn.getresponse.return_value.__enter__.return_value = self.response
        self.response.getheader.return_value = None
        self.event = envelope({"kind": "world", "text": "한글 결과", "url": "https://example.org/paper"})

    @staticmethod
    def channel(kind):
        required, optional = FIELDS[kind]
        return dict(
            name="unit", kind=kind, **{k: k.removesuffix("_env").upper() for k in required | optional}
        )

    def post(self, kind, body, status=200, expected="sent"):
        self.response.status = status
        self.response.read.return_value = json.dumps(body).encode()
        channel = self.channel(kind)
        self.assertIsNone(channels.preflight(channel, self.event))
        result = channels.send(channel, self.event)
        self.assertEqual(result["status"], expected, kind)
        self.assertNotIn(self.env["TOKEN"], str(result))
        method, target, payload, headers = self.conn.request.call_args.args
        self.assertEqual(method, "POST")
        self.assertNotIn(self.env["TOKEN"], target)
        return target, payload, headers

    def test_nextcloud_requires_creation_and_response_for_same_conversation(self):
        answer = {"ocs": {"meta": {"status": "ok"}, "data": {"id": 81, "token": "abc123"}}}
        target, body, headers = self.post("nextcloud_talk", answer, 201)
        self.assertEqual(target, "/apps/ocs/v2.php/apps/spreed/api/v1/chat/abc123")
        self.assertEqual(headers["OCS-APIRequest"], "true")
        self.assertEqual(
            base64.b64decode(headers["Authorization"].split()[1]).decode(), "bot:" + self.env["TOKEN"]
        )
        self.assertEqual(json.loads(body), {"message": "한글 결과\nhttps://example.org/paper"})
        answer["ocs"]["data"]["token"] = "wrong"
        self.post("nextcloud_talk", answer, 201, "unknown")

    def test_pushover_form_and_ack(self):
        target, body, headers = self.post("pushover", {"status": 1, "request": "ack"})
        self.assertEqual(self.connection.call_args.args[0], "api.pushover.net")
        self.assertEqual(target, "/1/messages.json")
        form = parse_qs(body.decode())
        self.assertEqual(form["device"], ["device7"])
        self.assertEqual(form["user"], ["K" * 30])
        self.assertEqual(form["url"], ["https://example.org/paper"])
        self.assertEqual(form["message"], ["한글 결과"])
        self.assertNotIn("Authorization", headers)
        self.post("pushover", {"status": True, "request": "ack"}, expected="unknown")

    def test_pushbullet_never_broadcasts_to_every_device(self):
        ack = {"type": "note", "target_device_iden": "device7", "iden": "note7"}
        target, body, headers = self.post("pushbullet", ack)
        self.assertEqual(target, "/v2/pushes")
        self.assertEqual(headers["Access-Token"], self.env["TOKEN"])
        self.assertEqual(json.loads(body)["device_iden"], "device7")
        self.post("pushbullet", dict(ack, target_device_iden="device8"), expected="unknown")
        with patch.dict(os.environ, DEVICE=""):
            self.assertEqual(
                channels.preflight(self.channel("pushbullet"), self.event), "missing_or_invalid_env"
            )

    def test_ntfy_uses_root_json_and_checks_topic(self):
        ack = {"id": "id1", "event": "message", "topic": "science"}
        target, body, headers = self.post("ntfy", ack)
        self.assertEqual(target, "/apps/")
        self.assertEqual(json.loads(body)["topic"], "science")
        self.assertEqual(headers["Authorization"], "Bearer " + self.env["TOKEN"])
        self.post("ntfy", dict(ack, topic="public"), expected="unknown")

    def test_gotify_accepts_application_message_only(self):
        target, body, headers = self.post("gotify", {"id": 7, "appid": 2})
        self.assertEqual(target, "/apps/message")
        self.assertEqual(headers["X-Gotify-Key"], self.env["TOKEN"])
        self.assertIn("한글", json.loads(body)["message"])
        self.post("gotify", {"id": 7}, expected="unknown")
        self.post("gotify", {"error": "bad input"}, expected="failed")

    def test_fixed_errors_no_redirects_or_blind_success(self):
        for kind in FIELDS:
            for status, expected in [(204, "unknown"), (302, "failed"), (429, "retry"), (503, "unknown")]:
                with self.subTest(kind=kind, status=status):
                    self.post(kind, {}, status, expected)

    def test_invalid_hosts_paths_and_header_values_do_not_open_a_connection(self):
        for kind in FIELDS:
            with self.subTest(kind=kind):
                channel = self.channel(kind)
                for key, value in (
                    ("TOKEN", "bad\r\nKey: injected"),
                    ("SERVER", "http://example.org"),
                    ("SERVER", "https://u:p@example.org"),
                    ("SERVER", "https://example.org/?x=1"),
                    ("SERVER", "https://example.org/a/../b"),
                    ("ROOM_ID", "../bad"),
                    ("TOPIC", "a,b"),
                ):
                    if value and key in channel.values():
                        with patch.dict(os.environ, {key: value}):
                            self.assertEqual(channels.send(channel, self.event)["status"], "failed")
        self.connection.assert_not_called()

    def test_new_recipient_fields_pin_the_queue_to_its_original_destination(self):
        for kind, definition in channels.catalog().items():
            channel = {"name": "test", "kind": kind}
            for field in definition["required"] + definition["optional"]:
                if field == "version":
                    channel[field] = "v25.0"
                else:
                    channel[field] = "TEST_" + field.upper()
            for field, key in channel.items():
                if (
                    not field.endswith("_env")
                    or field == "secret_env"
                    or (field == "token_env" and kind not in {"gotify", "pushbullet", "kakao_memo", "zoom"})
                ):
                    continue
                with self.subTest(kind=kind, field=field):
                    with patch.dict(os.environ, {key: "before"}):
                        original = _binding(channel)
                    with patch.dict(os.environ, {key: "after"}):
                        self.assertNotEqual(_binding(channel), original)
