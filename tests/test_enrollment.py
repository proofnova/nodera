"""Use synthetic sessions only, in a fresh private directory for each test."""

import argparse
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import enrollment, live
from nodera.runner import exclusive
from tests.test_live import session


class EnrollmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = live.bank()

    def setUp(self):
        self.enterContext(patch.object(live, "bank", return_value=self.design))
        self.parser = argparse.ArgumentParser()
        enrollment.add_arguments(self.parser)
        self.root = Path(self.enterContext(TemporaryDirectory())) / "private-roster"
        self.roster = self.root / "roster.json"
        self.files = self.root / "sessions"
        self.response = self.root.parent / "private-response.json"
        self.initial = self.call("--init")

    def call(self, mode, *args):
        return enrollment.run(self.parser.parse_args([mode, str(self.root), *map(str, args)]))

    def record(self, position, state, *args):
        return self.call("--record", "--position", position, "--state", state, *args)

    def submit(self, position, data):
        self.response.write_text(json.dumps(data))
        self.response.chmod(0o600)
        return self.record(position, "complete", "--response", self.response, "--consented")

    def test_private_empty_roster_and_deterministic_progress(self):
        self.assertEqual(self.call("--check"), self.initial)
        self.assertEqual(self.initial["recruitment"]["invitations"], 0)
        self.assertEqual(self.initial["status"], "pending")
        self.assertIsNone(self.initial["matching_patterns_to_review"])
        for path in (self.root, self.roster, self.files):
            self.assertFalse(path.stat().st_mode & 0o077)
        with self.assertRaises(ValueError):
            self.call("--init")
        for _ in range(4):
            self.call("--invite")
        self.record(2, "declined")
        self.record(1, "incomplete")
        self.record(3, "excluded", "--reason", "prior_exposure")
        result = self.call("--check")
        self.assertEqual(
            result["recruitment"],
            dict(
                invitations=4,
                open=1,
                complete=0,
                declined=1,
                incomplete=1,
                excluded=1,
                exclusion_reasons={"prior_exposure": 1},
            ),
        )
        self.assertEqual(list(self.files.iterdir()), [])
        for row in json.loads(self.roster.read_bytes())["invitations"]:
            self.assertNotIn(row["code"], json.dumps(result))
        with self.assertRaises(ValueError):
            self.record(3, "incomplete")
        self.assertEqual(self.call("--check"), result)

    def test_open_position_requires_consent_and_only_valid_data(self):
        self.call("--invite")
        original = self.roster.read_bytes()
        data = session(self.design, 1)
        for row in (dict(data, consent=False), dict(data, name="PRIVATE"), dict(data, responses=[])):
            with self.assertRaises(ValueError):
                self.submit(1, row)
        for args in (
            (1, "complete", "--response", self.response),
            (1, "complete", "--consented"),
            (1, "declined", "--consented"),
            (1, "excluded"),
            (1, "incomplete", "--reason", "repeat"),
            (2, "declined"),
        ):
            with self.assertRaises(ValueError):
                self.record(*args)
        with self.assertRaises(ValueError):
            self.call("--check", "--position", 1)
        self.assertEqual(original, self.roster.read_bytes())
        self.assertEqual(list(self.files.iterdir()), [])

    def test_duplicate_session_or_failed_save_rolls_back(self):
        self.call("--invite")
        self.call("--invite")
        data = session(self.design, 1)
        result = self.submit(2, data)
        self.assertNotIn(data["session"], json.dumps(result))
        with self.assertRaisesRegex(ValueError, "duplicate session"):
            self.submit(1, data)
        with patch.object(enrollment, "_save", side_effect=OSError("PRIVATE")):
            with self.assertRaises(ValueError) as error:
                self.submit(1, session(self.design, 2))
            self.assertNotIn("PRIVATE", str(error.exception))
        self.assertEqual(result, self.call("--check"))
        self.assertEqual(len(list(self.files.iterdir())), 1)

    def test_rejects_changed_or_unaccounted_files_and_reordered_roster(self):
        self.call("--invite")
        self.call("--invite")
        result = self.submit(1, session(self.design, 1))
        (path,) = self.files.iterdir()
        self.assertFalse(path.stat().st_mode & 0o077)
        raw = path.read_bytes()
        path.write_bytes(raw + b" ")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.call("--check")
        path.unlink()
        with self.assertRaises(ValueError) as error:
            self.call("--check")
        self.assertNotIn(path.name, str(error.exception))
        path.symlink_to(self.response)
        with self.assertRaises(ValueError):
            self.call("--check")
        path.unlink()
        path.write_bytes(raw)
        path.chmod(0o600)
        extra = self.files / "extra"
        extra.touch()
        with self.assertRaisesRegex(ValueError, "unexpected"):
            self.call("--check")
        extra.unlink()
        self.assertEqual(self.call("--check"), result)
        roster = json.loads(self.roster.read_bytes())
        roster["invitations"].reverse()
        self.roster.write_text(json.dumps(roster))
        with self.assertRaisesRegex(ValueError, "order"):
            self.call("--check")

    def test_rejects_unsafe_inputs_and_simultaneous_writers(self):
        with exclusive(self.root):
            with self.assertRaisesRegex(ValueError, "busy") as error:
                self.call("--invite")
            self.assertNotIn(self.root.name, str(error.exception))
        self.call("--invite")
        self.response.write_text(json.dumps(session(self.design, 1)))
        self.response.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "permissions"):
            self.record(1, "complete", "--response", self.response, "--consented")
        self.response.chmod(0o600)
        other = self.response.with_suffix(".copy")
        os.link(self.response, other)
        with self.assertRaises(ValueError):
            self.record(1, "complete", "--response", self.response, "--consented")
        other.unlink()
        self.root.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "private directory"):
            self.call("--check")

    def test_first_64_in_invitation_order_and_no_peeking_or_automatic_attestation(self):
        self.call("--invite")
        self.record(1, "excluded", "--reason", "practice")
        for _ in range(64):
            self.call("--invite")
        with self.assertRaisesRegex(ValueError, "reserved"):
            self.call("--invite")
        # The last two have different IDs but identical answers and assignments.
        rows = [session(self.design, n) for n in range(63)] + [session(self.design, 126)]
        for i in reversed(range(1, 64)):
            pending = self.submit(i + 2, rows[i])
            self.assertEqual(pending["status"], "pending")
            self.assertIsNone(pending["criterion_met"])
            self.assertIsNone(pending["matching_patterns_to_review"])
            self.assertNotIn("advice", pending)
        self.assertEqual(pending["sessions"], 63)
        with patch.object(live, "analyze", wraps=live.analyze) as analyze:
            final = self.submit(2, rows[0])
            analyze.assert_called_once_with(rows, self.design)
        self.assertEqual(final["matching_patterns_to_review"], 1)
        self.assertEqual(final["status"], "complete_unverified")
        self.assertTrue(final["independent_review_required"])
        self.assertFalse(final["live_effect_established"])
        self.assertEqual(final["recruitment"]["invitations"], 65)
        self.assertEqual(final, self.call("--check"))
        for key, expected in live.analyze(rows, self.design).items():
            self.assertEqual(final[key], expected)
        with self.assertRaises(ValueError):
            self.call("--invite")
