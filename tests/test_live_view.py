"""Check the offline pilot's consent, disclosure timing and minimal export."""

import base64
import hashlib
import json
import shutil
import subprocess
import unittest

from nodera import live
from tests.test_observatory import Document


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = live.render()
        cls.doc = Document(cls.html)

    def test_self_contained_hash_locked_pilot(self):
        self.assertEqual(self.html, live.render())
        style, data, script = self.doc.payloads
        self.assertEqual(json.loads(data), live.bank())
        (policy,) = [
            attrs["content"]
            for tag, attrs in self.doc.elements
            if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy"
        ]
        for directive in ("default-src", "base-uri", "form-action"):
            self.assertIn(f"{directive} 'none'", policy)
        self.assertNotIn("unsafe", policy)
        for tag, body in (("style", style), ("script", script)):
            digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'", policy)
        self.assertNotRegex(style, r"@import|url\(")
        self.assertNotRegex(
            script,
            r"\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|eval|innerHTML|outerHTML|localStorage|sessionStorage|indexedDB|cookie)\b",
        )
        for tag, attrs in self.doc.elements:
            self.assertNotIn(tag, ("form", "iframe", "embed", "object", "a"))
            self.assertFalse({"src", "href", "style"}.intersection(attrs))
            self.assertFalse(any(name.startswith("on") for name in attrs))

    def test_initial_consent_and_controls(self):
        ids = [a["id"] for _, a in self.doc.elements if "id" in a]
        self.assertEqual(len(ids), len(set(ids)))
        elements = {a["id"]: a for _, a in self.doc.elements if "id" in a}
        for _, attrs in self.doc.elements:
            for key in ("aria-labelledby", "aria-describedby", "for"):
                for name in attrs.get(key, "").split():
                    self.assertIn(name, elements)
        self.assertIn("required", elements["consent"])
        self.assertNotIn("checked", elements["consent"])
        for key in ("start", "commit", "download"):
            self.assertIn("disabled", elements[key])
        for key in ("study", "results", "stop"):
            self.assertIn("hidden", elements[key])
        self.assertIn("자동 저장이나 전송은 없습니다", self.html)
        self.assertIn("제안도 틀릴 수 있습니다", self.html)

    @unittest.skipUnless(shutil.which("node"), "Optional JS interaction test needs Node.js")
    def test_buttons_and_export_for_every_assignment(self):
        # Minimal in-memory DOM. Use only a synthetic participant, no external files or requests.
        program = (
            r"""
const assert=require("node:assert/strict"), data=require("node:fs").readFileSync(0,"utf8");
let saved=null,file=null,mask=0;
class Element {
 constructor(){this.children=[];this.attrs={};this.textContent="";this.disabled=false}
 setAttribute(k,v){this.attrs[k]=v}
 append(...xs){this.children.push(...xs)}
 replaceChildren(...xs){this.textContent="";this.children=xs}
 focus(){}
 showModal(){this.open=true}
 close(){this.open=false}
 click(){if(this.download){file=this.download;return}if(!this.disabled)this.onclick({detail:1})}
 remove(){}
}
const ids=new Map();
const document={createElement:()=>new Element(),createElementNS:()=>new Element(),body:new Element(),
 getElementById(id){if(!ids.has(id))ids.set(id,new Element());return ids.get(id)}};
document.getElementById("data").textContent=data;
const window={scrollTo(){},addEventListener(){}};
const URL={createObjectURL(blob){saved=blob;return "blob:test"},revokeObjectURL(){}};
const Blob=class{constructor(parts){return JSON.parse(parts.join(""))}};
const crypto={getRandomValues(bytes){assert.equal(bytes.length,17);bytes.fill(171);bytes[16]=mask+192}};
const setTimeout=fn=>fn();
"""
            + self.doc.payloads[2]
            + r"""
function begin(){
 consent.checked=true;consent.onchange();$("start").click();
 assert(!$("study").hidden);assert($("results").hidden)
}
start();assert($("study").hidden);
begin();$("stop").click();$("cancel").click();assert(!$("study").hidden);
$("stop").click();$("discard").click();assert($("study").hidden);assert(!consent.checked);
for(mask=0;mask<64;mask++){
 begin();
 const responses=[];
 for(let n=0;n<12;n++){
   const task=bank.tasks[n],buttons=$("choices").children;
   assert.equal(buttons.length,3);assert(commit.disabled);
   assert(!/제안|정답|다시 검토/.test($("prompt").textContent+$("hint").textContent));
   assert.equal($("answers").children.length,0);assert($("results").hidden);
   buttons[0].click();commit.click();assert.equal(buttons[0].attrs["aria-pressed"],"true");
   const shown=n<6?!!(mask&(1<<n)):!(mask&(1<<(n-6)));
   if(shown)assert($("prompt").textContent.includes("제안은 "+"ABC"[task.proposal]));
   else assert($("prompt").textContent.includes("스스로"));
   buttons[n%3].click();commit.click();assert(buttons.every(b=>b.disabled));
   responses.push({id:task.id,first:0,final:n%3});
   download();assert.equal(saved,null);
   commit.click();
 }
 assert(!$("results").hidden);assert.equal($("answers").children.length,12);
 assert.equal(saved,null);$("download").click();
 const code="ab".repeat(16);
 assert.equal(file,"nodera-session-"+code+".json");
 assert.deepEqual(saved,{version:1,bank:bank.bank,session:code,mask,consent:true,responses});
 $("erase").click();$("discard").click();assert($("results").hidden);assert($("download").disabled);
 saved=null;download();assert.equal(saved,null);assert.equal($("answers").children.length,0);
}
"""
        )
        result = subprocess.run(
            ["node", "-e", program], input=self.doc.payloads[1], text=True, capture_output=True, timeout=20
        )
        self.assertEqual(result.returncode, 0, result.stderr)
