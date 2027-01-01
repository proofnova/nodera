"""Check the frozen route protocol using synthetic coordinates and public aggregates only."""

import csv
import hashlib
import io
import json
import subprocess
import sys
import unittest
import zipfile
from collections import Counter
from contextlib import redirect_stderr
from itertools import combinations, pairwise, product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import basin, commons, inspection, loom
from tools import study_routes as study

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "reports" / "commons" / "example"
EVIDENCE = ROOT / "reports" / "evidence" / "routes.json"
D = (300, 260)


def metric(a, b):
    return sum(abs(x - y) for x, y in zip(a, b, strict=True))


def length(route):
    return sum(metric(a, b) for a, b in pairwise(route))


def reference(depot, sites):
    """Slow oracle. Rebuild and remeasure entire candidate tours at each possible reversal."""
    remaining, nearest = set(sites), [depot]
    while remaining:
        nxt = min(remaining, key=lambda p: (metric(nearest[-1], p), p))
        remaining.remove(nxt)
        nearest.append(nxt)
    nearest.append(depot)
    starts = [nearest]
    for axis in (1, 0):
        order = [depot]
        for i, line in enumerate(sorted({p[axis] for p in sites})):
            order += sorted((p for p in sites if p[axis] == line), reverse=bool(i % 2))
        starts.append([*order, depot])
    tour = min(starts, key=length)
    passes = [tour]
    for _ in range(3):
        for i, j in combinations(range(len(tour) - 1), 2):
            a, b = tour[i : i + 2]
            c, d = tour[j : j + 2]
            if {a, b}.isdisjoint({c, d}):
                trial = tour[: i + 1] + tour[i + 1 : j + 1][::-1] + tour[j + 1 :]
                if length(trial) < length(tour):
                    tour = trial
        passes.append(tour)
    return starts, passes


def row(sites, trace, count=None):
    def text(items):
        return repr([dict(x=x, y=y) for x, y in items])

    return dict(
        destinationpoints=text(sites),
        pathpoints=text(trace),
        numdestpoints=str(len(sites) if count is None else count),
    )


class RouteTests(unittest.TestCase):
    def compare(self, sites):
        start, passes = reference((0, 0), sites)
        expected = dict(route=passes[2], length=length(passes[2]), nearest=length(start[0]))
        self.assertEqual(inspection.plan((0, 0), reversed(sites)), expected)
        self.assertEqual(inspection.plan((0, 0), sites), expected)
        return [length(tour) for tour in start], [length(tour) for tour in passes]

    def test_tie_order_and_nonempty_sweeps_match_a_full_recalculation(self):
        # Gaps between occupied rows and columns must not change the sweep direction.
        grid = list(product((-4, 1, 5), (-2, 1, 6)))
        for sites in combinations(grid, 4):
            self.compare(sites)
        horizontal = [
            (7, 27),
            (9, 4),
            (26, 23),
            (7, 21),
            (11, 6),
            (16, 13),
            (5, 19),
            (15, 24),
            (8, 26),
            (13, 25),
        ]
        vertical = [
            (11, 5),
            (22, 19),
            (24, 30),
            (14, 22),
            (30, 16),
            (20, 28),
            (28, 20),
            (5, 2),
            (28, 18),
            (31, 4),
        ]
        tie = [(13, 13), (17, 31), (20, 27), (19, 21), (11, 5), (12, 4), (24, 27), (21, 29), (29, 9), (3, 18)]
        self.assertEqual(self.compare(horizontal)[0], [136, 128, 178])
        self.assertEqual(self.compare(vertical)[0], [162, 192, 144])
        self.assertEqual(self.compare(tie)[0], [168, 164, 164])

    def test_exactly_two_forward_passes_even_when_another_would_improve(self):
        sites = [
            (22, 9),
            (25, 31),
            (26, 3),
            (25, 2),
            (10, 9),
            (24, 25),
            (22, 23),
            (15, 10),
            (22, 19),
            (27, 23),
        ]
        starts, passes = self.compare(sites)
        self.assertEqual(starts, [126, 168, 204])
        self.assertEqual(passes, [126, 122, 120, 118])
        self.assertEqual(inspection.plan((0, 0), sites)["length"], 120)

    def test_minimum_maximum_and_bounded_iterables(self):
        self.assertEqual(
            inspection.plan((-1, -1), [(3, 4)]),
            dict(route=[(-1, -1), (3, 4), (-1, -1)], length=18, nearest=18),
        )
        sites = list(product(range(16), repeat=2))
        plan = inspection.plan((-1, -1), iter(sites))
        self.assertEqual(plan["route"][0], plan["route"][-1])
        self.assertEqual(plan["route"][0], (-1, -1))
        self.assertCountEqual(plan["route"][1:-1], sites)
        self.assertEqual(plan["length"], length(plan["route"]))
        self.assertEqual(plan["length"], inspection.length(plan["route"]))

        def too_many():
            for i in range(257):
                yield (i, 0)
            raise AssertionError("only the first 257 elements should be consumed")

        with self.assertRaises(ValueError):
            inspection.plan((-1, -1), too_many())

    def test_malformed_or_duplicate_points_are_rejected_before_sorting(self):
        for sites in (
            None,
            [],
            [(1, 2)] * 2,
            [(0, 0)],
            [(1, 2), None],
            [[1, 2]],
            [(1.0, 2)],
            [(False, 2)],
            [(1, 2, 3)],
            [(1,)],
            [(1, 2), ("x", 1)],
        ):
            with self.subTest(sites=sites), self.assertRaises(ValueError):
                inspection.plan((0, 0), sites)
        for depot in (None, 0, (True, 0), [0, 0], (0,), ("x", 3)):
            with self.subTest(depot=depot), self.assertRaises(ValueError):
                inspection.plan(depot, [(2, 3)])

    def test_all_24_public_collectors_follow_the_verified_design_ancestry(self):
        result = commons.verify(EXAMPLE)
        orders = {"base": tuple(range(64)), **{p.upper(): v for p, v in loom.PRIMITIVES.items()}}
        with patch.object(commons, "verify", return_value=result):
            for generation in result["timeline"]:
                villages = generation["commons"]["villages"]
                for town in villages:
                    if town["reviewed"]:
                        a, b = town["parents"]
                        orders[town["design"]] = tuple(orders[a][i] for i in orders[b])
                for town in villages:
                    order = orders[town["design"]]
                    expected = [(value % 8, value // 8) for i, value in enumerate(order) if i % 8 < 3]
                    info = inspection.inspection(EXAMPLE, town["id"], generation["generation"])
                    self.assertEqual(info["design"], town["design"])
                    self.assertEqual((info["route"][0], info["route"][-1]), ((-1, -1), (-1, -1)))
                    self.assertEqual(info["length"], length(info["route"]))
                    self.assertCountEqual(info["route"][1:-1], expected)
            self.assertEqual(inspection.inspection(EXAMPLE, len(villages)), info)
            for v, g in ((0, 1), (7, 1), (1, 0), (1, 13), (True, 2), (1, False), (1.5, 1), (1, "2")):
                with self.subTest(village=v, generation=g), self.assertRaises(ValueError):
                    inspection.inspection(EXAMPLE, v, g)

    def test_inherited_tools_and_changed_exports_are_checked_before_planning(self):
        source = ROOT / "reports/frontier/heritage"
        designs = {
            t["id"].upper(): t["order"] for t in json.loads((source / "frontier.json").read_bytes())["tools"]
        }
        config = dict(
            seed=42,
            villages=3,
            trials=12,
            drought_at=6,
            heritage=basin.heritage(source),
            charters=[dict(generation=1, rules=basin.DEFAULT)],
        )
        report = commons.simulate(config, 1)
        path = Path(self.enterContext(TemporaryDirectory())) / "commons.json"
        path.write_text(json.dumps(report))
        route = inspection.inspection(path, 1)
        order = designs[route["design"]]
        self.assertCountEqual(
            route["route"][1:-1], [(v % 8, v // 8) for i, v in enumerate(order) if i % 8 < 3]
        )
        report["timeline"][0]["commons"]["villages"][0]["design"] = "base"
        path.write_text(json.dumps(report))
        with patch.object(inspection, "plan", side_effect=AssertionError), self.assertRaises(ValueError):
            inspection.inspection(path, 1)

    def test_inspect_route_cli(self):
        command = [
            sys.executable,
            "-m",
            "nodera",
            "inspect-route",
            str(EXAMPLE),
            "--village",
            "2",
            "--generation",
        ]
        ok = subprocess.run([*command, "1"], cwd=ROOT, text=True, capture_output=True, timeout=30)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        output = json.loads(ok.stdout)
        self.assertEqual((output["generation"], output["village"], len(output["route"])), (1, 2, 26))
        invalid = subprocess.run([*command, "0"], cwd=ROOT, text=True, capture_output=True, timeout=30)
        self.assertEqual(invalid.returncode, 2)
        self.assertNotIn("Traceback", invalid.stderr)


class StudyTests(unittest.TestCase):
    def test_first_visit_scoring_ignores_detours_revisits_and_intermediate_depot_visits(self):
        a, b, c = (303, 260), (300, 265), (304, 264)
        trace = [D, (102, 90), c, c, D, a, c, b, (990, 900), a, D]
        excluded = Counter()
        item = study.extract(row([a, b, c], trace), excluded)
        self.assertEqual(item, (tuple(sorted([a, b, c])), length([D, c, a, b, D])))
        self.assertNotEqual(item[1], length(trace))
        self.assertEqual(excluded, {})

    def test_literal_parser_and_disjoint_exclusion_counts(self):
        for token in (
            "",
            "()",
            "[3]",
            "[{'x': 1, 'y': 2}, run()]",
            "[{'x': 1.2, 'y': 4}]",
            "[{'y': 1, 'x': 2}]",
            "[{'x': 1, 'y': 2}] extra",
        ):
            with self.subTest(token=token), self.assertRaises(ValueError):
                study.points(token)
        excluded = Counter()
        a, b = (3, 5), (6, 1)
        for case in (
            row([a], []),
            row([a], [a, D]),
            row([a], [D, a]),
            row([a, a], [D, a, D]),
            row([D], [D, D]),
            row([], [D, D]),
            row([(i, 1) for i in range(257)], [D, D]),
            row([a], [D, a, D], 2),
            row([a, b], [D, a, D]),
        ):
            self.assertIsNone(study.extract(case, excluded))
        self.assertEqual(excluded, dict(open=3, invalid_destinations=5, incomplete=1))

    def test_independent_rescoring_rejects_invalid_planner_results(self):
        sites = ((301, 260), (301, 262))
        path = [D, *sites, D]
        good = dict(route=path, length=6, nearest=6)
        self.assertEqual(study.score(sites), (6, 6))
        for change in (
            dict(route=[]),
            dict(route=path[:-1]),
            dict(route=[sites[0], *sites, D]),
            dict(route=[D, sites[0], sites[0], D]),
            dict(route=[D, sites[0], (301, 263), D]),
            dict(length=4),
            dict(nearest=5),
        ):
            with (
                self.subTest(change=change),
                patch.object(study, "plan", return_value=dict(good, **change)),
                self.assertRaises(ValueError),
            ):
                study.score(sites)

    def test_both_strict_decision_criteria_and_exact_zero(self):
        def criterion(lengths):
            keys = [((i, 7),) for i in range(len(lengths))]
            records = [(i, key, 20) for i, key in enumerate(keys)]
            scores = {key: (value, value) for key, value in zip(keys, lengths, strict=True)}
            return study.aggregate(records, scores)["criterion_met"]

        self.assertTrue(criterion([18, 16, 24]))
        self.assertFalse(criterion([18, 16, 20, 20]))
        self.assertFalse(criterion([18, 16, 28]))
        self.assertFalse(criterion([18, 16, 26]))  # +10%, +20%, -30% cancel exactly.

    def test_repeated_layouts_and_identifier_weighting_are_distinct(self):
        a, b = ((1, 0),), ((2, 0),)
        result = study.aggregate(
            [("repeat", a, 100), ("other", a, 40), ("repeat", b, 20)], {a: (60, 80), b: (20, 20)}
        )
        primary = result["primary"]
        self.assertEqual((primary["shorter"], primary["tied"], primary["longer"]), (1, 1, 1))
        self.assertEqual((primary["human_distance"], primary["planner_distance"]), (160, 140))
        self.assertAlmostEqual(primary["mean_reduction_pct"], -3.333333)
        self.assertEqual(result["per_identifier"], dict(identifiers=2, mean_reduction_pct=-15.0))
        self.assertEqual(result["best_per_layout"]["mean_reduction_pct"], -25.0)
        self.assertEqual(result["nearest_only"]["planner_distance"], 180)
        self.assertEqual(result["by_size"]["150+"], {"tours": 0})

    def test_all_prespecified_size_boundaries(self):
        sites = [tuple((j, 1) for j in range(n)) for n in (1, 49, 50, 99, 100, 149, 150, 256)]
        result = study.aggregate([(0, s, 4) for s in sites], {s: (4, 4) for s in sites})
        self.assertEqual(
            {k: x["tours"] for k, x in result["by_size"].items()},
            {"1-49": 2, "50-99": 2, "100-149": 2, "150+": 2},
        )

    def test_digest_checked_before_parsing_and_worker_count_checked_by_cli(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "archive.zip"
        path.write_bytes(b"untrusted data")
        with (
            patch.object(zipfile, "ZipFile", side_effect=AssertionError),
            self.assertRaisesRegex(ValueError, "pinned"),
        ):
            study.study(path, 1)
        for jobs in (0, 33):
            with (
                patch.object(
                    sys, "argv", ["study_routes", str(path), "--out", "unused", "--jobs", str(jobs)]
                ),
                redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as caught,
            ):
                study.main()
            self.assertEqual(caught.exception.code, 2)

    def test_synthetic_archive_skips_prefix_and_sends_only_unique_sorted_sites_to_workers(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "synthetic.zip"
        a, b = (301, 260), (301, 262)
        fake = row([b, a], [D, b, a, D])
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=("userid", *fake))
        writer.writeheader()
        # The prefix is deliberately unparsable as a tour.
        writer.writerows([dict(userid="prefix")] * 64)
        writer.writerow(dict(row([a], [D, a]), userid="skipped"))
        writer.writerow(dict(row([a, b], [D, a, b, D]), userid="first"))
        writer.writerows([dict(fake, userid="private-identifier")] * (16103 - 66))
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("game_16103.csv", stream.getvalue())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with patch.object(study, "ARCHIVE", digest), patch.object(study, "ProcessPoolExecutor") as workers:
            batch = workers.return_value.__enter__.return_value.map
            batch.side_effect = lambda fn, items, **kwargs: map(fn, items)
            result = study.study(path, 2)
        self.assertEqual(list(batch.call_args.args[1]), [(a, b)])
        self.assertEqual(
            result["excluded"], dict(skipped_prefix=64, open=1, invalid_destinations=0, incomplete=0)
        )
        self.assertEqual(result["primary"]["tours"], 16038)
        self.assertEqual(result["best_per_layout"]["tours"], 1)
        self.assertEqual(result["per_identifier"]["identifiers"], 2)
        self.assertNotIn("private-identifier", json.dumps(result))

    def test_checked_in_aggregate_matches_protocol_totals_and_bands(self):
        result = json.loads(EVIDENCE.read_bytes())
        protocol = (ROOT / "docs/route-protocol.md").read_text(encoding="utf-8")
        self.assertIn(study.ARCHIVE, protocol)
        self.assertEqual(
            (result["archive_sha256"], result["protocol_commit"]), (study.ARCHIVE, study.PROTOCOL)
        )
        self.assertEqual(result["source"], study.SOURCE)
        self.assertEqual(result["rows"], 16103)
        self.assertEqual(
            result["excluded"], dict(skipped_prefix=64, open=26, invalid_destinations=0, incomplete=0)
        )
        primary = result["primary"]
        self.assertEqual(primary["tours"] + sum(result["excluded"].values()), result["rows"])
        self.assertEqual((primary["shorter"], primary["tied"], primary["longer"]), (14582, 292, 1139))
        self.assertEqual(primary["mean_reduction_pct"], 17.589026)
        self.assertEqual(result["per_identifier"]["identifiers"], 164)
        self.assertEqual(result["best_per_layout"]["tours"], 13180)
        self.assertTrue(result["criterion_met"])
        for key in ("tours", "human_distance", "planner_distance", "shorter", "tied", "longer"):
            self.assertEqual(primary[key], sum(band[key] for band in result["by_size"].values()))
        weighted = sum(b["mean_reduction_pct"] * b["tours"] for b in result["by_size"].values())
        self.assertAlmostEqual(primary["mean_reduction_pct"], weighted / primary["tours"], delta=1e-6)
