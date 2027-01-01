"""Offline delivery, inert report embedding and preservation of the experiment results."""

import base64
import hashlib
import json
import re
import unittest
from html.parser import HTMLParser

from nodera import frontier, observatory


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.payloads = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def handle_data(self, data):
        if self.lasttag in ("style", "script") and data.strip():
            self.payloads.append(data)


class ObservatoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = frontier.simulate(dict(seed=42, societies=3, budget=24, tapestry=None), 4)
        cls.html = observatory.render(cls.report)

    def test_one_portable_document_preserves_the_full_experiment(self):
        self.assertEqual(self.html, observatory.render(self.report))
        doc = Document(self.html)
        style, payload, script = doc.payloads
        self.assertEqual(json.loads(payload), self.report)
        self.assertIn("발명 계보", self.html)
        self.assertNotIn("@import", style)
        self.assertNotRegex(script, r"\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|eval)\b")
        self.assertNotIn("innerHTML", script)
        for tag, attrs in doc.elements:
            self.assertNotIn("src", attrs)
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#"))
            self.assertFalse(any(name.startswith("on") for name in attrs), tag)

    def test_only_bundled_code_and_styles_are_allowed_by_csp(self):
        doc = Document(self.html)
        (policy,) = [
            attrs["content"]
            for tag, attrs in doc.elements
            if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy"
        ]
        self.assertIn("default-src 'none'", policy)
        self.assertIn("base-uri 'none'", policy)
        self.assertNotIn("unsafe", policy)
        style, _, script = doc.payloads
        for kind, content in (("style", style), ("script", script)):
            digest = base64.b64encode(hashlib.sha256(content.encode()).digest()).decode()
            self.assertIn(f"{kind}-src 'sha256-{digest}'", policy)

    def test_report_text_cannot_end_the_json_block_or_replace_the_policy(self):
        hostile = "</ScRiPt><img src=x onerror=alert(1)>&한글\u2028\u2029__SCRIPT_HASH____PUBLIC_REPORT__"
        attrs = dict(self.report["primitives"][0], name=hostile)
        altered = dict(self.report, primitives=[attrs, *self.report["primitives"][1:]])
        output = observatory.render(altered)
        doc = Document(output)
        self.assertEqual(doc.elements, Document(self.html).elements)
        self.assertEqual(len(doc.payloads), 3)
        self.assertEqual(json.loads(doc.payloads[1]), altered)
        self.assertIsNone(re.search("[<>&\u2028\u2029]", doc.payloads[1]))
        self.assertEqual(doc.payloads[2], Document(self.html).payloads[2])

    def test_nonfinite_results_are_not_published_as_invalid_json(self):
        with self.assertRaises(ValueError):
            observatory.render(dict(self.report, seed=float("nan")))
