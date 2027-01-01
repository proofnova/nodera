"""Text-only workplace connectors. The shared transport handles TLS and HTTP errors."""

import base64
import hmac
import re
import time
from urllib.parse import urlencode

from .channel_common import _env, _https, _json, _message, _require, _result

FIELDS = {
    "wecom": ({"url_env"}, set()),
    "lark": ({"url_env"}, {"secret_env"}),
    "feishu": ({"url_env"}, {"secret_env"}),
    "dingtalk": ({"url_env"}, {"secret_env"}),
    "jandi": ({"url_env"}, set()),
    "naver_works": ({"token_env", "bot_id_env", "channel_id_env"}, set()),
    "chatwork": ({"token_env", "room_id_env"}, set()),
    "kakao_work": ({"token_env", "conversation_id_env"}, set()),
}

_HOOKS = {
    "wecom": ("qyapi.weixin.qq.com", r"/cgi-bin/webhook/send", r"key=[a-zA-Z0-9_-]+"),
    "dingtalk": ("oapi.dingtalk.com", r"/robot/send", r"access_token=[a-zA-Z0-9_-]+"),
    "lark": ("open.larksuite.com", r"/open-apis/bot/v2/hook/[a-zA-Z0-9_-]+", ""),
    "feishu": ("open.feishu.cn", r"/open-apis/bot/v2/hook/[a-zA-Z0-9_-]+", ""),
    "jandi": ("wh.jandi.com", r"/connect-api/webhook/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_.~-]+", ""),
}


def _hook(channel):
    endpoint = _env(channel, "url_env")
    parts = _https(endpoint, endpoint=True)
    host, path, query = _HOOKS[channel["kind"]]
    _require(
        parts.hostname == host
        and parts.port in (None, 443)
        and re.fullmatch(path, parts.path)
        and parts.path.rsplit("/", 1)[-1] not in (".", "..")
        and re.fullmatch(query, parts.query)
        and ("?" in endpoint) == bool(query)
    )
    return endpoint


def _signature(key, message):
    return base64.b64encode(hmac.digest(key.encode(), message.encode(), "sha256")).decode("ascii")


def _group_bot(channel, headers, text, url):
    kind = channel["kind"]
    endpoint = _hook(channel)
    secret = None
    if "secret_env" in channel:
        secret = _env(channel, "secret_env")
        _require(re.fullmatch(r"[!-~]{1,512}", secret), "invalid_secret")
    if kind == "jandi":
        headers["Accept"] = "application/vnd.tosslab.jandi-v2+json"
        payload = {"body": _message(text, url, 5000)}
    elif kind in ("lark", "feishu"):
        content = _message(text, url, 12000)
        _require(not re.search(r"<at\b", content, re.I), "invalid_message")
        payload = {"msg_type": "text", "content": {"text": content}}
        if secret:
            # Lark signs an empty message with the timestamp and secret as the key.
            stamp = str(int(time.time()))
            payload.update(timestamp=stamp, sign=_signature(stamp + "\n" + secret, ""))
    else:
        payload = {
            "msgtype": "text",
            "text": {"content": _message(text, url, 2048 if kind == "wecom" else 4000)},
        }
        if kind == "dingtalk":
            payload["at"] = {"isAtAll": False}
            if secret:
                # DingTalk instead signs the millisecond timestamp and secret, in the query.
                stamp = str(int(time.time() * 1000))
                sign = _signature(secret, stamp + "\n" + secret)
                endpoint += "&" + urlencode({"timestamp": stamp, "sign": sign})
    return endpoint, _json(payload)


def _identifier(channel, key):
    value = _env(channel, key)
    _require(re.fullmatch(r"[1-9][0-9]{0,18}", value) and int(value) < 2**63, "invalid_recipient")
    return value


def prepare(channel, event):
    """Build exactly one provider request from the short public digest."""
    kind = channel["kind"]
    data = event["data"]
    text, url = data["text"], data.get("url")
    headers = {"Content-Type": "application/json"}
    if kind in _HOOKS:
        endpoint, body = _group_bot(channel, headers, text, url)
        return "POST", endpoint, headers, body, None, None

    token = _env(channel, "token_env")
    _require(re.fullmatch(r"[a-zA-Z0-9._~+/-]+=*", token), "invalid_token")
    if kind == "chatwork":
        receiver = _identifier(channel, "room_id_env")
        endpoint = f"https://api.chatwork.com/v2/rooms/{receiver}/messages"
        headers = {"X-ChatWorkToken": token, "Content-Type": "application/x-www-form-urlencoded"}
        message = _message(text, url, 12000)
        _require(not re.search(r"\[(?:toall\]|to:|rp\b)", message, re.I), "invalid_message")
        body = urlencode({"body": message}).encode()
    elif kind == "naver_works":
        bot = _identifier(channel, "bot_id_env")
        receiver = _env(channel, "channel_id_env")
        _require(re.fullmatch(r"[a-zA-Z0-9_-]{1,256}", receiver), "invalid_recipient")
        endpoint = f"https://www.worksapis.com/v1.0/bots/{bot}/channels/{receiver}/messages"
        headers["Authorization"] = "Bearer " + token
        body = _json({"content": {"type": "text", "text": _message(text, url, 2000)}})
    else:
        _require(kind == "kakao_work")
        receiver = _identifier(channel, "conversation_id_env")
        endpoint = "https://api.kakaowork.com/v1/messages.send"
        headers["Authorization"] = "Bearer " + token
        message = _message(text, url, 10000)
        _require("[@" not in message, "invalid_message")
        body = _json({"conversation_id": receiver, "text": message})
    return "POST", endpoint, headers, body, receiver, None


def _bot_result(kind, answer):
    if kind in ("lark", "feishu"):
        code = answer.get("code", answer.get("StatusCode"))
        if "StatusCode" in answer and (type(answer["StatusCode"]) is not int or answer["StatusCode"] != code):
            return None
        throttled = (11232,)
    else:
        code = answer.get("errcode")
        # DingTalk documents a numeric field but shows quoted digits in its example.
        if kind == "dingtalk" and isinstance(code, str) and re.fullmatch(r"0|[1-9][0-9]{0,8}", code):
            code = int(code)
        throttled = (410100,) if kind == "dingtalk" else (45009, 45033)
    if type(code) is not int:
        return None
    if code in throttled:
        return _result("retry", "rate_limited", 600 if kind == "dingtalk" else 60)
    if code != 0:
        return _result("failed", "provider_rejected")
    return _result("sent", "accepted")


def classify(kind, status, answer, raw, receiver):
    """Accept only the expected HTTP result and its provider-specific acknowledgement."""
    if kind == "kakao_work" and answer.get("success") is False:
        return _result("failed", "provider_rejected")
    if kind != "jandi" and ("error" in answer or "errors" in answer or answer.get("success") is False):
        # A contradictory acknowledgement cannot safely be retried or marked as sent.
        return None
    if kind == "jandi":
        # JANDI specifies HTTP acceptance and error codes, but no message ID.
        code = answer.get("code")
        if code in (42900, "42900"):
            return _result("retry", "rate_limited", 60)
        if (
            code in (40000, "40000")
            or answer.get("success") is False
            or "error" in answer
            or "errors" in answer
        ):
            return _result("failed", "provider_rejected")
        if "code" in answer and not (type(code) is int and code == 0):
            return None
        ok = status in (200, 201, 202, 204) and (
            raw.strip() in (b"", b"{}", b"OK", b"ok", b"true") or answer.get("success") is True
        )
    elif kind in _HOOKS:
        return _bot_result(kind, answer) if status == 200 else None
    elif kind == "kakao_work":
        item = answer.get("message")
        ok = (
            status == 200
            and answer.get("success") is True
            and isinstance(item, dict)
            and item.get("conversation_id") == receiver
            and isinstance(item.get("id"), str)
            and re.fullmatch(r"[1-9][0-9]*", item["id"])
        )
    elif kind == "chatwork":
        key = answer.get("message_id")
        ok = status == 200 and isinstance(key, str) and re.fullmatch(r"[1-9][0-9]*", key)
    elif kind == "naver_works":
        key = answer.get("messageId")
        ok = status == 201 and isinstance(key, str) and key.strip()
    else:
        return None
    return _result("sent", "accepted") if ok else None
