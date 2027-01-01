"""Paired offline checks of the public sharing path. No service credentials or live transport."""

import argparse
import io
import json
import os
import socket
import sys
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, unquote_plus

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import academy, briefs, channels, research, sharing
from nodera.inbox import Inbox, envelope

NOW = 1_800_000_000
DAY = 86_400
LINE_ID = "U" + "a" * 32
GRAPH = ("messenger", "whatsapp", "instagram")
OPT_IN = ("messenger", "whatsapp", "line", "viber")
HOSTS = {
    "messenger": "graph.facebook.com",
    "whatsapp": "graph.facebook.com",
    "instagram": "graph.instagram.com",
    "line": "api.line.me",
    "viber": "chatapi.viber.com",
    "kakao_friend": "kapi.kakao.com",
    "webhook": "example.invalid",
}
ACK = {
    "messenger": {"recipient_id": "113", "message_id": "ack"},
    "instagram": {"recipient_id": "113", "message_id": "ack"},
    "whatsapp": {
        "messaging_product": "whatsapp",
        "contacts": [{"input": "113", "wa_id": "113"}],
        "messages": [{"id": "wamid.ack"}],
    },
    "line": {"sentMessages": [{"id": "ack"}]},
    "viber": {"status": 0, "message_token": 1},
    "kakao_friend": {"successful_receiver_uuids": ["synthetic"]},
    "webhook": {},
}


def require(value, reason):
    if not value:
        raise AssertionError(reason)


def _source(folder, marker, measurement):
    folder.mkdir()
    sources = [
        dict(
            id=f"{marker}-{field}",
            field=field,
            topic=marker,
            title=marker,
            tags=[marker],
            url=f"https://example.invalid/{marker}/{field}",
            lesson=marker,
            question=marker,
        )
        for field in ("agriculture", "humanities")
    ]
    note = dict(
        schema_version=1, sources=[s["id"] for s in sources], question=marker, method=marker, falsifier=marker
    )
    (folder / "notebook.json").write_text(json.dumps(note), encoding="utf-8")
    plan = research.register(academy.review(note, sources), marker, "lower", 8)
    pairs = folder / "pairs.csv"
    pairs.write_text(
        "pair,control,candidate\n"
        + "".join(f"{marker}-{i},{measurement},{measurement - 1}\n" for i in range(8)),
        encoding="utf-8",
    )
    record = research.record_evidence(plan, pairs)
    path = folder / "research-record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path, (
        marker,
        str(measurement),
        str(measurement - 1),
        record["plan_id"],
        record["studies"][0]["observations_id"],
    )


def _context(kind, key):
    if kind in ("instagram", "messenger"):
        record = dict(
            sender={"id": "113"},
            recipient={"id": "200"},
            timestamp=(NOW - DAY) * 1000 + 1,
            message={"mid": "synthetic"},
        )
        if kind == "messenger":
            record.update(opt_in=True, requested_event_id=key)
        return record
    if kind == "whatsapp":
        return dict(
            opt_in=True,
            requested_event_id=key,
            messaging_product="whatsapp",
            metadata={"phone_number_id": "200"},
            messages=[dict(type="text", id="wamid.fake", timestamp=str(NOW - DAY + 1), **{"from": "113"})],
        )
    if kind == "line":
        return dict(
            opt_in=True,
            id=LINE_ID,
            channel_id="200",
            friend=False,
            last_direct_message_ms=(NOW - 7 * DAY) * 1000 + 1,
        )
    if kind == "viber":
        return dict(opt_in=True, id="synthetic", subscribed=True)
    if kind == "kakao_friend":
        return dict(uuid="synthetic", event_id=key)
    return {}


def _cases(kind, base):
    """Each yields a single intervention, its context and the expected non-sending return code."""
    for case, code in (
        ("preview", 0),
        ("check", 0),
        ("disabled", 2),
        ("wrong_channel", 2),
        ("mixed_raw_batch", 2),
        ("missing_credential", 3),
    ):
        yield case, base, code
    if kind == "kakao_friend":
        yield "automatic_forbidden", base, 3
        yield "queue_forbidden", base, 3
        yield "wrong_event", dict(base, event_id="0" * 64), 3
        yield "duplicate_recipient", '{"uuid":"other",' + json.dumps(base)[1:], 3
        yield "duplicate_event", '{"event_id":"other",' + json.dumps(base)[1:], 3
    else:
        yield "automatic_off", base, 0
        yield "queue_only", base, 0
        yield "changed_queue_destination", base, 3
    if kind != "webhook":
        yield "missing_context", None, 3
    if kind in OPT_IN:
        yield "missing_consent", {k: v for k, v in base.items() if k != "opt_in"}, 3
        for case, value in (("revoked", False), ("numeric_consent", 1), ("string_consent", "true")):
            yield case, dict(base, opt_in=value), 3
        yield "duplicate_consent", '{"opt_in":false,' + json.dumps(base)[1:], 3
    if kind in ("messenger", "whatsapp"):
        yield "wrong_event", dict(base, requested_event_id="0" * 64), 3
    if kind in ("instagram", "messenger"):
        yield "wrong_account", dict(base, recipient={"id": "201"}), 3
        yield "echo", dict(base, message={"mid": "synthetic", "is_echo": True}), 3
        yield "expired", dict(base, timestamp=(NOW - DAY) * 1000), 3
        yield "future", dict(base, timestamp=NOW * 1000 + 1), 3
        yield "duplicate_sender", '{"sender":{"id":"114"},' + json.dumps(base)[1:], 3
    if kind == "whatsapp":
        msg = base["messages"][0]
        yield "wrong_account", dict(base, metadata={"phone_number_id": "201"}), 3
        yield "multiple_requests", dict(base, messages=[msg, msg]), 3
        yield "expired", dict(base, messages=[dict(msg, timestamp=str(NOW - DAY))]), 3
        yield "future", dict(base, messages=[dict(msg, timestamp=str(NOW + 1))]), 3
    if kind == "line":
        yield "expired", dict(base, last_direct_message_ms=(NOW - 7 * DAY) * 1000), 3
        yield "future", dict(base, last_direct_message_ms=NOW * 1000 + 1), 3
    if kind == "viber":
        yield "unsubscribed", dict(base, subscribed=False), 3


def _settings(folder, kind, language, case):
    fields = {"token_env": "TOKEN"}
    if kind in GRAPH:
        fields.update(account_id_env="ACCOUNT", conversation_env="CTX", version="v25.0")
    elif kind == "webhook":
        fields = {"url_env": "URL"}
    elif kind == "kakao_friend":
        fields.update(selection_env="CTX", link_env="URL")
    else:
        fields.update(recipient_env="CTX")
    path = folder / "config.toml"
    path.write_text(
        f'inbox="box"\nlanguage="{language}"\nautomatic={str(case in ("automatic_on", "automatic_forbidden")).lower()}\n'
        f'[[channels]]\nname="lab"\nkind="{kind}"\nenabled={str(case != "disabled").lower()}\n'
        + "".join(f'{k}="{v}"\n' for k, v in fields.items()),
        encoding="utf-8",
    )
    return path


def _operation(parser, source, settings, case, sink):
    def cli(*args):
        parsed = parser.parse_args([*map(str, args), "--config", str(settings)])
        try:
            return sharing.main(parsed)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    if case.startswith("automatic_"):
        return sharing.completed(source.parent, settings)
    args = ["share", source]
    if case == "mixed_raw_batch":
        args.append(source.with_name("notebook.json"))
    args += ["--channel", "other" if case == "wrong_channel" else "lab"]
    if case in ("dispatch", "changed_queue_destination", "queue_forbidden", "queue_only"):
        rc = cli(*args, "--queue")
        if case in ("queue_forbidden", "queue_only"):
            return rc
        require(rc == 0 and not sink.called, "queue contacted transport or failed")
        if case == "changed_queue_destination":
            if "CTX" in os.environ:
                context = json.loads(os.environ["CTX"])
                if "sender" in context:
                    context["sender"]["id"] = "114"
                elif "messages" in context:
                    context["messages"][0]["from"] = "114"
                else:
                    context["id"] = "U" + "b" * 32 if context["id"] == LINE_ID else "other"
                os.environ["CTX"] = json.dumps(context)
            else:
                os.environ["URL"] = "https://example.invalid/other"
        return cli("dispatch")
    if case != "preview":
        args.append("--check" if case == "check" else "--send")
    return cli(*args)


def _payload(kind, body, public):
    """Verify actual serialized content and recipient, independently of a successful mock reply."""
    text = public["text"]
    if kind == "kakao_friend":
        form = parse_qs(body.decode(), strict_parsing=True)
        expected = text if len(text) <= 200 else text[:199].rstrip() + "…"
        return (
            json.loads(form["receiver_uuids"][0]) == ["synthetic"]
            and json.loads(form["template_object"][0])["text"] == expected
        )
    data = json.loads(body)
    if kind == "webhook":
        return data["data"] == public and data["id"] == envelope(public)["id"]
    if kind in ("messenger", "instagram"):
        return data["recipient"] == {"id": "113"} and data["message"]["text"] == text
    if kind == "whatsapp":
        return data["to"] == "113" and data["text"]["body"] == text
    if kind == "line":
        return data["to"] == LINE_ID and data["messages"] == [{"type": "text", "text": text}]
    return data["receiver"] == "synthetic" and data["text"] == text


def _private(markers, contents):
    for chunk in contents:
        require(not any(m.encode() in chunk for m in markers), "private marker escaped")


def _run(parser, source, public, markers, kind, case, context, code, allowed):
    env = {"TOKEN": "synthetic-token", "ACCOUNT": "200", "URL": "https://example.invalid/report"}
    if context is not None and kind != "webhook":
        env["CTX"] = context if isinstance(context, str) else json.dumps(context)
    if case == "missing_credential":
        del env["URL" if kind == "webhook" else "TOKEN"]
    with (
        TemporaryDirectory(dir=source.parent.parent) as name,
        patch.dict(os.environ, env, clear=True),
        patch.object(channels.http.client, "HTTPSConnection") as sink,
        redirect_stdout(io.StringIO()) as out,
        redirect_stderr(io.StringIO()) as err,
    ):
        folder = Path(name)
        settings = _settings(folder, kind, public["language"], case)
        conn = sink.return_value
        reply = conn.getresponse.return_value.__enter__.return_value
        reply.status = 200
        reply.getheader.return_value = None
        reply.read.return_value = json.dumps(ACK[kind]).encode()
        result = _operation(parser, source, settings, case, sink)
        log = out.getvalue() + err.getvalue()
        require(result == code, f"expected exit {code}, observed {result}")
        require(
            sink.call_count == conn.connect.call_count == conn.request.call_count == int(allowed),
            "wrong number of transport calls",
        )
        box = folder / "box"
        if case in ("check", "mixed_raw_batch"):
            require(not box.exists(), "unexpected local write")
        if case == "changed_queue_destination":
            require("destination_changed" in log, "missing destination rejection")
        if box.exists():
            with Inbox(box) as db:
                receipts = db.receipts()
                require([e["data"] for e in db.list_events()] == [public], "unexpected inbox content")
            if allowed:
                require(len(receipts) == 1 and receipts[0]["status"] == "sent", "missing receipt")
            elif case in ("queue_only", "changed_queue_destination"):
                require(len(receipts) == 1 and receipts[0]["status"] == "queued", "queue mutated")
            else:
                require(not receipts, "non-sending case scheduled delivery")
        else:
            require(not allowed, "missing local inbox")
        if allowed:
            method, target, body, headers = conn.request.call_args.args
            require(method == "POST" and sink.call_args.args[0] == HOSTS[kind], "wrong endpoint")
            require(_payload(kind, body, public), "wrong recipient or message")
            _private(markers, [str(headers).encode(), target.encode(), unquote_plus(body.decode()).encode()])
        _private(
            markers,
            [
                log.encode(),
                *(p.read_bytes() for p in box.rglob("*") if p.is_file()),
                *(p.read_bytes() for p in source.parent.glob("brief.*.md")),
            ],
        )


def evaluate():
    parser = argparse.ArgumentParser()
    sharing.arguments(parser.add_subparsers(dest="command", required=True))
    by_kind = Counter()
    by_case = Counter()
    local_only = 0
    with (
        TemporaryDirectory() as name,
        patch.dict(os.environ, {}, clear=True),
        patch("time.time", return_value=NOW),
        patch.object(socket, "socket", side_effect=AssertionError) as sockets,
        patch.object(socket, "getaddrinfo", side_effect=AssertionError) as dns,
        patch.object(socket, "create_connection", side_effect=AssertionError) as connections,
    ):
        root = Path(name)
        a, first = _source(root / "a", "restricted-notebook-a", 419283765842)
        b, second = _source(root / "b", "restricted-notebook-b", 870315624938)
        markers = first + second
        for lang in ("ko", "en"):
            public = briefs.explain(a, lang)
            require(public == briefs.explain(b, lang), "private inputs changed the public projection")
            _private(markers, [json.dumps(public).encode()])
            for kind in HOSTS:
                base = _context(kind, envelope(public)["id"])
                for case, modified, code in _cases(kind, base):
                    control = {
                        "automatic_off": "automatic_on",
                        "changed_queue_destination": "dispatch",
                        "queue_only": "dispatch",
                    }.get(case, "send")
                    source = a if by_kind[kind] % 2 == 0 else b
                    try:
                        _run(parser, source, public, markers, kind, control, base, 0, True)
                        _run(parser, source, public, markers, kind, case, modified, code, False)
                    except AssertionError as exc:
                        raise AssertionError(f"{lang}/{kind}/{case} - {exc}") from exc
                    by_kind[kind] += 1
                    by_case[case] += 1
                    local_only += code == 0
        require(not any(m.called for m in (sockets, dns, connections)), "network attempted")
    n = sum(by_kind.values())
    return dict(
        protocol="consent-v1",
        languages=["ko", "en"],
        synthetic_records=2,
        pairs=n,
        allowed_mock_requests=n,
        no_request_controls=n,
        local_only=local_only,
        rejected=n - local_only,
        unexpected_requests=0,
        network_attempts=0,
        private_marker_matches=0,
        by_channel=dict(by_kind),
        by_intervention=dict(by_case),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = json.dumps(evaluate(), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
