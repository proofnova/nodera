"""Verify outbound contracts and failure handling with HTTPS disabled."""

import base64
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from nodera import channels
from nodera.inbox import envelope

GOOGLE = "https://chat.googleapis.com/v1/spaces/Ab_-1/messages"
ROOM = "!r-1:example.org"
LINK = "https://example.org/reports"
TEXT = "세대별 실험 결과"
MESSAGE = TEXT + "\n" + LINK


def channel(kind, *keys):
    return {"kind": kind, "name": "test", **{key + "_env": key.upper() for key in keys}}


MATRIX = channel("matrix", "server", "room_id", "token", "plain_room")
ZULIP = channel("zulip", "server", "token", "email", "channel_id", "topic")
WEBEX = channel("webex", "room_id", "token")
ZOOM = channel("zoom", "channel_id", "token")


class WorkplaceTests(unittest.TestCase):
    def setUp(self):
        self.event = envelope(dict(text=TEXT, url=LINK, kind="frontier", details=["not sent"]))
        self.enterContext(
            patch.dict(
                os.environ,
                dict(
                    TOKEN="fake-secret",
                    SERVER="https://chat.example.org:8443/",
                    CHANNEL_ID="123",
                    EMAIL="news-bot@example.org",
                    TOPIC="새 소식 & 분석",
                    ROOM_ID=ROOM,
                    PLAIN_ROOM=ROOM,
                ),
                clear=True,
            )
        )
        self.https = self.enterContext(patch.object(channels.http.client, "HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value.__enter__.return_value
        self.response.getheader.return_value = None

    def deliver(self, dest, answer, status=200, expected="sent"):
        self.assertIsNone(channels.preflight(dest, self.event))
        self.response.status = status
        self.response.read.return_value = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
        before = self.conn.request.call_count
        receipt = channels.send(dest, self.event)
        self.assertEqual(receipt["status"], expected, receipt)
        self.assertNotIn("fake-secret", str(receipt))
        self.assertEqual(self.conn.request.call_count, before + 1)
        if expected == "sent":
            self.assertEqual(receipt["code"], "accepted")
        return self.conn.request.call_args.args

    def reject(self, dest):
        self.https.reset_mock()
        code = channels.preflight(dest, self.event)
        self.assertTrue(code)
        result = channels.send(dest, self.event)
        self.assertEqual(result, dict(code=code, status="failed", retry_after=0))
        self.assertNotIn("fake-secret", code)
        self.https.assert_not_called()

    def test_google_preserves_webhook_and_requires_the_right_space(self):
        dest = channel("google_chat", "url")
        ack = {"name": "spaces/Ab_-1/messages/abc-D.E1", "thread": {"name": "spaces/Ab_-1/threads/x"}}
        for params in (
            "key=K&token=fake-secret",
            "token=fake-secret%3D&key=K&messageReplyOption=REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD",
            "threadKey=%ED%8C%80%20A&key=K&token=abc%2Bdef%2F%3D&messageReplyOption=REPLY_MESSAGE_OR_FAIL",
        ):
            os.environ["URL"] = GOOGLE + "?" + params
            method, path, body, headers = self.deliver(dest, ack)
            self.assertEqual(self.https.call_args.args, ("chat.googleapis.com", None))
            self.assertEqual((method, path), ("POST", "/v1/spaces/Ab_-1/messages?" + params))
            self.assertEqual(json.loads(body), {"text": MESSAGE})
            self.assertNotIn("Authorization", headers)
        for answer in (
            {"name": "spaces/elsewhere/messages/123"},
            {"name": 18},
            {"name": "spaces/Ab_-1/messages/"},
        ):
            self.deliver(dest, answer, expected="unknown")

    def test_google_rejects_substitution_and_ambiguous_query(self):
        for url in (
            GOOGLE.replace(".com", ".com.example.org") + "?key=test&token=abc",
            GOOGLE.replace(".com", ".com:8443") + "?key=test&token=abc",
            GOOGLE.replace("/messages", "/members") + "?key=test&token=abc",
            GOOGLE + "?key=test",
            GOOGLE + "?token=abc&key=",
            GOOGLE + "?key=A&key=B&token=abc",
            GOOGLE + "?key=A&token=B&%74oken=C",
            GOOGLE + "?key=A&token=B&unknown=1",
            GOOGLE + "?key=A&token=B&messageReplyOption=unknown",
            GOOGLE + "?key=A&token=B&threadKey=%0a",
            GOOGLE + "?key=A&token=B&threadKey=%zz",
        ):
            with self.subTest(url=url):
                os.environ["URL"] = url
                self.reject(channel("google_chat", "url"))

    def test_locked_incoming_hooks_only_send_text(self):
        for kind, path, ack in (
            ("mattermost", "/hooks/fake-secret", b"ok\n"),
            ("rocket_chat", "/hooks/abc_42/fake-secret", {"success": True}),
        ):
            dest = channel(kind, "url")
            os.environ["URL"] = "https://chat.example.org:8443" + path
            method, target, body, headers = self.deliver(dest, ack)
            self.assertEqual(self.https.call_args.args, ("chat.example.org", 8443))
            self.assertEqual((method, target), ("POST", path))
            self.assertEqual(json.loads(body), {"text": MESSAGE})
            self.assertNotIn("Authorization", headers)
            self.deliver(dest, b"ok!" if kind == "mattermost" else {"success": 1}, expected="unknown")
            self.deliver(dest, {"success": True, "responses": [{"error": "fake-secret"}]}, expected="unknown")
            self.deliver(dest, {"success": True, "error": "fake-secret"}, expected="unknown")
            self.deliver(dest, ack, 202, "unknown")
            for bad in (
                path + "?room=elsewhere",
                "/hooks/%2e%2e",
                path + "/extra",
                "/api/v1/chat.postMessage",
            ):
                os.environ["URL"] = "https://chat.example.org" + bad
                self.reject(dest)

    def test_webex_checks_returned_room_and_id(self):
        room_id = os.environ["ROOM_ID"] = "Y2lzY29zcGFyazovL3VzL1JPT00vMTIz"
        ack = {"roomId": room_id, "id": "message-id"}
        method, path, body, headers = self.deliver(WEBEX, ack)
        self.assertEqual((method, path), ("POST", "/v1/messages"))
        self.assertEqual(self.https.call_args.args[0], "webexapis.com")
        self.assertEqual(headers["Authorization"], "Bearer fake-secret")
        self.assertEqual(json.loads(body), {"roomId": room_id, "text": MESSAGE})
        for answer in (dict(ack, roomId="other"), {"id": "m"}, dict(ack, id=123), dict(ack, id=" ")):
            self.deliver(WEBEX, answer, expected="unknown")
        os.environ["ROOM_ID"] = "person@example.org"
        self.reject(WEBEX)

    def test_zoom_only_posts_as_oauth_user_to_a_channel(self):
        os.environ["CHANNEL_ID"] = "825c9e31f1064c73b394c5e4557d3447"
        method, path, body, headers = self.deliver(ZOOM, {"id": "message-id"}, 201)
        self.assertEqual((method, path), ("POST", "/v2/chat/users/me/messages"))
        self.assertEqual(self.https.call_args.args[0], "api.zoom.us")
        self.assertEqual(headers["Authorization"], "Bearer fake-secret")
        self.assertEqual(json.loads(body), {"to_channel": os.environ["CHANNEL_ID"], "message": MESSAGE})
        self.deliver(ZOOM, {"id": "message-id"}, 200, "unknown")
        self.deliver(ZOOM, {"id": "message-id", "code": 123}, 201, "unknown")
        self.deliver(ZOOM, {"id": "message-id", "success": False}, 201, "unknown")
        self.deliver(ZOOM, {"id": []}, 201, "unknown")
        os.environ["CHANNEL_ID"] = "person@example.org"
        self.reject(ZOOM)

    def test_zulip_form_and_http_basic(self):
        ack = {"result": "success", "msg": "", "id": 45}
        method, path, body, headers = self.deliver(ZULIP, ack)
        self.assertEqual((method, path), ("POST", "/api/v1/messages"))
        self.assertEqual(self.https.call_args.args, ("chat.example.org", 8443))
        self.assertTrue(headers["Content-Type"].startswith("application/x-www-form-urlencoded"))
        scheme, token = headers["Authorization"].split(" ")
        self.assertEqual(scheme, "Basic")
        self.assertEqual(base64.b64decode(token), b"news-bot@example.org:fake-secret")
        self.assertEqual(
            parse_qs(body.decode()),
            {"type": ["stream"], "to": ["123"], "topic": ["새 소식 & 분석"], "content": [MESSAGE]},
        )
        for answer in (
            dict(ack, id=True),
            dict(ack, result="error"),
            dict(ack, ignored_parameters_unsupported=["topic"]),
        ):
            self.deliver(ZULIP, answer, expected="unknown")
        for key, value in (
            ("TOPIC", "a\nb"),
            ("CHANNEL_ID", "users"),
            ("CHANNEL_ID", "0"),
            ("EMAIL", "a:b@example.org"),
        ):
            with patch.dict(os.environ, {key: value}):
                self.reject(ZULIP)

    def test_matrix_requires_explicit_room_specific_acknowledgment(self):
        self.reject(dict(MATRIX, plain_room_env="ROOM_ID"))
        self.reject(dict(MATRIX, plain_room_env="room_id"))
        for room in ("", "yes", "!elsewhere:example.org"):
            os.environ["PLAIN_ROOM"] = room
            self.reject(MATRIX)
        for room in ("#alias:example.org", "!r:example.org/../another", "!short"):
            os.environ["ROOM_ID"] = os.environ["PLAIN_ROOM"] = room
            self.reject(MATRIX)
        os.environ["ROOM_ID"] = os.environ["PLAIN_ROOM"] = ROOM
        self.event["id"] = "../bad"
        self.reject(MATRIX)

    def test_matrix_notice_uses_stable_transaction_id_and_encoded_room(self):
        ack = {"event_id": "$unique:event.example"}
        method, path, body, headers = self.deliver(MATRIX, ack)
        self.assertEqual(method, "PUT")
        self.assertEqual(self.https.call_args.args, ("chat.example.org", 8443))
        self.assertEqual(
            path,
            "/_matrix/client/v3/rooms/%21r-1%3Aexample.org/send/m.room.message/nodera-" + self.event["id"],
        )
        self.assertEqual(headers["Authorization"], "Bearer fake-secret")
        self.assertEqual(json.loads(body), {"body": MESSAGE, "msgtype": "m.notice", "m.mentions": {}})
        self.assertEqual(path, self.deliver(MATRIX, ack)[1])
        self.event = envelope(dict(self.event["data"], text="changed"))
        self.assertNotEqual(path, self.deliver(MATRIX, ack)[1])
        os.environ["ROOM_ID"] = os.environ["PLAIN_ROOM"] = "!" + "A" * 43
        self.assertIn("/%21" + "A" * 43 + "/", self.deliver(MATRIX, ack)[1])
        for answer in ({"event_id": ""}, {"event_id": "fake-secret"}, dict(ack, errcode="M_FORBIDDEN")):
            self.deliver(MATRIX, answer, expected="unknown")

    def test_self_hosted_origins_and_credentials_fail_closed(self):
        for origin in (
            "http://chat.example.org",
            "https://user@chat.example.org",
            "https://chat.example.org/base",
            "https://chat.example.org?redirect=1",
            "https://chat.example.org#fragment",
            "https://127.0.0.1",
            "https://chat%2eexample.org",
            "https://localhost",
            "https://chat.example.org:0",
        ):
            with self.subTest(origin=origin), patch.dict(os.environ, SERVER=origin):
                self.reject(ZULIP)
                self.reject(MATRIX)
        os.environ["TOKEN"] = "fake-secret\r\nOther: invalid"
        for dest in (ZOOM, WEBEX, ZULIP, MATRIX):
            self.reject(dest)

    def test_digest_does_not_trigger_group_mentions_or_truncate_a_link(self):
        for kind, url, mention in (
            ("google_chat", GOOGLE + "?key=abc&token=fake-secret", "<users/all>"),
            ("mattermost", "https://chat.example.org/hooks/abc", "<!channel>"),
            ("rocket_chat", "https://chat.example.org/hooks/id/key", "@here"),
        ):
            os.environ["URL"] = url
            self.event["data"]["text"] = "message " + mention
            self.reject(channel(kind, "url"))
        self.event["data"]["text"] = "@**all**"
        self.reject(ZULIP)
        self.event["data"]["text"] = "한" * 850
        link = self.event["data"]["url"] = LINK + "/" + "a" * 1800
        _, _, body, _ = self.deliver(ZOOM, {"id": "m"}, 201)
        message = json.loads(body)["message"]
        self.assertLessEqual(len(message.encode()), 4000)
        self.assertTrue(message.endswith("…\n" + link))
        self.event["data"]["url"] = LINK + "/" + "a" * 4000
        self.reject(ZOOM)

    def test_delivery_uses_common_bounded_retry_and_ambiguous_result_handling(self):
        for code, expected in ((302, "failed"), (401, "failed"), (429, "retry"), (502, "unknown")):
            self.deliver(ZOOM, {"id": "fake-secret"}, code, expected)
        self.deliver(ZOOM, b"<html>fake-secret</html>", 201, "unknown")
        self.deliver(ZOOM, b'{"id":"fake-secret"}' + b" " * 65536, 201, "unknown")
        self.deliver(ZOOM, {"error": "fake-secret", "id": "fake-secret"}, 201, "unknown")


if __name__ == "__main__":
    unittest.main()
