"""No participant data or network access is needed for the synthetic regression tests."""

import io
import json
import os
import sys
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import study_alphabet as study

RESULT = Path(__file__).resolve().parents[1] / "reports" / "alphabet" / "summary.json"


def session():
    """Generate one artificial session with later and first presentations interleaved."""
    repeated = [0, 1, 2, 3, 4, 40, 41, 42, 43, 44]
    items = repeated * 20 + [i for i in range(120) if i not in repeated]
    lines = []
    counts = Counter()
    for n, item in enumerate(items):
        counts[item] += 1
        letter = 1 + item % 40 // 5
        step = 1 + item % 5
        shown = letter + step + item // 40 - 1
        key = int(40 <= item < 80)
        lines.append(
            f"sub700 sex0 trl{n:03} let{letter} add{step} sum{shown:03} id{item:04} "
            f"tru{key} isr{int(item in repeated)} {counts[item]:04} rsp{key} 1 01000\n"
        )
    return "".join(lines).encode("ascii")


class AlphabetTests(unittest.TestCase):
    def test_display_only_rule_covers_every_legal_input(self):
        for a, b, c in product("ABCDEFGH", "12345", "ABCDEFGHIJKLMN"):
            self.assertIs(study.solve(f"{a}+{b}={c}"), ord(c) - ord(a) == int(b))
        for invalid in ("A+1=B true", "A+1=Z", "i+2=K", "A+0=A", "A+1=B\n", True):
            with self.assertRaises(ValueError):
                study.solve(invalid)

    def test_negative_time_bad_key_overlap_inclusive_threshold_and_machine_error(self):
        rows = list(study.parse(session()))
        rows[0] = rows[0]._replace(response=11, correct=0, ms=-1)
        rows[1] = rows[1]._replace(response=1, correct=0, ms=199)
        rows[2] = rows[2]._replace(response=1, correct=0, ms=200)
        rows[3] = rows[3]._replace(ms=99999)
        rows[10] = rows[10]._replace(response=11, correct=0, ms=200)
        predictions = [study.solve(r.display()) for r in rows]
        predictions[2] = not predictions[2]
        flags = Counter()
        totals = study.score(rows, predictions, flags)
        self.assertEqual(
            flags, dict(invalid_key=2, negative_ms=1, under_200ms_nonnegative=1, excluded_from_valid=3)
        )
        self.assertEqual(
            totals,
            dict(all=[310, 309, 306], first=[120, 119, 117], later=[190, 190, 189], valid=[307, 306, 306]),
        )

    def test_malformed_missing_unknown_and_corrupted_source_data_fail_closed(self):
        raw = session()
        for old, new in (
            (b"trl001", b"trl000"),
            (b"rsp0", b"rsp10"),
            (b"rsp0", b"rspNA"),
            (b"rsp0 ", b""),
            (b"sum001", b"sum015"),
            (b"sub700", b"sub701"),
        ):
            with self.subTest(new=new), self.assertRaises(ValueError):
                study.parse(raw.replace(old, new, 1))
        with self.assertRaises(ValueError):
            study.parse(raw[raw.index(b"\n") + 1 :])
        rows = study.parse(raw)
        answers = [study.solve(r.display()) for r in rows]
        for change in (
            dict(label=1),
            dict(correct=0),
            dict(response=1),
            dict(stimulus=12),
            dict(occurrence=2),
            dict(repeated=0),
            dict(proposed=2),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                study.score([rows[0]._replace(**change), *rows[1:]], answers, Counter())
        with self.assertRaises(ValueError):
            study.score(rows[:-1], answers[:-1], Counter())
        with self.assertRaises(ValueError):
            study.score(rows, answers[:-1], Counter())

    def test_participant_weighting_and_exact_comparisons_before_rounding(self):
        view = study.summarize([(100, 100, 0), (1, 0, 1), (2, 2, 2)])
        self.assertEqual(view["vs_mean"], "tied")
        self.assertEqual(view["vs_best"], "lower")
        self.assertEqual(view["humans_at_ceiling"], 2)
        self.assertEqual([view[k] for k in ("wins", "ties", "losses")], [1, 1, 1])
        close = study.summarize([(10**10, 10**10, 10**10 - 1)])
        self.assertEqual(close["gap_pp"], 0)
        self.assertEqual(close["vs_best"], "higher")
        for empty in ([], [(1, 1, 1), (0, 0, 0)]):
            with self.assertRaises(ValueError):
                study.summarize(empty)

    def test_all_predictions_are_frozen_before_audit_and_a_tie_is_not_a_win(self):
        raw = session()
        groups = [study.parse(raw.replace(b"sub700", f"sub{i:03}".encode())) for i in range(91)]
        solve, score = study.solve, study.score
        displays = []

        def decide(display):
            displays.append(display)
            return solve(display)

        def verify(*args):
            self.assertEqual(len(displays), 28210)
            return score(*args)

        with (
            patch.object(study, "sessions", return_value=groups),
            patch.object(study, "solve", decide),
            patch.object(study, "score", verify),
        ):
            result = study.study(None)
        self.assertEqual(len(set(displays)), 120)
        self.assertFalse(result["criterion_met"])
        self.assertEqual(result["views"]["all"]["ties"], 91)
        with patch.object(study, "sessions", return_value=[groups[0]] * 91), self.assertRaises(ValueError):
            study.study(None)

    def test_archive_and_output_integrity_guards(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root / "archive.zip"
        for data in (b"not a zip", b"x" * study.SIZE, b"x" * (study.SIZE + 1)):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                study.study(path)
        target = root / "summary.json"
        target.write_text("{}", encoding="ascii")
        for flag in ("--check", "--out"):
            with (
                patch.object(study, "study", return_value={"criterion_met": False}),
                patch.object(sys, "argv", ["study_alphabet", str(path), flag, str(target)]),
                redirect_stderr(io.StringIO()),
                redirect_stdout(io.StringIO()),
                self.assertRaises(SystemExit) as error,
            ):
                study.main()
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(target.read_bytes(), b"{}")

    def test_published_aggregates_and_privacy_boundary(self):
        result = json.loads(RESULT.read_bytes())
        self.assertEqual(
            set(result),
            {
                "archive_sha256",
                "criterion_met",
                "distinct_equations",
                "participants",
                "protocol_commit",
                "schema_version",
                "source",
                "task_sha256",
                "timing_and_keys",
                "views",
            },
        )
        self.assertEqual(result["archive_sha256"], study.ARCHIVE)
        self.assertEqual(result["protocol_commit"], "746d93b5df5cdd8642ff63af9df188f146ca4338")
        self.assertEqual(result["participants"], 91)
        self.assertTrue(result["criterion_met"])
        views = result["views"]
        self.assertEqual(set(views), set(study.VIEWS))
        for view in views.values():
            self.assertEqual(view["wins"] + view["ties"] + view["losses"], 91)
            self.assertEqual(view["machine_correct"], view["rows"])
            self.assertEqual(view["humans_at_ceiling"], view["ties"])
            self.assertEqual(view["vs_best"], "tied" if view["ties"] else "higher")
            self.assertEqual(set(view), set(study.summarize([(1, 1, 1)])))
        for key in ("rows", "human_correct", "machine_correct"):
            self.assertEqual(views["all"][key], views["first"][key] + views["later"][key])
        self.assertEqual(views["all"]["human_correct"], 26981)
        self.assertEqual(views["valid"]["rows"], 28210 - result["timing_and_keys"]["excluded_from_valid"])
        self.assertEqual(views["valid"]["human_mean_pct"], 95.673853)

    @unittest.skipUnless(os.getenv("NODERA_ALPHABET_ARCHIVE"), "set NODERA_ALPHABET_ARCHIVE for full replay")
    def test_optional_real_archive_replays_exactly(self):
        self.assertEqual(study.study(os.environ["NODERA_ALPHABET_ARCHIVE"]), json.loads(RESULT.read_bytes()))


if __name__ == "__main__":
    unittest.main()
