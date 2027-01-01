"""The council is one offline document with an inert, faithful public history."""

import base64
import hashlib
import json
import re
import unittest
from copy import deepcopy

from nodera import basin, commons
from tests.test_observatory import Document


class CommonsViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = dict(
            seed=42,
            villages=6,
            trials=4,
            drought_at=2,
            heritage=None,
            charters=[
                dict(generation=1, rules=dict(basin.DEFAULT)),
                dict(generation=3, rules=dict(reserve=0, minimum=85, priority=2, withhold=[1], sharing=True)),
            ],
        )
        cls.report = commons.simulate(cls.config, 4)
        cls.html = commons.render(cls.report)
        cls.doc = Document(cls.html)

    def test_history_and_all_charters_survive_without_network_or_an_external_bundle(self):
        self.assertEqual(self.html, commons.render(self.report))
        style, payload, script = self.doc.payloads
        self.assertEqual(json.loads(payload), self.report)
        self.assertNotIn("@import", style)
        self.assertNotRegex(style, r"url\((?!#)")
        self.assertNotRegex(script, r"\b(fetch|WebSocket|XMLHttpRequest|sendBeacon|eval|innerHTML)\b")
        self.assertNotRegex(script, r"\b(localStorage|sessionStorage|indexedDB|document\.cookie)\b")
        for tag, attrs in self.doc.elements:
            self.assertNotIn("src", attrs)
            self.assertNotIn("style", attrs)
            self.assertFalse(any(k.startswith("on") for k in attrs))
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#"))
            self.assertNotIn(tag, ("iframe", "object", "embed", "form"))

    def test_csp_hashes_cover_the_only_bundled_code_and_style(self):
        (policy,) = [
            attrs["content"]
            for tag, attrs in self.doc.elements
            if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy"
        ]
        style, _, script = self.doc.payloads
        self.assertIn("default-src 'none'", policy)
        self.assertIn("base-uri 'none'", policy)
        self.assertIn("form-action 'none'", policy)
        self.assertNotIn("unsafe", policy)
        for kind, content in (("style", style), ("script", script)):
            digest = base64.b64encode(hashlib.sha256(content.encode()).digest()).decode()
            self.assertIn(f"{kind}-src 'sha256-{digest}'", policy)
        scripts = [attrs for tag, attrs in self.doc.elements if tag == "script"]
        self.assertEqual(scripts, [{"id": "public-report", "type": "application/json"}, {}])

    def test_a_design_name_cannot_end_the_data_block_or_change_the_document(self):
        report = deepcopy(self.report)
        report["timeline"][0]["commons"]["villages"][0]["design"] = (
            '</sCrIPt><img src="bad" onerror="alert(1)">&한글\u2028\u2029__PUBLIC_REPORT____STYLE_HASH__'
        )
        altered = Document(commons.render(report))
        self.assertEqual(altered.elements, self.doc.elements)
        style, data, script = altered.payloads
        self.assertEqual((style, script), (self.doc.payloads[0], self.doc.payloads[2]))
        self.assertIsNone(re.search("[<>&\u2028\u2029]", data))
        self.assertEqual(json.loads(data), report)
        with self.assertRaises(ValueError):
            commons.render(dict(report, generations=float("nan")))

    def test_editor_bounds_match_the_charter_schema_and_controls_have_targets(self):
        named = [attrs for _, attrs in self.doc.elements if "id" in attrs]
        controls = {attrs["id"]: attrs for attrs in named}
        self.assertEqual(len(controls), len(named), "duplicate element ID")
        for _, attrs in self.doc.elements:
            for key in ("aria-labelledby", "aria-controls", "for"):
                for target in attrs.get(key, "").split():
                    self.assertIn(target, controls)
            if "href" in attrs:
                self.assertIn(attrs["href"][1:], controls)
        for key, maximum in (("reserve", basin.CAPACITY), ("minimum", 100)):
            field = controls[key]
            self.assertEqual((field["type"], field["min"], field["max"]), ("number", "0", str(maximum)))
            self.assertIn("required", field)
            self.assertEqual(field["step"], "1")
        self.assertEqual(controls["sharing"]["type"], "checkbox")
        self.assertEqual(controls["slider"]["type"], "range")
        self.assertIn("prefers-reduced-motion", self.doc.payloads[0])
        self.assertIn("설계와 물 공유", self.html)
        self.assertIn("resume-commons runs/basin", self.html)
        self.assertIn("council runs/basin --charter charter.json", self.html)

    def test_same_client_supports_single_generation_and_both_village_limits(self):
        for n in (3, 12):
            config = dict(self.config, villages=n, charters=self.config["charters"][:1])
            report = commons.simulate(config, 1)
            style, data, script = Document(commons.render(report)).payloads
            self.assertEqual(json.loads(data), report)
            self.assertEqual(style, self.doc.payloads[0])
            self.assertEqual(script, self.doc.payloads[2])


if __name__ == "__main__":
    unittest.main()
