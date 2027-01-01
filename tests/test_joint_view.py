"""Check the shipped aggregate view and synthetic cases without individual submissions."""

import base64
import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.test_observatory import Document
from tools import joint_view


def fixture(root):
    joined = {"training": {}, "evaluation": {}, "criterion_met": False}
    expanded = {
        "training": {},
        "evaluation": {},
        "criterion_met": True,
        "transfer_met": True,
        "recovery": [
            dict(task=f"{i:08x}.json", participants=i + 2, first=1, three=1, rule=rule)
            for i, rule in enumerate(
                ("tiled_shadow", "border_motifs", "overlap_top_bottom", "detour_left_visited"), 1
            )
        ],
    }
    for i, (part, block, n) in enumerate(joint_view.BLOCKS):
        change = [-0.02, 0.04, 0.01, 0.025][i]
        joined[part][block] = dict(
            participants=110 + i,
            pairs=n * 8,
            tasks=n,
            human_rate=0.65,
            machine_rate=0.32,
            partnership_rate=0.65 + change,
            gain=change,
            answered=n // 2,
            abstained=n // 2,
            corrections=[40, 112, 152, 120][i],
            regressions=[72, 48, 120, 40][i],
            plurality=dict(human_solved=n // 2, partnership_solved=n // 2 + 1, corrections=3, regressions=2),
            private_extra="not-for-the-page",
        )
        if i < 2:
            joined[part][block]["criterion_met"] = i == 1
        expanded[part][block] = dict(
            tasks=n,
            base_first=n // 4,
            base_three=n // 2,
            extended_first=n // 4 + n // 40,
            extended_three=n // 2 + n // 20,
            added_targeted=0,
            losses=0,
        )
    for name, result in (("partnership", joined), ("synthesis", expanded)):
        folder = root / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "summary.json").write_text(json.dumps(result), encoding="utf-8")


class JointViewTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())) / "reports"
        fixture(self.root)

    def test_all_four_blocks_include_adverse_changes_and_distinct_decisions(self):
        view = joint_view.render(self.root)
        self.assertEqual(view, joint_view.render(self.root))
        doc = Document(view)
        self.assertEqual(len(doc.payloads), 3)
        info = json.loads(doc.payloads[1])
        joint = info["partnership"]
        self.assertFalse(joint["criterion_met"])
        self.assertEqual([r["tasks"] for r in joint["blocks"]], [200, 200, 400, 400])
        self.assertEqual(joint["blocks"][0]["gain"], -0.02)
        self.assertEqual(joint["blocks"][0]["regressions"], 72)
        self.assertEqual(joint["blocks"][1]["plurality"]["human_solved"], 100)
        combined = info["synthesis"]
        self.assertTrue(combined["criterion_met"] and combined["transfer_met"])
        self.assertEqual(len(combined["recovery"]), 4)
        self.assertEqual(combined["blocks"][2]["extended_three"], 220)
        self.assertEqual(combined["blocks"][2]["added_targeted"], 0)
        self.assertNotIn("not-for-the-page", view)
        self.assertIn("교정", view)
        self.assertIn("정답 손실", view)
        self.assertIn('aria-pressed="true">훈련 전체 400', view)
        self.assertIn("연구 결과에 포함되지 않습니다", view)
        self.assertEqual(len([e for e, _ in doc.elements if e == "meter"]), 3)

    def test_inert_data_and_hash_policies(self):
        path = self.root / "synthesis" / "summary.json"
        report = json.loads(path.read_bytes())
        hostile = "</ScRiPt><img onerror=doSomething() src=x>한글&__STYLE_HASH__\u2028"
        report["recovery"][1]["rule"] = hostile
        report["recovery"][2].update(first=0, three=1)
        report["criterion_met"] = False
        report["transfer_met"] = False
        path.write_text(json.dumps(report), encoding="utf-8")
        doc = Document(joint_view.render(self.root))
        style, payload, script = doc.payloads
        self.assertEqual(json.loads(payload)["synthesis"]["recovery"][1]["rule"], hostile)
        self.assertFalse(json.loads(payload)["synthesis"]["criterion_met"])
        self.assertNotRegex(payload, r"[<>&]")
        self.assertNotIn("@import", style)
        self.assertNotRegex(
            script, r"\b(fetch|eval|WebSocket|XMLHttpRequest|innerHTML|sendBeacon|localStorage)\b"
        )
        for t, a in doc.elements:
            self.assertNotIn("src", a)
            self.assertFalse(any(key.startswith("on") for key in a), t)
            if "href" in a:
                self.assertTrue(a["href"].startswith("#"))
        (policy,) = [
            a["content"]
            for t, a in doc.elements
            if t == "meta" and a.get("http-equiv") == "Content-Security-Policy"
        ]
        self.assertIn("default-src 'none'", policy)
        self.assertNotIn("unsafe", policy)
        for key, asset in (("style", style), ("script", script)):
            digest = base64.b64encode(hashlib.sha256(asset.encode()).digest()).decode()
            self.assertIn(f"{key}-src 'sha256-{digest}'", policy)

    def test_refuse_corrupted_rates_missing_rows_or_duplicate_fields(self):
        path = self.root / "partnership" / "summary.json"
        original = path.read_bytes()
        for update in (
            dict(gain=-2),
            dict(human_rate=float("nan")),
            dict(tasks=400),
            dict(pairs=-1),
            dict(answered=0),
            dict(regressions=True),
        ):
            data = json.loads(original)
            data["training"]["first_half"].update(update)
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(update=update), self.assertRaises(ValueError):
                joint_view.render(self.root)
        path.write_bytes(b'{"training":1,"training":2}')
        with self.assertRaises(ValueError):
            joint_view.render(self.root)
        path.write_bytes(original)
        second = self.root / "synthesis" / "summary.json"
        data = json.loads(second.read_bytes())
        data["recovery"].pop()
        second.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            joint_view.render(self.root)

    def test_published_explorer_is_reproducible_from_aggregate_evidence(self):
        reports = Path(__file__).resolve().parents[1] / "reports"
        published = (reports / "partnership" / "explorer.html").read_text(encoding="utf-8")
        self.assertEqual(published, joint_view.render(reports))

    def test_default_build_and_check_do_not_rescore_or_update_stale_results(self):
        output = self.root / "partnership" / "explorer.html"
        with (
            patch.object(joint_view, "ROOT", self.root.parent),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(SystemExit):
                joint_view.main(["--check"])
            self.assertFalse(output.exists())
            joint_view.main([])
            self.assertEqual(output.read_text(encoding="utf-8"), joint_view.render(self.root))
            joint_view.main(["--check"])
            output.write_bytes(b"outdated")
            with self.assertRaises(SystemExit):
                joint_view.main(["--check"])
            self.assertEqual(output.read_bytes(), b"outdated")
            joint_view.main([])
            joint_view.main(["--check"])
