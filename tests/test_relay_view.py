"""The public explorer is an offline projection of two separately validated studies."""

import base64
import hashlib
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import confirmation, relay
from tests.test_observatory import Document
from tools import relay_view


class RelayViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = relay_view.render()
        cls.document = Document(cls.page)
        cls.report = json.loads(cls.document.payloads[1])

    def test_full_six_arm_trajectories_include_losses_ties_and_misses(self):
        study = self.report["initial"]
        self.assertEqual(study, relay.load(relay_view.SOURCE))
        self.assertFalse(study["criterion_met"])
        comparisons = [m for c in study["cohorts"] for m in c["comparisons"].values()]
        self.assertEqual(sum(m["result"] == "supports" for m in comparisons), 7)
        last = study["cohorts"][-1]["comparisons"]["ledger"]
        self.assertEqual((last["improved"], last["tied"], last["worse"]), (19, 39, 6))
        self.assertGreater(last["sign_p"], study["threshold"])
        for cohort in study["cohorts"]:
            self.assertEqual(len(cohort["observations"]), 64)
            for row in cohort["observations"]:
                for arm in relay.ARMS:
                    record = row[arm]
                    self.assertEqual(len(record["solved"]), 12)
                    wait = next((i for i, n in enumerate(record["solved"]) if n >= 32), 12)
                    self.assertEqual(wait, record["wait"])
            for name, low, high in (
                ("share_without_reservations", "private", "shared"),
                ("share_with_reservations", "reserved", "relay"),
                ("reserve_with_private_memory", "private", "reserved"),
                ("reserve_with_shared_memory", "shared", "relay"),
            ):
                delta = sum(r[low]["wait"] - r[high]["wait"] for r in cohort["observations"]) / 64
                self.assertEqual(cohort["effects"][name]["mean_wait_saved"], delta)

    def test_independent_holdout_keeps_its_own_gates_and_sample_size(self):
        study = self.report["holdout"]
        verified = confirmation.load(relay_view.SOURCE.parent / "confirmation")
        self.assertEqual(study, confirmation.summary(verified))
        self.assertEqual((study["threshold"], study["minimum_mean_gain"]), (0.003125, 0.1))
        self.assertTrue(study["criterion_met"])
        comparisons = [m for c in study["cohorts"] for m in c["comparisons"].values()]
        self.assertEqual(len(comparisons), 8)
        for m in comparisons:
            self.assertTrue(m["passes"] and m["misses_not_increased"] and m["minimum_gain_met"])
            self.assertEqual(m["improved"] + m["tied"] + m["worse"], 256)
        self.assertNotEqual(study["protocol_commit"], self.report["initial"]["protocol_commit"])

    def test_no_active_data_or_external_requests(self):
        style, payload, script = self.document.payloads
        self.assertNotRegex(payload, r"[<>&]")
        self.assertNotRegex(script, r"\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|eval|innerHTML)\b")
        self.assertNotIn("@import", style)
        links = set()
        for t, a in self.document.elements:
            self.assertFalse(any(key.startswith("on") for key in a))
            self.assertNotIn("src", a)
            if "href" in a and not a["href"].startswith("#"):
                self.assertEqual(t, "a")
                self.assertEqual(a["rel"], "noopener noreferrer")
                links.add(a["href"])
        prefix = "https://github.com/proofnova/nodera/blob/"
        self.assertEqual(
            links,
            {
                prefix + relay.PROTOCOL + "/docs/relay-protocol.md",
                prefix + confirmation.PROTOCOL + "/docs/confirmation-protocol.md",
            },
        )
        (policy,) = [
            a["content"]
            for t, a in self.document.elements
            if t == "meta" and a.get("http-equiv") == "Content-Security-Policy"
        ]
        self.assertIn("default-src 'none'", policy)
        self.assertNotIn("unsafe", policy)
        for kind, text in [("style", style), ("script", script)]:
            digest = base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()
            self.assertIn(f"{kind}-src 'sha256-{digest}'", policy)
        hostile = "</ScRiPt><img src=x onerror=alert(1)>&__SCRIPT__"
        with patch.object(relay, "load", return_value={"example": hostile}):
            doc = Document(relay_view.render())
            self.assertEqual(doc.elements, self.document.elements)
            self.assertEqual(json.loads(doc.payloads[1])["initial"]["example"], hostile)

    def test_inconsistent_exports_from_either_study_cannot_be_published(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for study in ("relay", "confirmation"):
                folder = root / study
                folder.mkdir()
                for name in ("summary.json", "trials.csv"):
                    shutil.copyfile(relay_view.SOURCE.parent / study / name, folder / name)
            for study in ("relay", "confirmation"):
                for name in ("summary.json", "trials.csv"):
                    with self.subTest(study=study, name=name):
                        path = root / study / name
                        original = path.read_bytes()
                        path.write_bytes(original + b"0")
                        with self.assertRaises(ValueError):
                            relay_view.render(root / "relay")
                        path.write_bytes(original)

    def test_standalone_cli_matches_published_copy_and_refuses_overwrite(self):
        self.assertEqual((relay_view.SOURCE / "explorer.html").read_text(encoding="utf-8"), self.page)
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "runs" / "relay.html"
            args = [sys.executable, str(Path(relay_view.__file__).resolve()), "--out", str(output)]
            subprocess.run(args, cwd=tmp, capture_output=True, check=True)
            self.assertEqual(output.read_text(encoding="utf-8"), self.page)
            output.write_bytes(b"existing file")
            self.assertNotEqual(subprocess.run(args, cwd=tmp, capture_output=True).returncode, 0)
            self.assertEqual(output.read_bytes(), b"existing file")
