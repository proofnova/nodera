"""Human-readable digests, explicit destinations and a restartable fan-out queue."""

import json
import os
import re
import sqlite3
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from . import briefs, channels, messenger
from .inbox import ID, NAME, Inbox, digest, envelope

COMMANDS = ("channels", "brief", "share", "inbox", "dispatch", "mcp", "serve")
ALLOWED = {"automatic", "language", "channels", "inbox", "namespace", "store", "url"}
DEFAULT_INBOX = Path("runs/inbox")


def _public_url(value):
    try:
        parts = urlsplit(value)
        if (
            not isinstance(value, str)
            or not value.isascii()
            or len(value) > 500
            or parts.scheme != "https"
            or not parts.hostname
            or parts.username is not None
            or parts.query
            or parts.port == 0
            or re.search(r'[\s<>\\`"\x00-\x1f\x7f]', value)
        ):
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise ValueError(
            "expected a public HTTPS link without user information or query parameters"
        ) from None
    return value


def settings(path=None):
    config = {}
    if path:
        path = Path(path)
        try:
            if path.stat().st_size > 65536:
                raise ValueError
            config = tomllib.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            raise ValueError("cannot read sharing settings as TOML") from None
    if set(config) - ALLOWED or type(config.get("automatic", False)) is not bool:
        raise ValueError("unknown sharing setting or invalid automatic flag")
    if config.get("language", "ko") not in ("ko", "en") or config.get("store", "sqlite") not in (
        "sqlite",
        "postgres",
    ):
        raise ValueError("invalid language or inbox store")
    if "inbox" in config:
        if not isinstance(config["inbox"], str) or not config["inbox"].strip():
            raise ValueError("inbox must be a directory path")
        config["inbox"] = path.absolute().parent / config["inbox"]
    if "url" in config:
        _public_url(config["url"])
    if not isinstance(config.get("namespace", "default"), str) or not NAME.fullmatch(
        config.get("namespace", "default")
    ):
        raise ValueError("invalid inbox namespace")
    targets = config.get("channels", [])
    if not isinstance(targets, list) or len(targets) > 64:
        raise ValueError("expected up to 64 [[channels]] entries")
    result = {}
    for target in targets:
        if not isinstance(target, dict) or type(target.get("enabled", True)) is not bool:
            raise ValueError("invalid channel")
        target = target.copy()
        if not target.pop("enabled", True):
            continue
        channels.validate(target)
        if target["name"] in result:
            raise ValueError("each channel needs its own name")
        result[target["name"]] = target
    config["channels"] = result
    return config


def _binding(channel):
    # Bind every destination field, including new provider-specific IDs. Ordinary
    # signing keys and bearer tokens may rotate unless they also select an account.
    ignored = {"secret_env"}
    if channel["kind"] not in {"kakao_memo", "zoom", "gotify", "pushbullet"}:
        ignored.add("token_env")
    values = {k: os.environ.get(v) for k, v in channel.items() if k.endswith("_env") and k not in ignored}
    return digest([channel, values])


def _deliver(box, plan, job, *, manual=False, allow_duplicate=False):
    key, name = job
    target = plan[name]
    token, status = box.claim(
        key,
        name,
        _binding(target),
        manual=manual or target["kind"] == "kakao_friend",
        allow_duplicate=allow_duplicate,
    )
    if token is None:
        return key, name, status, "unchanged"
    event = box.get_event(key)
    try:
        result = channels.send(target, event)
    except Exception:
        result = dict(status="unknown", code="unconfirmed", retry_after=0)
    status = box.finish(key, name, token, **result)
    return key, name, status, result["code"]


def deliver(box, plan, jobs, *, manual=False, allow_duplicate=False):
    """No transaction is held during HTTPS. Each recipient has its own lease."""

    def one(job):
        return _deliver(box, plan, job, manual=manual, allow_duplicate=allow_duplicate)

    success = True
    with ThreadPoolExecutor(max_workers=4) as workers:
        for key, name, status, code in workers.map(one, jobs):
            print(f"{key}  {name}  {status}  {code}", flush=True)
            if status != "sent":
                success = False
    return 0 if success else 3


def publish(box, data, config, *, mode="preview", automatic=False):
    if mode not in ("preview", "send", "queue"):
        raise ValueError("invalid publishing mode")
    if config.get("url"):
        data = dict(data, url=_public_url(config["url"]))
    plan = config["channels"]
    if mode != "preview" and not plan:
        raise ValueError("configure at least one enabled channel for external delivery")
    if mode == "preview":
        event = box.publish(data)
        print(f"{event['id']}  {data['title']}")
        if plan:
            print("preview  " + ", ".join(plan))
        return 0
    candidate = envelope(data)
    destinations = {}
    errors = {}
    for name, target in plan.items():
        if (automatic or mode == "queue") and target["kind"] == "kakao_friend":
            print(f"{name}  skipped  requires_manual_recipient", file=sys.stderr)
            continue
        error = channels.preflight(target, candidate)
        if error:
            errors[name] = error
        else:
            destinations[name] = _binding(target)
    event = box.publish(data, destinations.items())
    key = event["id"]
    print(f"{key}  {data['title']}")
    for name, error in errors.items():
        print(f"{key}  {name}  failed  {error}", file=sys.stderr)
    if not destinations:
        return 3
    rc = 3 if errors else 0
    if mode == "send":
        return max(rc, deliver(box, plan, [(key, name) for name in destinations]))
    for name, status in sorted(box.delivery_states(key, destinations).items()):
        print(f"{key}  {name}  {status}")
        if status not in ("queued", "retry", "sending", "sent"):
            rc = 3
    return rc


def _open(config, args=None):
    return Inbox(
        getattr(args, "inbox", None) or config.get("inbox", DEFAULT_INBOX),
        backend=getattr(args, "store", None) or config.get("store", "sqlite"),
        namespace=getattr(args, "namespace", None) or config.get("namespace", "default"),
    )


def _page(box):
    target = messenger.snapshot(box)
    print(target)


def _markdown(data):
    labels = (
        ("근거", "사람에게 어떤 도움이 되나요?", "해석할 때 주의할 점", "다음에 해 볼 일", "세부 기록")
        if data["language"] == "ko"
        else ("Evidence", "Practical use", "Limits", "What to try next", "Details")
    )
    lines = [
        "# " + data["title"],
        "",
        data["summary"],
        "",
        "## " + labels[0],
        "",
        *("- " + x for x in data["evidence"]),
    ]
    for title, key in zip(labels[1:4], ("impact", "caution", "next_step"), strict=True):
        lines.extend(["", "## " + title, "", data[key]])
    if data["details"]:
        lines.extend(["", "## " + labels[-1], ""])
        lines.extend(f"- **{d['title']}** — {d['text']}" for d in data["details"])
    return "\n".join(lines) + "\n"


def completed(directory, config_path=None):
    """Called only for finished top-level experiments. Child processes never fan out."""
    config_path = config_path or os.getenv("NODERA_SHARE_CONFIG")
    try:
        directory = Path(directory)
        reports = {language: briefs.explain(directory, language) for language in ("ko", "en")}
        with TemporaryDirectory(dir=directory, prefix=".brief-") as folder:
            for language, data in reports.items():
                name = f"brief.{language}.md"
                file = Path(folder) / name
                file.write_text(_markdown(data), encoding="utf-8")
                file.replace(directory / name)
        if not config_path:
            return 0
        config = settings(config_path)
        with _open(config) as box:
            mode = "send" if config.get("automatic") and config["channels"] else "preview"
            rc = publish(box, reports[config.get("language", "ko")], config, mode=mode, automatic=True)
            _page(box)
            return rc
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        print(
            f"Simulation saved. Briefing failed ({type(exc).__name__}). Use nodera share to retry.",
            file=sys.stderr,
        )
        # An unsupported large aggregate should not invalidate a successful simulation.
        return 3 if config_path else 0


def arguments(commands):
    catalog = commands.add_parser("channels", help="list built-in channel types and their settings")
    catalog.add_argument("--format", choices=("text", "json"), default="text")
    brief = commands.add_parser("brief", help="explain an aggregate locally without sending")
    brief.add_argument("source", type=Path)
    brief.add_argument("--lang", choices=("ko", "en"), default="ko")
    brief.add_argument("--format", choices=("text", "json", "md"), default="text")
    share = commands.add_parser("share", help="save to the local messenger and optionally send or queue")
    share.add_argument("sources", type=Path, nargs="+")
    share.add_argument("--lang", choices=("ko", "en"))
    share.add_argument(
        "--url", type=_public_url, help="public HTTPS link without credentials or query parameters"
    )
    share.add_argument(
        "--channel",
        metavar="NAME",
        action="append",
        help="only include this enabled destination (repeatable)",
    )
    group = share.add_mutually_exclusive_group()
    group.add_argument(
        "--check",
        action="store_true",
        help="validate each payload locally without saving or contacting a service",
    )
    group.add_argument("--send", action="store_true", help="send to the named, configured destinations now")
    group.add_argument("--queue", action="store_true", help="queue external deliveries for dispatch")
    dispatch = commands.add_parser(
        "dispatch", help="deliver pending messages, skipping acknowledged recipients"
    )
    dispatch.add_argument("--follow", action="store_true", help="keep checking for queued or due deliveries")
    dispatch.add_argument("--event", metavar="ID", help="manually retry one failed delivery with --channel")
    dispatch.add_argument("--channel", metavar="NAME")
    dispatch.add_argument(
        "--allow-duplicate", action="store_true", help="re-attempt an unconfirmed single delivery"
    )
    inbox = commands.add_parser(
        "inbox", help="read public events, inspect receipts or refresh the offline page"
    )
    inbox.add_argument("--format", choices=("text", "jsonl", "html", "receipts"), default="text")
    inbox.add_argument("--limit", type=int, default=20)
    inbox.add_argument("--before", metavar="ID")
    mcp = commands.add_parser("mcp", help="read-only Model Context Protocol server over stdio")
    serve = commands.add_parser("serve", help="serve the read-only loopback HTTP API")
    serve.add_argument("--port", type=int, default=8787)
    serve.add_argument("--token-env", default="NODERA_API_TOKEN")
    for command in (share, dispatch, inbox, mcp, serve):
        command.add_argument("--inbox", type=Path, help="inbox directory (default runs/inbox)")
        command.add_argument("--namespace", help="inbox name for this group (default default)")
        command.add_argument("--store", choices=("sqlite", "postgres"), help="inbox database")
        command.add_argument("--config", type=Path, required=command is dispatch, help="sharing TOML path")


def _dispatch(box, config, args):
    plan = {name: c for name, c in config["channels"].items() if c["kind"] != "kakao_friend"}
    if not plan:
        raise ValueError("no dispatchable channels")
    if args.channel or args.event or args.allow_duplicate:
        if args.follow or args.channel not in plan or not args.event or not ID.fullmatch(args.event):
            raise ValueError("choose one --event ID and --channel NAME without --follow")
        return deliver(
            box, plan, [(args.event, args.channel)], manual=True, allow_duplicate=args.allow_duplicate
        )
    while True:
        after, rc = None, 0
        while jobs := box.due(list(plan), after=after):
            rc = max(rc, deliver(box, plan, jobs))
            if len(jobs) < 100:
                break
            after = jobs[-1]
        if not args.follow:
            return rc
        time.sleep(5)


def _check_reports(reports, config):
    if not config["channels"]:
        raise ValueError("enable at least one channel to check")
    rc = 0
    for report in reports:
        event = envelope(dict(report, url=config["url"]) if config.get("url") else report)
        print(f"{event['id']}  {report['title']}")
        for name, channel in config["channels"].items():
            problem = channels.preflight(channel, event)
            if problem:
                rc = 3
            print(f"{name}  {channel['kind']}  {problem or 'valid_locally'}")
    return rc


def main(args):
    if args.command == "channels":
        catalog = channels.catalog()
        if args.format == "json":
            print(json.dumps(catalog))
        else:
            print("TYPE  REQUIRED  [OPTIONAL]")
            for kind, fields in catalog.items():
                print(kind, *fields["required"], *(f"[{k}]" for k in fields["optional"]))
        return 0
    if args.command == "brief":
        data = briefs.explain(args.source, args.lang)
        if args.format == "json":
            print(json.dumps(data, ensure_ascii=False))
        elif args.format == "md":
            print(_markdown(data), end="")
        else:
            print(data["text"])
        return 0
    config = settings(args.config)
    if args.command == "share":
        if args.channel:
            plan = config["channels"]
            if set(args.channel) - plan.keys():
                raise ValueError("choose enabled channel names from your configuration")
            config["channels"] = {name: plan[name] for name in args.channel}
        if args.url:
            config["url"] = args.url
        language = args.lang or config.get("language", "ko")
        # Validate the complete batch before delivery. --check never opens an inbox.
        reports = [briefs.explain(source, language) for source in args.sources]
        if args.check:
            return _check_reports(reports, config)
    with _open(config, args) as box:
        if args.command == "inbox":
            if not 1 <= args.limit <= 100:
                raise ValueError("choose a limit from 1 to 100")
            if args.format == "html":
                _page(box)
            elif args.format == "receipts":
                for receipt in box.receipts(limit=args.limit):
                    print(json.dumps(receipt, ensure_ascii=False))
            else:
                for event in box.list_events(limit=args.limit, before=args.before):
                    print(
                        json.dumps(event, ensure_ascii=False)
                        if args.format == "jsonl"
                        else f"{event['time']}  {event['id']}\n{event['data']['text']}\n"
                    )
            return 0
        if args.command == "dispatch":
            return _dispatch(box, config, args)
        if args.command == "share":
            mode = "send" if args.send else "queue" if args.queue else "preview"
            rc = 0
            for data in reports:
                rc = max(rc, publish(box, data, config, mode=mode))
            _page(box)
            return rc
        from . import gateway

        if args.command == "mcp":
            return gateway.mcp(box)
        return gateway.serve(box, port=args.port, token_env=args.token_env)
