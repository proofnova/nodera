"""Private device notifications and authenticated Nextcloud Talk conversations."""

import base64
import re
from urllib.parse import urlencode

from .channel_common import _env, _https, _json, _message, _require, _result

FIELDS = {
    "ntfy": ({"server_env", "topic_env", "token_env"}, set()),
    "gotify": ({"server_env", "token_env"}, set()),
    "pushover": ({"token_env", "user_key_env"}, {"device_env"}),
    "pushbullet": ({"token_env", "device_env"}, set()),
    "nextcloud_talk": ({"server_env", "user_env", "token_env", "room_id_env"}, set()),
}


def _base(channel):
    url = _env(channel, "server_env")
    parts = _https(url, endpoint=True)
    _require("?" not in url and re.fullmatch(r"(?:/[A-Za-z0-9_~-]+)*/?", parts.path), "invalid_server")
    return url.rstrip("/")


def prepare(channel, event):
    kind = channel["kind"]
    token = _env(channel, "token_env")
    _require(re.fullmatch(r"[!-~]+", token), "invalid_token")
    data = event["data"]
    text = _message(data["text"], data.get("url"), 4000)
    headers = {"Content-Type": "application/json; charset=utf-8"}
    receiver = None
    if kind == "nextcloud_talk":
        user = _env(channel, "user_env")
        receiver = _env(channel, "room_id_env")
        _require(
            not re.search(r"[:\s\x00-\x1f\x7f]", user) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", receiver)
        )
        credentials = base64.b64encode(f"{user}:{token}".encode()).decode("ascii")
        headers["Authorization"] = "Basic " + credentials
        headers["OCS-APIRequest"] = "true"
        headers["Accept"] = "application/json"
        endpoint = f"{_base(channel)}/ocs/v2.php/apps/spreed/api/v1/chat/{receiver}"
        body = _json({"message": text})
    elif kind == "pushover":
        receiver = _env(channel, "user_key_env")
        _require(all(re.fullmatch("[a-zA-Z0-9]{30}", key) for key in (token, receiver)))
        form = {"token": token, "user": receiver, "message": data["text"]}
        if data.get("url"):
            form["url"] = data["url"]
        if "device_env" in channel:
            device = _env(channel, "device_env")
            _require(re.fullmatch(r"[a-zA-Z0-9_-]{1,25}", device))
            form["device"] = device
        endpoint = "https://api.pushover.net/1/messages.json"
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(form).encode()
    elif kind == "pushbullet":
        receiver = _env(channel, "device_env")
        _require(re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", receiver))
        headers["Access-Token"] = token
        endpoint = "https://api.pushbullet.com/v2/pushes"
        body = _json({"type": "note", "body": text, "device_iden": receiver})
    elif kind == "ntfy":
        receiver = _env(channel, "topic_env")
        _require(
            re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", receiver)
            and receiver not in {"docs", "app", "file", "static", "v1", "auth", "config.js"}
        )
        _require(re.fullmatch(r"[a-zA-Z0-9._~+/-]+=*", token), "invalid_token")
        headers["Authorization"] = "Bearer " + token
        endpoint = _base(channel) + "/"
        body = _json({"topic": receiver, "message": text})
    else:
        _require(kind == "gotify")
        headers["X-Gotify-Key"] = token
        endpoint = _base(channel) + "/message"
        body = _json({"title": "NODERA", "message": text})
    return "POST", endpoint, headers, body, receiver, None


def _positive(value):
    return type(value) is int and value > 0


def _identifier(value):
    return isinstance(value, str) and bool(value.strip())


def classify(kind, status, answer, raw, receiver):
    if "error" in answer or answer.get("errors"):
        return _result("failed", "provider_rejected")
    if kind == "ntfy":
        ok = (
            answer.get("event") == "message"
            and answer.get("topic") == receiver
            and _identifier(answer.get("id"))
        )
    elif kind == "pushbullet":
        ok = (
            answer.get("type") == "note"
            and answer.get("target_device_iden") == receiver
            and _identifier(answer.get("iden"))
        )
    elif kind == "pushover":
        ok = (
            status == 200
            and type(answer.get("status")) is int
            and answer["status"] == 1
            and _identifier(answer.get("request"))
        )
    elif kind == "nextcloud_talk":
        ocs = answer.get("ocs")
        if (
            not isinstance(ocs, dict)
            or not isinstance(ocs.get("meta"), dict)
            or not isinstance(ocs.get("data"), dict)
        ):
            return None
        post = ocs["data"]
        ok = (
            status == 201
            and ocs["meta"].get("status") == "ok"
            and _positive(post.get("id"))
            and post.get("token") == receiver
        )
    else:
        ok = kind == "gotify" and _positive(answer.get("id")) and _positive(answer.get("appid"))
    return _result("sent", "accepted") if ok else None
