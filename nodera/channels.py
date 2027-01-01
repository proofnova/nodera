"""One explicit HTTPS POST per delivery. Only fixed status codes leave the adapter."""

import http.client
import json
import math
import os
import re
import ssl
import time
from contextlib import suppress
from email.utils import parsedate_to_datetime
from html import escape
from urllib.parse import urlencode, urlsplit

_TIMEOUT = 8
_LIMIT = 64 * 1024
# Required fields, optional fields. All fields except version point to environment variables.
_FIELDS = {
    "slack": ({"url_env"}, set()),
    "teams": ({"url_env"}, {"token_env"}),
    "webhook": ({"url_env"}, {"token_env"}),
    "discord": ({"url_env"}, set()),
    "telegram": ({"token_env", "chat_id_env"}, set()),
    "kakao_memo": ({"token_env"}, {"link_env"}),
    "kakao_friend": ({"token_env", "selection_env"}, {"link_env"}),
    "instagram": ({"token_env", "account_id_env", "conversation_env", "version"}, set()),
}


class _Invalid(ValueError):
    """Only constant diagnostic codes may cross this boundary."""


def _require(ok, code="invalid_settings"):
    if not ok:
        raise _Invalid(code)


def validate(channel: dict) -> None:
    """Check the shape of a channel without reading secrets, opening sockets or logging values."""
    _require(isinstance(channel, dict) and all(isinstance(v, str) for v in channel.values()))
    _require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", channel.get("name", "")))
    kind = channel.get("kind")
    _require(kind in _FIELDS)
    required, optional = _FIELDS[kind]
    keys = set(channel) - {"name", "kind"}
    _require(required <= keys <= required | optional)
    for key in keys:
        pattern = r"v[1-9][0-9]{0,2}[.]0" if key == "version" else r"[A-Za-z_][A-Za-z0-9_]{0,127}"
        _require(re.fullmatch(pattern, channel[key]))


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


def _conversation(channel):
    """Consume a verified inbound messaging event supplied by the trusted receiving app."""
    account = _env(channel, "account_id_env")
    event = json.loads(_env(channel, "conversation_env"))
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


def _kakao(channel, text, url, event_id):
    link = url or _env(channel, "link_env")
    _https(link)
    template = {
        "object_type": "text",
        "text": text if len(text) <= 200 else text[:199].rstrip() + "…",
        "link": {"web_url": link, "mobile_web_url": link},
    }
    form = {"template_object": _json(template)}
    receiver = None
    endpoint = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
    if channel["kind"] == "kakao_friend":
        # One user-selected recipient per operation. No ambiguous partial success or bulk resend.
        selection = json.loads(_env(channel, "selection_env"))
        receiver = selection["uuid"]
        _require(
            selection["event_id"] == event_id and re.fullmatch(r"[A-Za-z0-9_+=/-]{1,512}", receiver),
            "invalid_selection",
        )
        endpoint = "https://kapi.kakao.com/v1/api/talk/friends/message/default/send"
        form["receiver_uuids"] = _json([receiver])
    return endpoint, urlencode(form).encode(), receiver


def _prepare(channel, event):
    validate(channel)
    kind = channel["kind"]
    data = event["data"]
    text, url = data["text"], data.get("url")
    _require(isinstance(text, str) and text.strip() and len(text) <= 850, "invalid_message")
    if url is not None:
        _https(url)
    endpoint = _env(channel, "url_env") if "url_env" in channel else None
    token = _env(channel, "token_env") if "token_env" in channel else None
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token and kind != "telegram":
        _require(re.fullmatch(r"[a-zA-Z0-9._~+/-]+=*", token), "invalid_token")
        headers["Authorization"] = "Bearer " + token
    receiver = expires = None
    if endpoint:
        parts = _https(endpoint, endpoint=True)
        host = parts.hostname
        if kind != "webhook":
            _require(parts.port in (None, 443))
    if kind == "webhook":
        _require(event["specversion"] == "1.0" and re.fullmatch(r"[a-f0-9]{64}", event["id"]))
        headers["Content-Type"] = "application/cloudevents+json; charset=utf-8"
        headers["Idempotency-Key"] = event["id"]
        body = _json(event)
    elif kind == "slack":
        _require(host in ("hooks.slack.com", "hooks.slack-gov.com"))
        _require(re.fullmatch(r"/services/[-\w]+/[-\w]+/[-\w]+", parts.path) and not parts.query)
        content = escape(_message(text, url, 4000), quote=False)
        body = _json(dict(text=content, mrkdwn=False, unfurl_links=False, unfurl_media=False))
    elif kind == "teams":
        _require(host.endswith((".api.powerplatform.com", ".logic.azure.com")))
        _require(re.search(r"/workflows/[^/]+/triggers/[^/]+/paths/invoke/?$", parts.path))
        block = dict(type="TextBlock", wrap=True, text=_message(text, url, 12000))
        card = {
            "$schema": "https://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.2",
            "body": [block],
        }
        attachment = dict(
            contentType="application/vnd.microsoft.card.adaptive", contentUrl=None, content=card
        )
        body = _json(dict(type="message", attachments=[attachment]))
    elif kind == "discord":
        _require(host == "discord.com" and not parts.query)
        _require(re.fullmatch(r"/api/(?:v[0-9]+/)?webhooks/[0-9]+/[\w.-]+", parts.path))
        endpoint += "?wait=true"
        body = _json(dict(content=_message(text, url, 2000), allowed_mentions={"parse": []}))
    elif kind == "telegram":
        _require(re.fullmatch(r"[0-9]+:[\w-]+", token, re.ASCII), "invalid_token")
        receiver = _env(channel, "chat_id_env")
        _require(re.fullmatch(r"-?[1-9][0-9]{0,19}|@[A-Za-z0-9_]{1,32}", receiver))
        endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
        body = _json(
            dict(chat_id=receiver, text=_message(text, url, 4096), link_preview_options={"is_disabled": True})
        )
    elif kind == "instagram":
        account, receiver, expires = _conversation(channel)
        endpoint = f"https://graph.instagram.com/{channel['version']}/{account}/messages"
        body = _json(dict(recipient={"id": receiver}, message={"text": _message(text, url, 1000)}))
    else:
        headers["Content-Type"] = "application/x-www-form-urlencoded;charset=utf-8"
        endpoint, body, receiver = _kakao(channel, text, url, event["id"])
    _require(len(body) <= (1024 * 1024 if kind == "webhook" else _LIMIT), "payload_too_large")
    return _https(endpoint, endpoint=True), headers, body, receiver, expires


def _result(status, code, retry_after=0):
    return {"status": status, "code": code, "retry_after": retry_after}


def _seconds(value):
    try:
        if (
            type(value) in (float, int)
            or isinstance(value, str)
            and re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", value)
        ):
            delay = float(value)
        else:
            delay = parsedate_to_datetime(value).timestamp() - time.time() if isinstance(value, str) else 0
        return math.ceil(delay) if 0 < delay <= 2_147_483_647 else 0
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


def _classify(kind, status, retry_header, raw, receiver):
    if 300 <= status < 400:
        return _result("failed", "redirect_blocked")
    if status == 408 or status >= 500:
        # An upstream timeout or gateway error can occur after the service committed the message.
        return _result("unknown", "unconfirmed_http")
    try:
        answer = json.loads(raw) if len(raw) <= _LIMIT else {}
    except (ValueError, RecursionError):
        answer = {}
    if not isinstance(answer, dict):
        answer = {}
    telegram_limit = kind == "telegram" and answer.get("ok") is False and answer.get("error_code") == 429
    error = answer.get("error")
    instagram_limit = kind == "instagram" and isinstance(error, dict) and error.get("code") in (4, 17, 341)
    if status == 429 or telegram_limit or instagram_limit:
        parameters = answer.get("parameters")
        hint = None
        if kind == "telegram" and isinstance(parameters, dict):
            hint = parameters.get("retry_after")
        elif kind == "discord":
            hint = answer.get("retry_after")
        delay = max(_seconds(retry_header), _seconds(hint)) or 60
        return _result("retry", "rate_limited", delay)
    if kind.startswith("kakao_") and status == 400 and answer.get("code") in (-532, -533, -536):
        return _result("failed", "daily_quota")
    if not 200 <= status < 300:
        return _result("failed", "auth_rejected" if status in (401, 403) else "request_rejected")
    if len(raw) > _LIMIT:
        return _result("unknown", "oversize_response")
    if kind == "webhook":
        ok = True
    elif kind == "teams":
        ok = status in (200, 202, 204) and "error" not in answer
    elif kind == "slack":
        ok = status == 200 and raw.strip() == b"ok"
    elif kind == "discord":
        ok = isinstance(answer.get("id"), str) and answer["id"].isascii() and answer["id"].isdigit()
    elif kind == "telegram":
        message = answer.get("result")
        if answer.get("ok") is False:
            return _result("failed", "provider_rejected")
        ok = answer.get("ok") is True and isinstance(message, dict) and type(message.get("message_id")) is int
    elif kind == "kakao_memo":
        code = answer.get("result_code")
        ok = type(code) is int and code == 0
    elif kind == "kakao_friend":
        ok = answer.get("successful_receiver_uuids") == [receiver] and not answer.get("failure_info")
    else:
        ok = (
            answer.get("recipient_id") == receiver
            and isinstance(answer.get("message_id"), str)
            and answer["message_id"]
        )
    if ok:
        return _result("sent", "accepted")
    return _result("unknown", "unconfirmed_response")


def preflight(channel: dict, event: dict) -> str | None:
    """Validate a destination without contacting it or storing a broken binding."""
    try:
        _prepare(channel, event)
    except _Invalid as exc:
        return exc.args[0]
    except Exception:
        return "invalid_settings"
    return None


def send(channel: dict, event: dict) -> dict:
    """Return safe, bounded metadata only. No implicit retries, redirects, proxies or error echoes."""
    try:
        endpoint, headers, body, receiver, expires = _prepare(channel, event)
        target = endpoint.path or "/"
        if endpoint.query:
            target += "?" + endpoint.query
        connection = http.client.HTTPSConnection(endpoint.hostname, endpoint.port, timeout=_TIMEOUT)
    except _Invalid as exc:
        return _result("failed", exc.args[0])
    except Exception:
        return _result("failed", "invalid_settings")
    started = False
    try:
        # This phase boundary matters: a timeout after request() begins is ambiguous.
        connection.connect()
        if expires is not None and time.time() * 1000 >= expires:
            return _result("failed", "outside_reply_window")
        started = True
        connection.request("POST", target, body, headers)
        with connection.getresponse() as response:
            return _classify(
                channel["kind"],
                response.status,
                response.getheader("Retry-After"),
                response.read(_LIMIT + 1),
                receiver,
            )
    except ssl.SSLCertVerificationError:
        return _result("failed", "untrusted_certificate")
    except Exception:
        if not started:
            return _result("retry", "connect_failed", 30)
        return _result("unknown", "delivery_unconfirmed")
    finally:
        with suppress(Exception):
            connection.close()
