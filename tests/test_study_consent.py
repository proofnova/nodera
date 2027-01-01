"""The offline sharing study must detect both lost permissions and missing positive controls."""

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import study_consent as study

PUBLISHED = Path(__file__).resolve().parents[1] / "reports" / "consent" / "summary.json"


class ConsentStudyTests(unittest.TestCase):
    def test_replay_summary_with_network_blocked(self):
        with patch.dict(os.environ, {"CTX": "unrelated", "NODERA_SHARE_CONFIG": "not-a-real-path"}):
            observed = study.evaluate()
            self.assertEqual(os.environ["CTX"], "unrelated")
        self.assertEqual(observed, json.loads(PUBLISHED.read_text(encoding="utf-8")))
        self.assertEqual(observed["pairs"], 220)
        self.assertEqual(observed["pairs"], sum(observed["by_channel"].values()))
        self.assertEqual(observed["pairs"], sum(observed["by_intervention"].values()))
        self.assertEqual(observed["allowed_mock_requests"], observed["no_request_controls"])
        self.assertEqual((observed["local_only"], observed["rejected"]), (52, 168))
        self.assertEqual(
            observed["network_attempts"]
            + observed["unexpected_requests"]
            + observed["private_marker_matches"],
            0,
        )

    def test_each_route_has_a_non_sending_control_and_sensitive_batch(self):
        for kind in study.HOSTS:
            with self.subTest(kind=kind):
                cases = list(study._cases(kind, study._context(kind, "a" * 64)))
                codes = {name: code for name, _, code in cases}
                self.assertEqual(len(cases), len(codes))
                for name in ("mixed_raw_batch", "wrong_channel", "disabled"):
                    self.assertEqual(codes[name], 2)
                self.assertEqual(codes["preview"], 0)
                if kind in study.OPT_IN:
                    for name in (
                        "missing_consent",
                        "numeric_consent",
                        "string_consent",
                        "revoked",
                        "duplicate_consent",
                    ):
                        self.assertEqual(codes[name], 3)

    def test_silent_success_without_a_request_is_detected(self):
        with (
            patch.object(study.sharing, "main", return_value=0),
            self.assertRaisesRegex(AssertionError, "wrong number of transport calls"),
        ):
            study.evaluate()

    def test_sending_in_preview_is_detected_even_when_command_succeeds(self):
        original = study._operation

        def ignores_preview(parser, source, settings, case, sink):
            return original(parser, source, settings, "send" if case == "preview" else case, sink)

        with (
            patch.object(study, "_operation", ignores_preview),
            self.assertRaisesRegex(AssertionError, "preview - wrong number of transport calls"),
        ):
            study.evaluate()

    def test_canary_in_diagnostic_is_detected_and_not_echoed(self):
        original = study._operation

        def leak(*args):
            print("restricted-notebook-a")
            return original(*args)

        with (
            patch.object(study, "_operation", leak),
            self.assertRaisesRegex(AssertionError, "private marker escaped") as caught,
        ):
            study.evaluate()
        self.assertNotIn("restricted-notebook-a", str(caught.exception))

    def test_positive_acknowledgement_cannot_mask_wrong_recipient(self):
        original = study.channels._prepare

        def misdirect(*args):
            method, endpoint, headers, body, receiver, expires = original(*args)
            content = json.loads(body)
            content["recipient"] = {"id": "114"}
            return method, endpoint, headers, json.dumps(content).encode(), receiver, expires

        with (
            patch.object(study.channels, "_prepare", misdirect),
            self.assertRaisesRegex(AssertionError, "wrong recipient or message"),
        ):
            study.evaluate()


if __name__ == "__main__":
    unittest.main()
