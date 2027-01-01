"""Exercise workplace connectors through the shared HTTPS boundary, without opening sockets."""

import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from nodera import asia_channels, channels
from nodera.inbox import envelope

HOOKS = {
    "wecom": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test-key",
    "lark": "https://open.larksuite.com/open-apis/bot/v2/hook/test-key",
    "feishu": "https://open.feishu.cn/open-apis/bot/v2/hook/test-key",
    "dingtalk": "https://oapi.dingtalk.com/robot/send?access_token=test-key",
    "jandi": "https://wh.jandi.com/connect-api/webhook/123/test-key",
}
REPORT = "https://example.org/research"
TEXT = "문명 1 & 2 + 3"
MESSAGE = TEXT + "\n" + REPORT


class AsiaChannelTests(unittest.TestCase):
    def setUp(self):
        self.https = self.enterContext(patch.object(channels.http.client, "HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value.__enter__.return_value
        self.response.getheader.return_value = None
        self.event = envelope(
            dict(text=TEXT, url=REPORT, kind="frontier", language="ko", details=["private"])
        )
        self.enterContext(patch.object(asia_channels.time, "time", return_value=1_800_000_000.125))
        env = dict(TOKEN="test-token", SECRET="test-secret", BOT="101", ROOM="203", CHANNEL="abc-123_X")
        env.update({kind.upper(): url for kind, url in HOOKS.items()})
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.dest = {
            "naver_works": dict(bot_id_env="BOT", channel_id_env="CHANNEL", token_env="TOKEN"),
            "chatwork": dict(room_id_env="ROOM", token_env="TOKEN"),
            "kakao_work": dict(conversation_id_env="ROOM", token_env="TOKEN"),
            **{kind: dict(url_env=kind.upper()) for kind in HOOKS},
        }
        for kind, fields in self.dest.items():
            fields.update(name="test", kind=kind)

    def post(self, kind, answer, status=200):
        self.response.status = status
        self.response.read.return_value = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
        result = channels.send(self.dest[kind], self.event)
        for secret in ("test-secret", "test-key", "test-token", "private"):
            self.assertNotIn(secret, str(result))
        return result

    def request(self, host, target):
        self.assertEqual(self.https.call_args.args, (host, None))
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", target))
        for secret in (b"test-secret", b"test-token", b"test-key", b"private"):
            self.assertNotIn(secret, body)
        if headers["Content-Type"] == "application/json":
            return headers, json.loads(body)
        return headers, parse_qs(body.decode("ascii"), strict_parsing=True)

    def test_schema_checks_and_preflight_do_not_send(self):
        self.assertEqual(set(self.dest), set(asia_channels.FIELDS))
        for kind, config in self.dest.items():
            with self.subTest(kind=kind):
                self.assertIsNone(channels.preflight(config, self.event))
                for key in asia_channels.FIELDS[kind][0]:
                    incomplete = dict(config)
                    del incomplete[key]
                    self.assertEqual(channels.preflight(incomplete, self.event), "invalid_settings")
                self.assertEqual(
                    channels.preflight(dict(config, secret="test-secret"), self.event), "invalid_settings"
                )
        self.https.assert_not_called()

    def test_unsigned_hooks(self):
        for kind, endpoint in HOOKS.items():
            with self.subTest(kind=kind):
                answer = {"errcode": 0} if kind in ("wecom", "dingtalk") else {"code": 0}
                self.assertEqual(self.post(kind, b"" if kind == "jandi" else answer)["status"], "sent")
                parts = urlsplit(endpoint)
                headers, data = self.request(parts.hostname, endpoint.split(parts.netloc)[1])
                if kind == "jandi":
                    self.assertEqual(headers["Accept"], "application/vnd.tosslab.jandi-v2+json")
                    self.assertEqual(data, {"body": MESSAGE})
                elif kind in ("lark", "feishu"):
                    self.assertEqual(data, {"msg_type": "text", "content": {"text": MESSAGE}})
                else:
                    if kind == "dingtalk":
                        self.assertEqual(data.pop("at"), {"isAtAll": False})
                    self.assertEqual(data, {"msgtype": "text", "text": {"content": MESSAGE}})

    def test_lark_and_feishu_use_seconds_and_a_signature_in_json(self):
        for kind in ("lark", "feishu"):
            self.dest[kind]["secret_env"] = "SECRET"
            self.assertEqual(self.post(kind, {"StatusCode": 0})["status"], "sent")
            parts = urlsplit(HOOKS[kind])
            _, data = self.request(parts.hostname, parts.path)
            self.assertEqual(data["timestamp"], "1800000000")
            self.assertEqual(data["sign"], "6sl7EThOruPMfgQjyzlOwULjAUpMjt7LI8zFW2aOXhM=")
            self.assertEqual(data["content"]["text"], MESSAGE)

    def test_dingtalk_signs_milliseconds_in_encoded_query(self):
        self.dest["dingtalk"]["secret_env"] = "SECRET"
        self.assertEqual(self.post("dingtalk", {"errcode": "0"})["status"], "sent")
        _, data = self.request(
            "oapi.dingtalk.com",
            "/robot/send?access_token=test-key&timestamp=1800000000125"
            "&sign=CGseO%2F1i%2BehxT%2FAQ2gRSU9%2B%2BQ%2F%2FxniDfpDxc7QsvZsM%3D",
        )
        self.assertFalse(data["at"]["isAtAll"])
        self.assertNotIn("sign", data)

    def test_works_room_and_shortened_multibyte_content(self):
        self.event["data"]["text"] = "한" * 850
        self.assertEqual(self.post("naver_works", {"messageId": "room-message"}, 201)["status"], "sent")
        headers, data = self.request("www.worksapis.com", "/v1.0/bots/101/channels/abc-123_X/messages")
        self.assertEqual(headers["Authorization"], "Bearer test-token")
        self.assertEqual(data["content"]["type"], "text")
        message = data["content"]["text"]
        self.assertTrue(message.endswith("…\n" + REPORT))
        self.assertLessEqual(len(message.encode()), 2000)
        self.assertNotIn("�", message)
        self.assertEqual(self.post("naver_works", {"messageId": "room-message"})["status"], "unknown")
        self.assertEqual(self.post("naver_works", {"messageId": " "}, 201)["status"], "unknown")

    def test_chatwork_form_body_is_lossless(self):
        self.assertEqual(self.post("chatwork", {"message_id": "500"})["status"], "sent")
        headers, form = self.request("api.chatwork.com", "/v2/rooms/203/messages")
        self.assertEqual(
            headers, {"Content-Type": "application/x-www-form-urlencoded", "X-ChatWorkToken": "test-token"}
        )
        self.assertEqual(form, {"body": [MESSAGE]})
        for key in (False, 0, "", "0", "-1", "private"):
            self.assertEqual(self.post("chatwork", {"message_id": key})["status"], "unknown")

    def test_kakao_work_requires_matching_conversation_and_message_id(self):
        message = {"id": "123", "conversation_id": "203"}
        self.assertEqual(self.post("kakao_work", {"success": True, "message": message})["status"], "sent")
        headers, data = self.request("api.kakaowork.com", "/v1/messages.send")
        self.assertEqual(headers["Authorization"], "Bearer test-token")
        self.assertEqual(data, {"conversation_id": "203", "text": MESSAGE})
        for item in (dict(message, conversation_id="204"), {"id": "123"}, dict(message, id=False), []):
            self.assertEqual(self.post("kakao_work", {"success": True, "message": item})["status"], "unknown")
        self.assertEqual(self.post("kakao_work", {"success": 1, "message": message})["status"], "unknown")
        self.assertEqual(self.post("kakao_work", {"success": False, "error": "private"})["status"], "failed")

    def test_2xx_is_not_proof_of_acceptance(self):
        for kind in self.dest:
            self.assertEqual(self.post(kind, b"<html>private</html>")["status"], "unknown")
        for kind, answer, status in (
            ("jandi", {"success": True, "code": 123}, 200),
            ("chatwork", {"message_id": "123", "errors": ["private"]}, 200),
            ("wecom", {"errcode": 0, "error": "private"}, 200),
            ("naver_works", {"messageId": "123", "success": False}, 201),
        ):
            self.assertEqual(self.post(kind, answer, status)["status"], "unknown")
        for kind in ("lark", "feishu", "wecom", "dingtalk"):
            key = "code" if kind in ("lark", "feishu") else "errcode"
            self.assertEqual(self.post(kind, {key: False})["status"], "unknown")
            self.assertEqual(self.post(kind, {key: 100, "msg": "test-secret"})["status"], "failed")
            self.assertEqual(self.post(kind, {key: 0}, 202)["status"], "unknown")
        self.assertEqual(self.post("lark", {"code": 0, "StatusCode": 9})["status"], "unknown")
        self.assertEqual(self.post("jandi", b"", 204)["status"], "sent")
        for error in ({"code": 40000}, {"success": False}, {"error": "private"}):
            self.assertEqual(self.post("jandi", error)["status"], "failed")

    def test_rate_limits_and_http_errors_override_positive_replies(self):
        for kind, reply in (
            ("feishu", {"code": 11232}),
            ("lark", {"code": 11232}),
            ("wecom", {"errcode": 45009}),
            ("jandi", {"code": "42900"}),
            ("dingtalk", {"errcode": "410100"}),
        ):
            self.assertEqual(
                self.post(kind, reply),
                dict(status="retry", code="rate_limited", retry_after=600 if kind == "dingtalk" else 60),
            )
        self.response.getheader.return_value = "92"
        self.assertEqual(self.post("lark", {"code": 0}, 429)["retry_after"], 92)
        self.assertEqual(self.post("lark", {"code": 0}, 502)["status"], "unknown")
        self.assertEqual(self.post("wecom", {"errcode": 0}, 307)["status"], "failed")

    def test_invalid_endpoints_and_duplicate_query_parameters_are_never_contacted(self):
        for kind, url in HOOKS.items():
            host = urlsplit(url).hostname
            for bad in (
                url.replace(host, host + ".invalid"),
                url.replace(host, host + ":9999"),
                url.replace(host, "visitor@" + host),
                url.replace("https:", "http:"),
                url + "#test-key",
                url + ("&" if "?" in url else "?") + "key=test-key",
                url.replace("test-key", "../test-key"),
                url.replace("test-key", "%2F"),
            ):
                with self.subTest(kind=kind, url=bad), patch.dict(os.environ, {kind.upper(): bad}):
                    self.assertEqual(self.post(kind, b"")["status"], "failed")
        for kind, url in (
            ("lark", HOOKS["feishu"]),
            ("dingtalk", HOOKS["dingtalk"] + "&timestamp=1&sign=x"),
            ("jandi", "https://wh.jandi.com/connect-api/webhook/.."),
        ):
            with patch.dict(os.environ, {kind.upper(): url}):
                self.assertEqual(self.post(kind, b"")["status"], "failed")
        self.https.assert_not_called()

    def test_missing_secrets_recipient_injection_and_mentions_are_refused(self):
        for kind in ("lark", "feishu", "dingtalk"):
            self.dest[kind]["secret_env"] = "MISSING"
            self.assertEqual(channels.preflight(self.dest[kind], self.event), "missing_or_invalid_env")
            self.dest[kind]["secret_env"] = "SECRET"
        for kind, env in (
            ("naver_works", {"BOT": "0"}),
            ("naver_works", {"CHANNEL": "abc/../def"}),
            ("chatwork", {"ROOM": "1?x"}),
            ("kakao_work", {"ROOM": str(2**63)}),
            ("chatwork", {"TOKEN": "test-token\r\nX: private"}),
            ("feishu", {"SECRET": "test-secret\n"}),
        ):
            with patch.dict(os.environ, env):
                self.assertEqual(self.post(kind, b"")["status"], "failed")
        for kind, text in (("kakao_work", "[@123]"), ("lark", '<at user_id="all">'), ("chatwork", "[toall]")):
            self.event["data"]["text"] = text
            self.assertEqual(self.post(kind, b"")["code"], "invalid_message")
        self.https.assert_not_called()
