"""Single-recipient Meta replies, LINE pushes and Viber chatbot notifications."""

import json
import re
import time
from uuid import NAMESPACE_URL, uuid5

from .channel_common import _conversation, _env, _json, _message, _require, _result

FIELDS = {
    "whatsapp": ({"token_env", "account_id_env", "conversation_env", "version"}, set()),
    "messenger": ({"token_env", "account_id_env", "conversation_env", "version"}, set()),
    "line": ({"token_env", "recipient_env"}, set()),
    "viber": ({"token_env", "recipient_env"}, set()),
}

_DAY = 86_400_000
_ID = r"[1-9][0-9]{0,31}"
_WAMID = r"wamid\.[A-Za-z0-9_+/=-]{1,512}"


def _unique(pairs):
    data = dict(pairs)
    _require(len(pairs) == len(data), "ambiguous_context")
    return data


def _window(stamp, days):
    _require(type(stamp) is int and 0 <= time.time() * 1000 - stamp < days * _DAY, "outside_reply_window")
    return stamp + days * _DAY


def _whatsapp(channel, record, text):
    """Reply only to the requester in one inbound Cloud API messages webhook value."""
    account = _env(channel, "account_id_env")
    messages = record.get("messages")
    _require(
        re.fullmatch(_ID, account)
        and record["metadata"]["phone_number_id"] == account
        and record.get("messaging_product") == "whatsapp"
        and isinstance(messages, list)
        and len(messages) == 1
        and not record.get("statuses"),
        "invalid_conversation",
    )
    message = messages[0]
    _require(
        message.get("type") in ("text", "button", "interactive")
        and not message.get("errors")
        and not message.get("is_echo")
        and re.fullmatch(_WAMID, message["id"])
        and re.fullmatch(r"[0-9]{1,12}", message["timestamp"]),
        "invalid_conversation",
    )
    expires = _window(int(message["timestamp"]) * 1000, 1)
    body = dict(
        messaging_product="whatsapp",
        recipient_type="individual",
        context={"message_id": message["id"]},
        type="text",
        text={"body": text, "preview_url": False},
    )
    # Accounts with usernames may not disclose phone numbers. Never substitute a
    # caller-supplied number for a business-scoped ID provided by the webhook.
    if "from_user_id" in message:
        receiver = message["from_user_id"]
        _require(re.fullmatch(r"[A-Z]{2}\.[A-Za-z0-9]{1,128}", receiver), "invalid_recipient")
        body["recipient"] = receiver
    else:
        receiver = message["from"]
        _require(re.fullmatch(r"[1-9][0-9]{0,14}", receiver), "invalid_recipient")
        body["to"] = receiver
    return account, receiver, expires, body


def _line(record, event_id, headers, text):
    target = record["id"]
    channel_id = record["channel_id"]
    _require(
        re.fullmatch(r"[UCR][0-9a-f]{32}", target) and re.fullmatch(_ID, channel_id), "invalid_recipient"
    )
    expires = None
    if target.startswith("U"):
        if record.get("friend") is not True:
            expires = _window(record.get("last_direct_message_ms"), 7)
    else:
        _require(record.get("member") is True, "not_a_member")
    # LINE de-duplicates this key for 24 hours. Include both endpoints, never a token.
    key = f"https://api.line.me/v2/bot/message/push/{channel_id}/{target}/{event_id}"
    headers["X-Line-Retry-Key"] = str(uuid5(NAMESPACE_URL, key))
    return target, expires, dict(to=target, messages=[dict(type="text", text=text)])


def prepare(channel, event):
    """The caller authenticates inbound webhooks and records consent before invoking NODERA."""
    kind = channel["kind"]
    token = _env(channel, "token_env")
    _require(re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token), "invalid_token")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if kind == "viber":
        headers["X-Viber-Auth-Token"] = token
    else:
        headers["Authorization"] = "Bearer " + token
    graph = kind in ("whatsapp", "messenger")
    record = json.loads(
        _env(channel, "conversation_env" if graph else "recipient_env"), object_pairs_hook=_unique
    )
    _require(isinstance(record, dict) and record.get("opt_in") is True, "consent_required")
    data = event["data"]
    limit = {"whatsapp": 4096, "messenger": 2000, "line": 5000, "viber": 7000}[kind]
    text = _message(data["text"], data.get("url"), limit)
    expires = None
    if graph:
        _require(record.get("requested_event_id") == event["id"], "reply_not_requested")
        if kind == "whatsapp":
            account, receiver, expires, body = _whatsapp(channel, record, text)
        else:
            account, receiver, expires = _conversation(channel, record)
            body = dict(recipient={"id": receiver}, messaging_type="RESPONSE", message={"text": text})
        endpoint = f"https://graph.facebook.com/{channel['version']}/{account}/messages"
    elif kind == "line":
        endpoint = "https://api.line.me/v2/bot/message/push"
        receiver, expires, body = _line(record, event["id"], headers, text)
    else:
        endpoint = "https://chatapi.viber.com/pa/send_message"
        receiver = record["id"]
        _require(record.get("subscribed") is True, "subscription_required")
        _require(re.fullmatch(r"[A-Za-z0-9_+/=-]{1,256}", receiver), "invalid_recipient")
        body = dict(receiver=receiver, sender={"name": "NODERA"}, type="text", text=text)
    return "POST", endpoint, headers, _json(body), receiver, expires


def _single(items):
    if isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict):
        return items[0]
    return {}


def classify(kind, status, answer, raw, receiver):
    """An API acknowledgement means accepted, not necessarily delivered or read."""
    if "error" in answer:
        return None
    if kind == "whatsapp":
        contact = _single(answer.get("contacts"))
        message = _single(answer.get("messages"))
        # Meta echoes the phone as input. Its normalized wa_id can legitimately differ.
        recipient = contact.get("user_id") if "." in receiver else contact.get("wa_id")
        ok = (
            answer.get("messaging_product") == "whatsapp"
            and contact.get("input") == receiver
            and isinstance(recipient, str)
            and (recipient == receiver if "." in receiver else re.fullmatch(_ID, recipient))
            and message.get("message_status", "accepted") == "accepted"
            and isinstance(message.get("id"), str)
            and re.fullmatch(_WAMID, message["id"])
        )
    elif kind == "messenger":
        ok = (
            answer.get("recipient_id") == receiver
            and isinstance(answer.get("message_id"), str)
            and answer["message_id"].strip()
        )
    elif kind == "line":
        message_id = _single(answer.get("sentMessages")).get("id")
        ok = status in (200, 409) and isinstance(message_id, str) and message_id.strip()
    else:
        code = answer.get("status")
        if type(code) is not int:
            return None
        if code == 12:
            return _result("retry", "rate_limited", 60)
        if code:
            return _result("failed", "not_subscribed" if code == 6 else "provider_rejected")
        token = answer.get("message_token")
        ok = type(token) is int and token > 0 and answer.get("status_message", "ok") == "ok"
    return _result("sent", "accepted") if ok else None
