"""The offline library separates source metadata, interpretation and a human's proposed study."""

import base64
import hashlib
import json
import re
import shutil
import subprocess
import unittest

from nodera import academy
from tests.test_observatory import Document


class AtlasViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = academy.catalog()
        cls.html = academy.render(cls.records)
        cls.doc = Document(cls.html)

    def test_inert_catalog_and_only_user_initiated_external_links(self):
        style, payload, script = self.doc.payloads
        self.assertEqual(json.loads(payload), self.records)
        self.assertEqual(self.html, academy.render(self.records))
        self.assertNotIn("@import", style)
        self.assertNotRegex(style, r"url\((?!#)")
        self.assertNotRegex(script, r"\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|eval|innerHTML)\b")
        self.assertNotRegex(script, r"\b(localStorage|sessionStorage|document\.cookie|indexedDB)\b")
        self.assertIn("NODERA의 해석", self.html)
        self.assertIn("다음 연구 질문", self.html)
        self.assertIn("서지 정보와 키워드만", self.html)
        for tag, attrs in self.doc.elements:
            self.assertNotIn(tag, ("iframe", "embed", "object", "form"))
            self.assertNotIn("src", attrs)
            self.assertFalse(any(key.startswith("on") for key in attrs))
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#"))
        (link,) = [attrs for tag, attrs in self.doc.elements if tag == "a"]
        self.assertEqual(link["id"], "source-link")
        self.assertEqual(link["target"], "_blank")
        self.assertEqual(link["rel"].split(), ["noopener", "noreferrer"])
        self.assertEqual(link["referrerpolicy"], "no-referrer")

    def test_csp_limits_execution_to_bundled_code(self):
        (policy,) = [
            attrs["content"]
            for tag, attrs in self.doc.elements
            if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy"
        ]
        self.assertIn("default-src 'none'", policy)
        self.assertIn("form-action 'none'", policy)
        self.assertIn("base-uri 'none'", policy)
        self.assertNotIn("unsafe", policy)
        style, _, script = self.doc.payloads
        for kind, content in (("style", style), ("script", script)):
            digest = base64.b64encode(hashlib.sha256(content.encode()).digest()).decode()
            self.assertIn(f"{kind}-src 'sha256-{digest}'", policy)

    def test_metadata_only_record_cannot_inject_markup_or_replace_hashes(self):
        title = '</ScRiPt><img src=x onerror="alert(1)">&한글\u2028\u2029__RECORDS____STYLE_HASH__'
        entry = dict(self.records[0], title=title, question="", lesson="")
        altered = Document(academy.render([entry]))
        self.assertEqual(altered.elements, self.doc.elements)
        style, payload, script = altered.payloads
        self.assertEqual(json.loads(payload), [entry])
        self.assertIsNone(re.search("[<>&\u2028\u2029]", payload))
        self.assertEqual(style, self.doc.payloads[0])
        self.assertEqual(script, self.doc.payloads[2])
        for bad in ("javascript:alert(1)", "http://example.org", "https://me:pwd@example.org"):
            with self.assertRaises(ValueError):
                academy.render([dict(entry, url=bad)])

    def test_accessible_notebook_fields_and_unique_control_references(self):
        named = [attrs for _, attrs in self.doc.elements if "id" in attrs]
        controls = {attrs["id"]: attrs for attrs in named}
        self.assertEqual(len(named), len(controls))
        labels = {attrs["for"] for tag, attrs in self.doc.elements if tag == "label"}
        for key in ("proposal", "method", "falsifier"):
            self.assertIn(key, labels)
            self.assertIn("required", controls[key])
        self.assertIn("other", labels)
        self.assertIn("disabled", controls["download"])
        for _, attrs in self.doc.elements:
            for key in ("aria-labelledby", "aria-describedby", "for"):
                for target in attrs.get(key, "").split():
                    self.assertIn(target, controls)
            if "href" in attrs:
                self.assertIn(attrs["href"][1:], controls)
        self.assertIn("python3 -m nodera research review notebook.json", self.html)

    @unittest.skipUnless(shutil.which("node"), "optional JavaScript parity check needs Node.js")
    def test_client_matches_cross_field_ranking_and_notebook_review(self):
        # Execute only bundled code with controlled input, no browser, files or network.
        script = self.doc.payloads[2]
        helpers = script[script.index("function sourceURL(") : script.index("const wide=")]
        validation = script[script.index("const limits=") : script.index("function changePartner(")]
        program = (
            """
const records=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const current=records[0], controls=new Map();
function $(id){
  if(!controls.has(id)) controls.set(id,{value:"",classList:{toggle(){}},setAttribute(){}});
  return controls.get(id);
}
function text(id,value){$(id).textContent=value}
"""
            + helpers
            + validation
            + """
const links=records.map(r=>neighbours(r).filter(v=>v.shared.length)
    .map(v=>[v.record.id,v.shared]));
partner=neighbours(current)[0].record;
$("proposal").value="  검증 질문  ";
$("method").value="분석\\n비교";
$("falsifier").value="예측 오차가 줄지 않음";
const note=validate();
const invalid=["","  ","a\\u202eb","😃".repeat(501)];
const rejected=invalid.map(s=>{$("proposal").value=s;return validate()===null});
$("proposal").value="😃".repeat(500);
const validBoundary=!!validate();
partner=current;
const sameFieldRejected=validate()===null;
const unsafe=["javascript:alert(1)","https://me@example.org","http://example.org"].map(s=>sourceURL(s)===null);
console.log(JSON.stringify({links,note,rejected,validBoundary,sameFieldRejected,unsafe}));
"""
        )
        output = subprocess.run(
            ["node", "-e", program],
            input=json.dumps(self.records),
            text=True,
            capture_output=True,
            timeout=10,
            check=True,
        )
        got = json.loads(output.stdout)
        for record, matches in zip(self.records, got["links"], strict=True):
            expected = academy.connect(self.records, record["id"])
            self.assertEqual(matches, [[r["source"]["id"], r["shared_tags"]] for r in expected])
        self.assertTrue(all(got["rejected"]))
        self.assertTrue(got["validBoundary"])
        self.assertTrue(got["sameFieldRejected"])
        self.assertTrue(all(got["unsafe"]))
        reviewed = academy.review(got["note"], self.records)
        self.assertEqual(reviewed["status"], "proposal")
        self.assertEqual(reviewed["notebook"]["question"], "검증 질문")
        self.assertEqual(reviewed["notebook"]["method"], "분석\n비교")


if __name__ == "__main__":
    unittest.main()
