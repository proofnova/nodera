"""Verify the six-layout comparison without downloading or storing participant records."""

import csv
import hashlib
import io
import json
import unittest
import zipfile
from collections import Counter
from contextlib import redirect_stderr
from itertools import combinations, permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.test_routes import D, length, row
from tools import study_panel as panel

ROOT = Path(__file__).resolve().parents[1]


class PanelTests(unittest.TestCase):
    def test_frozen_inputs_and_invalid_archive_never_reach_scoring(self):
        panel.check_code()
        with patch.object(panel, "PLANNER", "0" * 64), self.assertRaisesRegex(ValueError, "frozen"):
            panel.check_code()
        folder = Path(self.enterContext(TemporaryDirectory()))
        archive, output = folder / "bad.zip", folder / "report.json"
        archive.write_bytes(b"untrusted")
        with (
            patch.object(zipfile, "ZipFile", side_effect=AssertionError),
            self.assertRaisesRegex(ValueError, "pinned"),
        ):
            panel.study(archive)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            panel.main([str(archive), "--out", str(output)])
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(output.exists())
        output.write_bytes(b"keep")
        with (
            patch.object(panel, "study", side_effect=AssertionError),
            redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            panel.main([str(archive), "--out", str(output)])
        self.assertEqual(output.read_bytes(), b"keep")

    def test_best_repeated_attempt_counts_once_and_only_shared_layouts_are_sent(self):
        a, b, c = (301, 260), (301, 261), (300, 261)
        records = [
            dict(row([a, c, b], [D, a, c, b, D]), userid="1"),
            dict(row([c, b, a], [D, c, a, b, D]), userid="01"),
            dict(row([a, b, c], [D, a, b, c, D]), userid="1"),
            dict(row([a], [D, a, D]), userid="repeat"),
            dict(row([a], [D, a, D]), userid="repeat"),
            dict(row([a], [D, a]), userid="other"),
        ]
        excluded = Counter()
        layouts = panel.collect(records, excluded)
        self.assertEqual(excluded, {"open": 1})
        self.assertEqual(len(layouts), 2)
        self.assertIn(b"[[300,261],[301,260],[301,261]]", layouts)
        with patch.object(panel.routes, "score", wraps=panel.routes.score) as score:
            observed = panel.compare(layouts)
        score.assert_called_once_with((c, a, b))
        self.assertEqual(observed, [panel.Comparison(3, 2, 3, 4, 4, 4)])
        with (
            patch.object(panel, "lower_bound", return_value=5),
            self.assertRaisesRegex(ValueError, "lower bound"),
        ):
            panel.compare(layouts)

    def test_canonical_digest_order_and_fallback(self):
        sites = [((x, 190),) for x in (12, 11, 14, 2, 3, 6)]
        layouts = {
            json.dumps(s, separators=(",", ":")).encode(): panel.Attempts({"A", "B"}, 2, 10000) for s in sites
        }

        def inspect():
            with patch.object(panel.routes, "score", wraps=panel.routes.score) as score:
                panel.compare(layouts)
            return [call.args[0] for call in score.call_args_list]

        self.assertEqual(
            inspect(),
            sorted(sites, key=lambda s: hashlib.sha256(("[[%d,190]]" % s[0][0]).encode("ascii")).hexdigest()),
        )
        with patch.object(panel.hashlib, "sha256") as sha:
            sha.return_value.hexdigest.return_value = "same"
            self.assertEqual(inspect(), sorted(sites))

    def test_bound_is_safe_even_with_equal_incident_distances(self):
        points = [(301, 260), (302, 260), (302, 261), (301, 261), (298, 260), (300, 263)]
        for size in range(1, len(points) + 1):
            for sites in combinations(points, size):
                best = min(length([D, *order, D]) for order in permutations(sites))
                self.assertLessEqual(panel.lower_bound(sites), best)
        self.assertEqual(panel.lower_bound(((300, 261),)), 2)
        self.assertEqual(panel.lower_bound(((301, 260), (301, 261), (300, 261))), 4)

    def test_exact_decision_equal_weights_and_both_halves_required(self):
        def result(distances, human=100):
            return panel.aggregate(
                [panel.Comparison(150, 2, 1 + i * 11, human, d, 1) for i, d in enumerate(distances)]
            )

        self.assertTrue(result([80, 90, 100] * 2)["criterion_met"])
        self.assertFalse(result([80, 100, 100] * 2)["criterion_met"])
        self.assertFalse(result([80, 90, 130] * 2)["criterion_met"])
        self.assertFalse(result([80, 90, 140] * 2)["criterion_met"])
        mixed = result([80, 80, 80, 80, 100, 100])
        self.assertTrue(mixed["overall"]["criterion_met"])
        self.assertFalse(mixed["halves"]["B"]["criterion_met"])
        self.assertFalse(mixed["criterion_met"])
        self.assertEqual(mixed["overall"]["mean_reduction_pct"], 13.333333)
        tiny = result([10**11 - 1] * 6, human=10**11)
        self.assertEqual(tiny["overall"]["mean_reduction_pct"], 0)
        self.assertTrue(tiny["criterion_met"])
        with self.assertRaises(ValueError):
            panel.aggregate([])

    def test_archive_census_checked_before_planning_and_no_identifiers_exported(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        archive = root / "sample.zip"
        stream = io.StringIO()
        writer = csv.DictWriter(
            stream, fieldnames=("userid", "destinationpoints", "pathpoints", "numdestpoints")
        )
        writer.writeheader()
        writer.writerows([dict(userid="skipped")] * 64)
        writer.writerows([dict(row([(1, 1)], [D, (1, 1)]), userid="open")] * 26)

        def record(x, uid):
            return dict(row([(x, 3)], [D, (x, 3), D]), userid=f"hidden-key-{uid}")

        for x in range(13174):
            writer.writerow(record(x, 0))
        for x, n in enumerate((2, 2, 2, 2, 3, 12), start=13174):
            for uid in range(n):
                writer.writerow(record(x, uid))
        writer.writerows([record(13174, 0)] * 2816)
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("game_16103.csv", stream.getvalue())
        with patch.object(panel.routes, "ARCHIVE", hashlib.sha256(archive.read_bytes()).hexdigest()):
            with (
                patch.object(panel, "FREQUENCIES", {}),
                patch.object(panel, "compare", side_effect=AssertionError),
                self.assertRaisesRegex(ValueError, "census"),
            ):
                panel.study(archive)
            with patch.object(panel.routes, "score", wraps=panel.routes.score) as score:
                report = panel.study(archive)
        self.assertEqual(score.call_count, 6)
        self.assertEqual(report["overall"]["attempts"], 2839)
        self.assertEqual(report["overall"]["tied"], 6)
        self.assertEqual(report["overall"]["human_at_bound"], 6)
        self.assertEqual(report["overall"]["planner_at_bound"], 6)
        self.assertFalse(report["criterion_met"])
        self.assertNotIn("hidden-key", json.dumps(report))

    def test_published_panel_and_bands_reconcile(self):
        report = json.loads((ROOT / "reports/panel/summary.json").read_bytes())
        self.assertEqual(report["protocol_commit"], panel.PROTOCOL)
        self.assertEqual(report["archive_sha256"], panel.routes.ARCHIVE)
        self.assertEqual(report["eligible_attempts"] + sum(report["excluded"].values()), 16103)
        self.assertEqual(report["eligible_layouts"], sum(report["layout_frequencies"].values()))
        self.assertEqual(report["overall"]["attempts"], 2826)
        self.assertEqual([report["overall"][key] for key in ("shorter", "tied", "longer")], [2, 0, 4])
        self.assertEqual(report["overall"]["mean_reduction_pct"], 1.43938)
        self.assertFalse(report["criterion_met"])
        self.assertEqual(set(report["by_size"]), set(panel.routes.BANDS))
        self.assertEqual(set(report["by_identifiers"]), {"2", "3-4", "5+"})
        for name in ("halves", "by_size", "by_identifiers"):
            for key in ("attempts", "layouts", "shorter", "tied", "longer"):
                self.assertEqual(sum(b[key] for b in report[name].values()), report["overall"][key])
        for key in ("human_distance", "planner_distance", "human_at_bound", "planner_at_bound"):
            self.assertEqual(sum(b[key] for b in report["halves"].values()), report["overall"][key])
