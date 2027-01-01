"""Exercise both read-only interfaces with a real local inbox, sockets and stdio pipes."""

import io
import json
import os
import secrets
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from contextlib import closing, redirect_stderr
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from nodera import gateway
from nodera.inbox import Inbox

MISSING = "f" * 64
TOKEN_NAME = "NODERA_TEST_API_TOKEN"


def brief(n):
    return dict(
        kind="frontier",
        language="ko",
        title=f"작품 <{n}> & 기호",
        summary="공유 조건을 비교했습니다.",
        evidence=["표본 하나"],
        impact="영향",
        caution="주의",
        next_step="다시 검증",
        details=[dict(title="세부", text="하나 둘")],
        text="첫째 줄\n둘째 줄",
        url="https://example.org/brief?a=1&b=2",
    )


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.inbox = self.enterContext(Inbox(self.root))
        self.events = [self.inbox.publish(brief(i)) for i in range(3)]
        self.key = self.events[-1]["id"]

    def start_http(self):
        self.token = secrets.token_urlsafe(32)
        with patch.dict(os.environ, {TOKEN_NAME: self.token}):
            server = self.enterContext(gateway._server(self.inbox, port=0, token_env=TOKEN_NAME))
        self.assertEqual(server.server_address[0], "127.0.0.1")
        self.host = f"127.0.0.1:{server.server_port}"
        worker = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)

    def request(self, path, *, method="GET", auth=True, headers=(), host=None, status=200):
        with closing(HTTPConnection(self.host, timeout=4)) as conn:
            conn.putrequest(method, path, skip_host=True)
            conn.putheader("Host", host or self.host)
            if auth:
                conn.putheader("Authorization", "Bearer " + self.token)
            for k, v in headers:
                conn.putheader(k, v)
            conn.endheaders()
            response = conn.getresponse()
            body = response.read()
        self.assertEqual(response.status, status)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)
        self.assertNotIn(self.token.encode(), body)
        return response.headers, body

    def test_rest_and_cloudevents_are_identical_views_of_the_same_inbox(self):
        self.start_http()
        headers, body = self.request("/v1/briefs?limit=2")
        page = json.loads(body)
        self.assertEqual([i["id"] for i in page["items"]], [self.key, self.events[1]["id"]])
        self.assertNotIn("details", page["items"][0])
        self.assertEqual(page["next_before"], self.events[1]["id"])
        self.assertIn(page["next_before"], headers["Link"])
        _, body = self.request("/v1/briefs?before=" + page["next_before"])
        self.assertIsNone(json.loads(body)["next_before"])
        self.assertEqual(json.loads(body)["items"][0]["id"], self.events[0]["id"])
        _, body = self.request("/v1/briefs/" + self.key)
        self.assertEqual(json.loads(body), dict(brief(2), id=self.key, time=self.events[-1]["time"]))
        for path, mime, expected in (
            ("/v1/events", "application/cloudevents-batch+json", self.events[::-1]),
            ("/v1/events/" + self.key, "application/cloudevents+json", self.events[-1]),
        ):
            headers, body = self.request(path)
            self.assertEqual(headers["Content-Type"], mime)
            self.assertEqual(json.loads(body), expected)
        newest = self.inbox.publish(brief(4))
        self.assertEqual(json.loads(self.request("/v1/events?limit=1")[1]), [newest])

    def test_full_page_keeps_the_details_out_of_the_index_and_preserves_each_event(self):
        details = [dict(title=str(i), text="세대별 근거입니다." * 3) for i in range(300)]
        self.start_http()
        for i in range(50):
            self.inbox.publish(dict(brief(i + 10), details=details))
        _, body = self.request("/v1/briefs?limit=50")
        page = json.loads(body)
        self.assertEqual(len(page["items"]), 50)
        self.assertEqual(page["next_before"], page["items"][-1]["id"])
        self.assertTrue(all("details" not in item for item in page["items"]))
        _, raw = self.request("/v1/events?limit=50")
        events = json.loads(raw)
        self.assertEqual([e["id"] for e in events], [item["id"] for item in page["items"]])
        self.assertTrue(all(e["data"]["details"] == details for e in events))

    def test_atom_escapes_content_and_sse_replays_only_the_selected_window(self):
        self.start_http()
        headers, body = self.request("/feed.atom?limit=2")
        self.assertEqual(headers["Content-Type"], "application/atom+xml")
        ns = "{http://www.w3.org/2005/Atom}"
        feed = ET.fromstring(body)
        self.assertEqual(feed.tag, ns + "feed")
        self.assertEqual(len(feed.findall(ns + "entry")), 2)
        entry = feed.find(ns + "entry")
        self.assertEqual(entry.findtext(ns + "title"), brief(2)["title"])
        self.assertEqual(entry.findtext(ns + "content"), brief(2)["text"])
        self.assertEqual(entry.find(ns + "link").get("href"), brief(2)["url"])
        headers, body = self.request("/v1/events.sse")
        self.assertEqual(headers["Content-Type"], "text/event-stream")
        blocks = body.decode().strip().split("\n\n")
        self.assertEqual(len(blocks), len(self.events))
        for event, block in zip(self.events, blocks, strict=True):
            key, kind, data = block.split("\n")
            self.assertEqual((key, kind), ("id: " + event["id"], "event: brief"))
            self.assertEqual(json.loads(data.removeprefix("data: ")), event)
        last = [("Last-Event-ID", self.events[1]["id"])]
        _, resumed = self.request("/v1/events.sse", headers=last)
        self.assertEqual(resumed.decode().strip(), blocks[-1])
        self.request("/v1/events.sse?limit=1", headers=last, status=409)

    def test_openapi_all_operations_are_authenticated_and_read_only(self):
        self.start_http()
        spec = json.loads(self.request("/openapi.json")[1])
        self.assertEqual(spec["servers"], [{"url": "http://" + self.host}])
        self.assertEqual(spec["security"], [{"bearer": []}])
        self.assertEqual(spec["components"]["securitySchemes"]["bearer"]["scheme"], "bearer")
        self.assertEqual(len(spec["paths"]), 7)
        for path, operations in spec["paths"].items():
            self.assertEqual(list(operations), ["get"])
            self.request(path.replace("{id}", self.key), auth=False, status=401)

    def test_token_must_be_supplied_only_via_the_environment(self):
        for token in ("", "short", "x" * 40, "prefix\n" + secrets.token_urlsafe(40)):
            with patch.dict(os.environ, {TOKEN_NAME: token}), self.assertRaises(ValueError):
                gateway._server(self.inbox, port=0, token_env=TOKEN_NAME)
        with self.assertRaises(ValueError):
            gateway._server(self.inbox, port=65536, token_env=TOKEN_NAME)

    def test_bad_origins_duplicate_headers_and_credentials_are_rejected_without_logging(self):
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.start_http()
            self.request("/v1/briefs", host="example.org", status=403)
            for name, value in (("Host", self.host), ("Origin", "https://example.org"), ("Origin", "null")):
                self.request("/v1/events", headers=[(name, value)], status=403)
            self.request("/v1/events", headers=[("Origin", "http://" + self.host)])
            self.request("/v1/events", headers=[("Authorization", "Bearer secret-example")], status=401)
            self.request("/v1/events", auth=False, headers=[("Authorization", "Bearer wrong")], status=401)
            self.request("/v1/events?token=" + self.token, auth=False, status=401)
            for method in ("POST", "DELETE", "PUT", "OPTIONS"):
                self.request("/v1/events", method=method, status=405)
        self.assertEqual(errors.getvalue(), "")
        self.assertEqual(self.inbox.list_events(), self.events[::-1])

    def test_invalid_cursor_paths_and_internal_errors_do_not_expose_data(self):
        self.start_http()
        for query in ("limit=51", "limit=-1", "limit=1&limit=2", "before=" + MISSING, "path=foo", "before="):
            self.request("/v1/events?" + query, status=400)
        for path in ("/v1/events/" + MISSING, "/v1/briefs/../../inbox.sqlite", "/settings", "/send"):
            self.request(path, status=404)
        for error, status in ((ValueError("secret-value"), 400), (RuntimeError("secret-value"), 503)):
            with patch.object(self.inbox, "list_events", side_effect=error):
                self.assertNotIn(b"secret-value", self.request("/v1/briefs", status=status)[1])
        invalid = self.inbox.publish(dict(brief(9), private="secret-value"))
        self.assertNotIn(b"secret-value", self.request("/v1/events/" + invalid["id"], status=503)[1])

    def test_real_stdio_handshake_discovery_read_and_error_recovery(self):
        for n in range(3, 22):
            self.inbox.publish(brief(n))
        init = dict(
            protocolVersion="2025-06-18", clientInfo={"name": "test", "version": "1"}, capabilities={}
        )
        requests = []

        def send(method, params=None, notify=False):
            request = dict(jsonrpc="2.0", method=method, params=params or {})
            if not notify:
                request["id"] = str(len(requests))
            requests.append(json.dumps(request))

        send("tools/list")
        send("initialize", init)
        send("notifications/initialized", notify=True)
        send("ping")
        send("tools/list")
        send("tools/call", dict(name="list_briefs", arguments=dict(limit=2)))
        send("tools/call", dict(name="get_brief", arguments={"id": self.key}))
        send("resources/list")
        send("resources/list", dict(cursor=self.key))
        send("resources/templates/list")
        send("resources/read", dict(uri=gateway.URI + self.key))
        send("resources/read", dict(uri="file:///etc/example"))
        send("resources/read", dict(uri=gateway.URI + MISSING))
        send("tools/call", dict(name="get_brief", arguments={"id": MISSING}))
        send("tools/call", dict(name="list_briefs", arguments={"limit": True}))
        send("tools/call", dict(name="send", arguments={"token": "secret-example"}))
        send("inbox/write")
        requests.extend(["bad JSON", "x" * (gateway.MAX_LINE + 1)])
        send("ping")
        run = subprocess.run(
            [sys.executable, "-m", "nodera", "mcp", "--inbox", str(self.root), "--store", "sqlite"],
            text=True,
            capture_output=True,
            input="\n".join(requests) + "\n",
            timeout=20,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stderr, "")
        self.assertNotIn("secret-example", run.stdout)
        responses = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual(len(responses), len(requests) - 1)
        self.assertEqual([a["error"]["code"] for a in responses[-3:-1]], [-32700, -32700])
        msg = {response["id"]: response for response in responses}
        self.assertNotIn("2", msg)
        self.assertEqual(msg["0"]["error"]["code"], -32000)
        self.assertEqual(msg["1"]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(msg["3"]["result"], {})
        tools = msg["4"]["result"]["tools"]
        self.assertEqual(
            {t["name"] for t in tools},
            {"list_briefs", "get_brief", "search_research", "connect_research", "list_studies"},
        )
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))
        self.assertEqual(len(msg["5"]["result"]["structuredContent"]["items"]), 2)
        detail = msg["6"]["result"]
        self.assertEqual(detail["structuredContent"], json.loads(detail["content"][0]["text"]))
        self.assertEqual(detail["structuredContent"]["details"], brief(2)["details"])
        self.assertEqual(msg["7"]["result"]["nextCursor"], self.key)
        self.assertEqual(len(msg["8"]["result"]["resources"]), 2)
        self.assertEqual(msg["9"]["result"]["resourceTemplates"][0]["uriTemplate"], gateway.URI + "{id}")
        self.assertEqual(json.loads(msg["10"]["result"]["contents"][0]["text"]), detail["structuredContent"])
        self.assertTrue(msg["13"]["result"]["isError"])
        for key, code in ((11, -32602), (12, -32002), (14, -32602), (15, -32602), (16, -32601)):
            self.assertEqual(msg[str(key)]["error"]["code"], code)
        self.assertEqual(responses[-1]["result"], {})
