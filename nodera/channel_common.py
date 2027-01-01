"""Strict parsing and message formatting shared by the built-in HTTPS connectors."""

import json
import os
import re
import time
from urllib.parse import urlsplit


class _Invalid(ValueError):
    """Only constant diagnostic codes may cross this boundary."""


def _require(ok, code="invalid_settings"):
    if not ok:
        raise _Invalid(code)


def _unique(pairs):
    data = dict(pairs)
    _require(len(pairs) == len(data), "ambiguous_context")
    return data


def _env(channel, key):
    value = os.environ.get(channel[key])
    _require(value and len(value) <= 16384, "missing_or_invalid_env")
    return value


def _https(value, *, endpoint=False):
    _require(isinstance(value, str) and len(value) <= 8192)
    _require(not re.search(r"[\s\\\x00-\x1f\x7f]", value))
    parts = urlsplit(value)
    _require(parts.scheme == "https" and parts.hostname and parts.username is None and parts.port != 0)
    if endpoint:
        _require(value.isascii() and "#" not in value)
    return parts


def _json(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def _message(text, url, limit):
    """Leave the entire link intact, limiting UTF-8 bytes including the ellipsis."""
    tail = "\n" + url if url else ""
    room = limit - len(tail.encode())
    _require(room >= 4, "link_too_long")
    raw = text.encode()
    if len(raw) > room:
        text = raw[: room - 3].decode(errors="ignore").rstrip() + "…"
    return text + tail


def _conversation(channel, event=None):
    """Consume a verified inbound messaging event supplied by the trusted receiving app."""
    account = _env(channel, "account_id_env")
    if event is None:
        event = json.loads(_env(channel, "conversation_env"), object_pairs_hook=_unique)
    sender = event["sender"]["id"]
    stamp = event["timestamp"]
    message = event["message"]
    _require(
        re.fullmatch(r"[1-9][0-9]{0,31}", account)
        and isinstance(sender, str)
        and re.fullmatch(r"[1-9][0-9]{0,31}", sender)
        and event["recipient"]["id"] == account != sender
        and type(stamp) is int
        and isinstance(message.get("mid"), str)
        and message["mid"]
        and not any(message.get(k) for k in ("is_echo", "is_self", "is_deleted"))
        and not event.get("is_self"),
        "invalid_conversation",
    )
    _require(0 <= time.time() * 1000 - stamp < 86_400_000, "outside_reply_window")
    return account, sender, stamp + 86_400_000


def _result(status, code, retry_after=0):
    return {"status": status, "code": code, "retry_after": retry_after}
