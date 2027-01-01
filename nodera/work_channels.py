"""Outbound workplace notifications. Only the operator supplies destinations and credentials."""

import base64
import re
from urllib.parse import parse_qsl, quote, urlencode

from .channel_common import _env, _https, _json, _message, _require, _result

FIELDS = {
    "google_chat": ({"url_env"}, set()),
    "mattermost": ({"url_env"}, set()),
    "rocket_chat": ({"url_env"}, set()),
    "webex": ({"token_env", "room_id_env"}, set()),
    "zoom": ({"token_env", "channel_id_env"}, set()),
    "zulip": ({"server_env", "email_env", "token_env", "channel_id_env", "topic_env"}, set()),
    "matrix": ({"server_env", "token_env", "room_id_env", "plain_room_env"}, set()),
}

_HOOKS = {"mattermost": r"/hooks/[A-Za-z0-9_-]+", "rocket_chat": r"/hooks/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+"}
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_REPLY_OPTIONS = {
    "MESSAGE_REPLY_OPTION_UNSPECIFIED",
    "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD",
    "REPLY_MESSAGE_OR_FAIL",
}


def _google_space(url):
    parts = _https(url, endpoint=True)
    _require(parts.netloc.lower() in ("chat.googleapis.com", "chat.googleapis.com:443"))
    space = re.fullmatch(r"/v1/spaces/([A-Za-z0-9_-]+)/messages", parts.path)
    _require(space and not re.search(r"%(?![0-9a-fA-F]{2})", parts.query))
    pairs = parse_qsl(
        parts.query, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=4
    )
    params = dict(pairs)
    _require(
        len(params) == len(pairs) and params.keys() <= {"key", "token", "threadKey", "messageReplyOption"}
    )
    for key in ("key", "token"):
        _require(re.fullmatch(r"[a-zA-Z0-9._~+/-]+=*", params.get(key, "")))
    if "messageReplyOption" in params:
        _require(params["messageReplyOption"] in _REPLY_OPTIONS)
    if "threadKey" in params:
        _require(params["threadKey"].isprintable() and params["threadKey"].strip())
    return space[1]


def _trusted_endpoint(url):
    """Self-hosted services use an operator-selected DNS name and optional HTTPS port."""
    parts = _https(url, endpoint=True)
    _require(
        "?" not in url
        and len(parts.hostname) <= 253
        and re.fullmatch(rf"(?:{_LABEL}\.)+{_LABEL}(?::[0-9]+)?", parts.netloc.lower())
        and parts.hostname.split(".")[-1][0].isalpha()
    )
    return parts


def _server(channel):
    url = _env(channel, "server_env")
    _require(_trusted_endpoint(url).path in ("", "/"))
    return url.rstrip("/")


def _matrix_endpoint(channel, event_id):
    room = _env(channel, "room_id_env")
    # Require an independent, room-specific opt-in. This connector cannot inspect room state.
    _require(
        channel["room_id_env"].upper() != channel["plain_room_env"].upper()
        and _env(channel, "plain_room_env") == room,
        "plain_room_not_confirmed",
    )
    # Legacy server-qualified IDs and v12 domainless IDs (base64url SHA-256).
    _require(
        len(room) <= 255
        and re.fullmatch(r"!(?:[\w-]+:[a-zA-Z0-9.-]+(?::[0-9]{1,5})?|[\w-]{43})", room, re.ASCII)
    )
    _require(re.fullmatch(r"[a-f0-9]{64}", event_id))
    return f"{_server(channel)}/_matrix/client/v3/rooms/{quote(room, safe='')}/send/m.room.message/nodera-{event_id}"


def prepare(channel, event):
    kind = channel["kind"]
    data = event["data"]
    text = _message(data["text"], data.get("url"), 4000)
    headers = {"Content-Type": "application/json; charset=utf-8"}
    method = "POST"
    receiver = None
    if kind in _HOOKS or kind == "google_chat":
        endpoint = _env(channel, "url_env")
        if kind == "google_chat":
            receiver = _google_space(endpoint)
            _require(not re.search(r"<users/", text, re.I), "invalid_message")
        else:
            _require(re.fullmatch(_HOOKS[kind], _trusted_endpoint(endpoint).path))
            _require(not re.search(r"(?:@|<!)(?:all|channel|here|everyone)\b", text, re.I), "invalid_message")
        body = _json({"text": text})
    elif kind == "zulip":
        endpoint = _server(channel) + "/api/v1/messages"
        _require("@*" not in text, "invalid_message")
        email = _env(channel, "email_env")
        token = _env(channel, "token_env")
        _require(re.fullmatch(r"[A-Za-z0-9_+.-]+@[A-Za-z0-9.-]+", email))
        _require(re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token), "invalid_token")
        channel_id = _env(channel, "channel_id_env")
        topic = _env(channel, "topic_env")
        _require(re.fullmatch(r"[1-9][0-9]{0,18}", channel_id))
        _require(topic.isprintable() and topic.strip() == topic and len(topic) <= 60)
        headers["Content-Type"] = "application/x-www-form-urlencoded; charset=utf-8"
        headers["Authorization"] = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode("ascii")
        # "stream" is the backwards-compatible spelling for a channel message.
        body = urlencode(dict(type="stream", to=channel_id, topic=topic, content=text)).encode()
    else:
        token = _env(channel, "token_env")
        _require(re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token), "invalid_token")
        headers["Authorization"] = "Bearer " + token
        if kind == "webex":
            endpoint = "https://webexapis.com/v1/messages"
            receiver = _env(channel, "room_id_env")
            _require(re.fullmatch(r"[A-Za-z0-9_+/-]{1,1024}={0,2}", receiver))
            body = _json({"roomId": receiver, "text": text})
        elif kind == "zoom":
            endpoint = "https://api.zoom.us/v2/chat/users/me/messages"
            channel_id = _env(channel, "channel_id_env")
            _require(re.fullmatch(r"[A-Za-z0-9_-]{1,256}", channel_id))
            body = _json({"to_channel": channel_id, "message": text})
        else:
            _require(kind == "matrix")
            method = "PUT"
            endpoint = _matrix_endpoint(channel, event["id"])
            body = _json({"msgtype": "m.notice", "body": text, "m.mentions": {}})
    return method, endpoint, headers, body, receiver, None


def classify(kind, status, answer, raw, receiver):
    """Accept provider-specific acknowledgements only. A generic 2xx can be a proxy error."""
    if {"error", "errors", "errcode"} & answer.keys() or answer.get("success", True) is not True:
        return None
    message_id = answer.get("id")
    if kind == "mattermost":
        ok = status == 200 and raw.strip() == b"ok"
    elif kind == "rocket_chat":
        ok = status == 200 and answer.get("success") is True and "responses" not in answer
    elif kind == "google_chat":
        name = answer.get("name")
        ok = (
            status == 200
            and isinstance(name, str)
            and re.fullmatch(rf"spaces/{re.escape(receiver)}/messages/[A-Za-z0-9_.-]+", name)
        )
    elif kind == "matrix":
        event_id = answer.get("event_id")
        ok = status == 200 and isinstance(event_id, str) and re.fullmatch(r"\$[!-~]+", event_id)
    elif kind == "zulip":
        ok = (
            status == 200
            and answer.get("result") == "success"
            and type(message_id) is int
            and message_id > 0
            and not answer.get("ignored_parameters_unsupported")
        )
    else:
        if not isinstance(message_id, str) or not re.fullmatch(r"[!-~]+", message_id):
            return None
        if kind == "webex":
            ok = status in (200, 201) and answer.get("roomId") == receiver
        else:
            ok = kind == "zoom" and status == 201 and "code" not in answer
    return _result("sent", "accepted") if ok else None
