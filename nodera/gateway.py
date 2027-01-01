"""Read-only projections of the published inbox over MCP stdio and local HTTP."""

import hmac
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl

from . import __version__
from .batch import _number, _unique

MCP_VERSION = "2025-06-18"
URI = "nodera://briefs/"
HOST = "127.0.0.1"
MAX_LINE = 65536
ID = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
LIMIT = {"type": "integer", "minimum": 1, "maximum": 50, "default": 20}
PAGE = {"limit": LIMIT, "before": ID}
JSON = "application/json"
EVENT = "application/cloudevents+json"
BATCH = "application/cloudevents-batch+json"
ATOM = "application/atom+xml"
SSE = "text/event-stream"
SUMMARY = ("title", "summary", "kind", "language")
BODY = (*SUMMARY, "impact", "caution", "next_step", "text")
ENVELOPE = ("specversion", "source", "id", "type", "time", "datacontenttype")


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(ID["pattern"], value):
        raise ValueError("invalid brief ID")
    return value


def _public(event):
    """Only the documented public shape can cross either transport."""
    data = event["data"]
    if (
        event.keys() != {*ENVELOPE, "data"}
        or not all(isinstance(event[k], str) for k in ENVELOPE)
        or data.keys() - {*BODY, "evidence", "details", "url"}
        or not all(isinstance(data[k], str) for k in BODY)
        or not isinstance(data["evidence"], list)
        or not all(isinstance(item, str) for item in data["evidence"])
        or not isinstance(data["details"], list)
        or not all(
            item.keys() == {"title", "text"} and all(isinstance(s, str) for s in item.values())
            for item in data["details"]
        )
        or ("url" in data and not data["url"].startswith("https://"))
    ):
        raise RuntimeError("invalid public brief")
    _id(event["id"])
    return event


def _page(inbox, args):
    limit = args.get("limit", 20)
    if args.keys() - PAGE.keys() or type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("invalid page")
    before = _id(args["before"]) if "before" in args else None
    events = inbox.list_events(limit=limit + 1, before=before)
    cursor = events[limit - 1]["id"] if len(events) > limit else None
    return [_public(event) for event in events[:limit]], cursor


def _brief(event):
    return dict(_public(event)["data"], id=event["id"], time=event["time"])


def _list(events, cursor):
    items = [dict(id=e["id"], time=e["time"], **{k: e["data"][k] for k in SUMMARY}) for e in events]
    return dict(items=items, next_before=cursor)


def _tool(name, description, properties, required):
    return dict(
        name=name,
        description=description,
        inputSchema=dict(type="object", properties=properties, required=required, additionalProperties=False),
        annotations=dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
    )


TOOLS = [
    _tool(
        "list_studies",
        "Read bundled study outcomes including failed criteria, limitations and follow-up questions.",
        {},
        [],
    ),
    _tool(
        "search_research",
        "Find curated public source records. Lessons are interpretations and questions are untested.",
        {"query": {"type": "string", "maxLength": 300}},
        ["query"],
    ),
    _tool(
        "connect_research",
        "Find sources from other disciplines with shared tags. No network access.",
        {"id": {"type": "string", "maxLength": 60}},
        ["id"],
    ),
    _tool(
        "list_briefs", "List published NODERA summaries, newest first. Pass next_before as before.", PAGE, []
    ),
    _tool(
        "get_brief",
        "Read a published NODERA brief by its ID, including evidence and caveats.",
        {"id": ID},
        ["id"],
    ),
]


class _RPCError(Exception):
    pass


class _MCP:
    def __init__(self, inbox):
        self.inbox = inbox
        self.phase = "new"
        self.window = self.calls = 0

    def _call(self, params):
        args = params.get("arguments", {})
        if not isinstance(args, dict):
            raise ValueError
        now = int(time.monotonic())
        if now != self.window:
            self.window, self.calls = now, 0
        self.calls += 1
        if self.calls > 60:
            raise _RPCError(-32000, "Tool request limit reached. Retry shortly.")
        if params.get("name") == "list_studies" and not args:
            from . import academy

            result = academy.findings()
        elif params.get("name") in ("search_research", "connect_research"):
            from . import academy

            catalog = academy.catalog()
            if params["name"] == "search_research" and set(args) == {"query"}:
                items = academy.search(catalog, args["query"])
            elif params["name"] == "connect_research" and set(args) == {"id"}:
                items = academy.connect(catalog, args["id"])
            else:
                raise ValueError
            result = dict(items=items, scope="bundled references only")
        elif params.get("name") == "list_briefs":
            result = _list(*_page(self.inbox, args))
        elif params.get("name") == "get_brief" and set(args) == {"id"}:
            event = self.inbox.get_event(_id(args["id"]))
            if event is None:
                return dict(isError=True, content=[dict(type="text", text="Brief not found")])
            result = _brief(event)
        else:
            raise ValueError
        return dict(isError=False, content=[dict(type="text", text=_json(result))], structuredContent=result)

    def request(self, method, params):
        if method == "ping":
            return {}
        if method == "initialize" and self.phase == "new":
            client = params.get("clientInfo")
            if (
                not isinstance(params.get("protocolVersion"), str)
                or not isinstance(params.get("capabilities"), dict)
                or not isinstance(client, dict)
                or not all(isinstance(client.get(k), str) for k in ("name", "version"))
            ):
                raise ValueError
            self.phase = "negotiated"
            return dict(
                protocolVersion=MCP_VERSION,
                capabilities=dict(tools={}, resources={}),
                serverInfo=dict(name="nodera-inbox", version=__version__),
            )
        if self.phase != "ready":
            raise _RPCError(-32000, "Initialize the session first")
        if method == "tools/list":
            return dict(tools=TOOLS)
        if method == "tools/call":
            return self._call(params)
        if method == "resources/templates/list":
            return dict(
                resourceTemplates=[dict(uriTemplate=URI + "{id}", name="NODERA brief", mimeType=JSON)]
            )
        if method == "resources/list":
            args = {"before": params["cursor"]} if "cursor" in params else {}
            events, cursor = _page(self.inbox, args)
            resources = [dict(uri=URI + e["id"], name=e["data"]["title"], mimeType=JSON) for e in events]
            return dict(resources=resources, **({"nextCursor": cursor} if cursor else {}))
        if method == "resources/read":
            uri = params.get("uri")
            if not isinstance(uri, str) or not uri.startswith(URI):
                raise ValueError
            event = self.inbox.get_event(_id(uri[len(URI) :]))
            if event is None:
                raise _RPCError(-32002, "Resource not found")
            return dict(contents=[dict(uri=uri, mimeType=JSON, text=_json(_brief(event)))])
        raise _RPCError(-32601, "Method not found")

    def receive(self, line):
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            msg = json.loads(line.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_number)
        except (ValueError, RecursionError):
            return dict(reply, error=dict(code=-32700, message="Parse error"))
        try:
            if (
                not isinstance(msg, dict)
                or msg.get("jsonrpc") != "2.0"
                or not isinstance(msg.get("method"), str)
                or ("id" in msg and type(msg["id"]) not in (str, int))
            ):
                raise _RPCError(-32600, "Invalid request")
            method = msg["method"]
            params = msg.get("params", {})
            if "id" not in msg:
                if (
                    method == "notifications/initialized"
                    and self.phase == "negotiated"
                    and isinstance(params, dict)
                ):
                    self.phase = "ready"
                return None
            reply["id"] = msg["id"]
            if not isinstance(params, dict):
                raise ValueError
            reply["result"] = self.request(method, params)
        except _RPCError as error:
            reply["error"] = dict(code=error.args[0], message=error.args[1])
        except ValueError:
            reply["error"] = dict(code=-32602, message="Invalid parameters")
        except Exception:
            reply["error"] = dict(code=-32603, message="Inbox unavailable")
        return reply


def mcp(inbox):
    """Run one newline-delimited MCP session. stdout is exclusively JSON-RPC."""
    session = _MCP(inbox)
    source = sys.stdin.buffer
    try:
        while line := source.readline(MAX_LINE + 1):
            if len(line) > MAX_LINE:
                while line and not line.endswith(b"\n"):
                    line = source.readline(MAX_LINE + 1)
                line = b""
            reply = session.receive(line)
            if reply is not None:
                # ASCII JSON escapes also carry arbitrary client-supplied string IDs safely over UTF-8.
                sys.stdout.buffer.write(json.dumps(reply, allow_nan=False).encode() + b"\n")
                sys.stdout.buffer.flush()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    return 0


def _atom(events, url, following):
    feed = ET.Element("feed", xmlns="http://www.w3.org/2005/Atom")
    ET.SubElement(feed, "title").text = "NODERA"
    ET.SubElement(feed, "id").text = "urn:nodera:briefs"
    ET.SubElement(feed, "updated").text = events[0]["time"] if events else "1970-01-01T00:00:00Z"
    ET.SubElement(ET.SubElement(feed, "author"), "name").text = "NODERA"
    ET.SubElement(feed, "link", rel="self", href=url, type=ATOM)
    if following:
        ET.SubElement(feed, "link", rel="next", href=following, type=ATOM)
    for event in events:
        data = event["data"]
        entry = ET.SubElement(feed, "entry", {"xml:lang": data["language"]})
        ET.SubElement(entry, "id").text = "urn:nodera:brief:" + event["id"]
        ET.SubElement(entry, "updated").text = event["time"]
        ET.SubElement(entry, "title").text = data["title"]
        ET.SubElement(entry, "summary").text = data["summary"]
        ET.SubElement(entry, "content", type="text").text = data["text"]
        if data.get("url"):
            ET.SubElement(entry, "link", rel="alternate", href=data["url"])
    return ET.tostring(feed, encoding="utf-8", xml_declaration=True)


def _openapi(base):
    text = {"type": "string"}
    stamp = {"id": ID, "time": {"type": "string", "format": "date-time"}}

    def obj(fields):
        return {"type": "object", "required": [k for k in fields if k != "url"], "properties": fields}

    def array(item):
        return {"type": "array", "items": item}

    fields = dict.fromkeys(BODY, text)
    fields.update(
        evidence=array(text),
        details=array(obj({"title": text, "text": text})),
        url={"type": "string", "format": "uri"},
    )
    preview = obj({**stamp, **dict.fromkeys(SUMMARY, text)})
    page = obj({"items": array(preview), "next_before": {"type": ["string", "null"]}})
    event = obj({**dict.fromkeys(ENVELOPE, text), **stamp, "data": obj(fields)})
    paths = {}
    for path, operation, mime, schema in (
        ("/v1/briefs", "listBriefs", JSON, page),
        ("/v1/briefs/{id}", "getBrief", JSON, obj({**stamp, **fields})),
        ("/v1/events", "listEvents", BATCH, array(event)),
        ("/v1/events/{id}", "getEvent", EVENT, event),
        ("/feed.atom", "readAtom", ATOM, {"type": "string"}),
        ("/v1/events.sse", "replayEvents", SSE, {"type": "string"}),
        ("/openapi.json", "describeAPI", JSON, {"type": "object"}),
    ):
        if "{id}" in path:
            params = [{"name": "id", "in": "path", "required": True, "schema": ID}]
        elif path == "/openapi.json":
            params = []
        else:
            params = [{"name": k, "in": "query", "schema": v} for k, v in PAGE.items()]
        if mime == SSE:
            params.append({"name": "Last-Event-ID", "in": "header", "schema": ID})
        paths[path] = {
            "get": dict(
                operationId=operation,
                parameters=params,
                responses={
                    "200": {"description": "Success", "content": {mime: {"schema": schema}}},
                    "default": {"description": "Invalid request, access denied, or unavailable inbox"},
                },
            )
        }
    return dict(
        openapi="3.1.0",
        info=dict(title="NODERA inbox", version=__version__),
        servers=[dict(url=base)],
        security=[{"bearer": []}],
        components=dict(securitySchemes=dict(bearer=dict(type="http", scheme="bearer"))),
        paths=paths,
    )


class _Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        # Even malformed request lines and query strings may contain secrets.
        pass

    def _send(self, status, value, mime=JSON, **headers):
        body = value if isinstance(value, bytes) else _json(value).encode("utf-8")
        self.send_response_only(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.send_header("Connection", "close")
        for name, item in headers.items():
            self.send_header(name, item)
        self.end_headers()
        self.close_connection = True
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_error(self, code, *args, **kwargs):
        if code == 501:
            return self._send(405, {"error": "GET only"}, Allow="GET")
        self._send(code, {"error": "Invalid request"})

    def do_GET(self):
        host = f"{HOST}:{self.server.server_port}"
        base = "http://" + host
        if self.headers.get_all("Host") != [host] or self.headers.get_all("Origin", []) not in ([], [base]):
            return self._send(403, {"error": "Untrusted host or origin"})
        auth = self.headers.get_all("Authorization", [])
        if len(auth) != 1 or not hmac.compare_digest(auth[0].encode("latin-1"), self.server.authorization):
            return self._send(
                401, {"error": "Authentication required"}, **{"WWW-Authenticate": 'Bearer realm="nodera"'}
            )
        try:
            return self._get(base, self.server.inbox)
        except ValueError:
            return self._send(400, {"error": "Invalid request or cursor"})
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            return self._send(503, {"error": "Inbox unavailable"})

    def _get(self, base, inbox):
        path, _, query = self.path.partition("?")
        if path == "/openapi.json" and not query:
            return self._send(200, _openapi(base))
        detail = re.fullmatch(r"/v1/(briefs|events)/([0-9a-f]{64})", path)
        if detail and not query:
            event = inbox.get_event(detail[2])
            if event is None:
                return self._send(404, {"error": "Unknown brief"})
            if detail[1] == "events":
                return self._send(200, _public(event), EVENT)
            return self._send(200, _brief(event))
        if path not in ("/v1/briefs", "/v1/events", "/feed.atom", "/v1/events.sse"):
            return self._send(404, {"error": "Unknown endpoint"})
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, max_num_fields=2)
        args = dict(pairs)
        if len(args) != len(pairs) or not re.fullmatch(r"[1-9][0-9]?", args.get("limit", "20")):
            raise ValueError
        args["limit"] = int(args.get("limit", "20"))
        events, cursor = _page(inbox, args)
        following = f"{base}{path}?limit={args['limit']}&before={cursor}" if cursor else None
        headers = {"Link": f'<{following}>; rel="next"'} if following else {}
        if path == "/v1/briefs":
            return self._send(200, _list(events, cursor), **headers)
        if path == "/v1/events":
            return self._send(200, events, BATCH, **headers)
        if path == "/feed.atom":
            return self._send(200, _atom(events, base + self.path, following), ATOM, **headers)
        last = self.headers.get_all("Last-Event-ID", [])
        if last:
            if len(last) != 1:
                raise ValueError
            ids = [item["id"] for item in events]
            if _id(last[0]) not in ids:
                return self._send(409, {"error": "Last event is outside the requested page"})
            events = events[: ids.index(last[0])]
        stream = "".join(f"id: {_id(e['id'])}\nevent: brief\ndata: {_json(e)}\n\n" for e in reversed(events))
        return self._send(200, stream.encode("utf-8"), SSE, **headers)


class _LocalServer(HTTPServer):
    def handle_error(self, request, client_address):
        # No traceback, request body or client-specific logs on disconnect.
        pass


def _server(inbox, *, port, token_env):
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("invalid loopback port")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token_env):
        raise ValueError("invalid token environment variable name")
    token = os.getenv(token_env, "")
    if not re.fullmatch(r"[A-Za-z0-9._~-]{32,256}", token) or len(set(token)) < 10:
        raise ValueError("set a strong random API token, e.g. secrets.token_urlsafe(32)")
    server = _LocalServer((HOST, port), _Handler)
    server.authorization = ("Bearer " + token).encode("ascii")
    server.inbox = inbox
    return server


def serve(inbox, *, port=8787, token_env="NODERA_API_TOKEN"):
    with _server(inbox, port=port, token_env=token_env) as server:
        print(f"NODERA  http://{HOST}:{server.server_port}", file=sys.stderr, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
