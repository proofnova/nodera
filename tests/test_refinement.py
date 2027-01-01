"""Independent checks of the fixed-budget route search and both exploratory gates."""

import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr
from itertools import combinations, pairwise, product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import inspection, refinement
from tools import study_panel as panel
from tools import study_refinement as study


def full_cost(tour, matrix):
    return sum(matrix[a][b] for a, b in pairwise(tour))


def oracle(tour, matrix):
    """Recompute the entire candidate distance for each possible reversal and relocation."""
    while True:
        before = tour.copy()
        for i, j in combinations(range(len(tour) - 1), 2):
            if j == i + 1 or (i == 0 and j == len(tour) - 2):
                continue
            candidate = tour[: i + 1] + list(reversed(tour[i + 1 : j + 1])) + tour[j + 1 :]
            if full_cost(candidate, matrix) < full_cost(tour, matrix):
                tour = candidate
        if tour != before:
            continue
        for width in (1, 2, 3):
            for i in range(1, len(tour) - width):
                chain = tour[i : i + width]
                other = tour[:i] + tour[i + width :]
                for j in range(1, len(other)):
                    candidate = other[:j] + chain + other[j:]
                    if full_cost(candidate, matrix) < full_cost(tour, matrix):
                        tour = candidate
        if tour == before:
            return tour


class RefinementTests(unittest.TestCase):
    def test_complete_descent_matches_full_cost_oracle(self):
        rng = Random(156)
        for n in range(2, 19):
            points = rng.sample(list(product(range(10), repeat=2)), n)
            distances = [[inspection.distance(p, q) for p in points] for q in points]
            for _ in range(3):
                route = [0, *rng.sample(range(1, n), n - 1), 0]
                expected = oracle(route.copy(), distances)
                refinement._improve(route, distances)
                self.assertEqual(route, expected)
                self.assertFalse(refinement._relocate(route, distances))

    def test_sweeps_include_the_depot_and_set_aside_the_declared_return_lane(self):
        points = [(1, 1), (0, 0), (0, 1), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2)]
        expected = [
            [0, 2, 3, 5, 8, 1, 4, 6, 7, 0],
            [0, 4, 6, 7, 8, 1, 2, 3, 5, 0],
            [0, 5, 8, 3, 2, 1, 4, 6, 7, 0],
            [0, 5, 3, 8, 7, 6, 4, 1, 2, 0],
            [0, 7, 8, 6, 4, 1, 2, 3, 5, 0],
            [0, 7, 6, 8, 5, 3, 2, 1, 4, 0],
        ]
        for slot, wanted in enumerate(expected, 3):
            self.assertEqual(refinement._start(slot, points, None, None, None), wanted)

    def test_shared_incumbent_changes_only_between_waves_and_earliest_tie_wins(self):
        sites = [(i, i * i % 7) for i in range(1, 14)]
        baseline = inspection.plan((0, 0), sites)
        start, verify = refinement._start, refinement._verify
        offered = []
        checked = []

        def record_start(slot, points, distances, original, incumbent):
            offered.append((slot, incumbent.copy()))
            return start(slot, points, distances, original, incumbent)

        def record_check(route, points, distances, bound):
            cost = verify(route, points, distances, bound)
            checked.append((cost, route.copy()))
            return cost

        with (
            patch.object(refinement, "_start", side_effect=record_start),
            patch.object(refinement, "_verify", side_effect=record_check),
        ):
            result = refinement.plan((0, 0), sites)
        self.assertEqual(len(checked), 24)
        self.assertEqual(checked[0][0], baseline["length"])
        for slot, incumbent in offered:
            upto = (slot - 1) // 4 * 4
            self.assertEqual(incumbent, min(checked[: upto or 1], key=lambda item: item[0])[1])
        cost, best = min(checked, key=lambda item: item[0])
        self.assertEqual(result["route"], [([(0, 0)] + sorted(sites))[i] for i in best])
        self.assertEqual(result["length"], cost)
        self.assertEqual(result["nearest"], baseline["nearest"])
        self.assertEqual((result["waves"], result["candidates"]), (6, 24))
        self.assertEqual(result, refinement.plan((0, 0), reversed(sites)))

    def test_seeded_perturbations_match_the_frozen_candidate_order(self):
        points = list(product(range(4), repeat=2))
        distances = [[inspection.distance(a, b) for a in points] for b in points]
        incumbent = [*range(len(points)), 0]
        for slot in range(9, 25):
            with self.subTest(slot=slot):
                actual = refinement._start(slot, points, distances, incumbent, incumbent)
                rng = Random(42 + slot)
                worker = (slot - 1) % 4
                if worker == 0:
                    expected = [0]
                    remaining = set(incumbent) - {0}
                    while remaining:
                        costs = distances[expected[-1]]
                        minimum = min(costs[i] for i in remaining)
                        nxt = rng.choice(sorted(i for i in remaining if costs[i] == minimum))
                        expected.append(nxt)
                        remaining.remove(nxt)
                    expected.append(0)
                else:
                    expected = incumbent.copy()
                    for _ in range(4 if worker == 3 else worker):
                        cuts = sorted(rng.sample(range(1, len(points)), 2 if worker == 3 else 4))
                        if worker == 3:
                            left, right = cuts
                            expected[left : right + 1] = expected[left : right + 1][::-1]
                        else:
                            left, a, b, right = cuts
                            expected[left:right] = expected[b:right] + expected[a:b] + expected[left:a]
                self.assertEqual(actual, expected)
                self.assertEqual(incumbent, [*range(len(points)), 0])

    def test_small_degenerate_and_invalid_inputs(self):
        for size in (1, 2, 3, 4, 12):
            points = [(0, i) for i in range(1, size + 1)]
            result = refinement.plan((0, 0), iter(points))
            self.assertEqual(result["length"], size * 2)
            self.assertEqual(result["baseline"], result["length"])
            self.assertEqual(result["route"], inspection.plan((0, 0), points)["route"])
        for invalid in ([], [(0, 0)], [(1, 1)] * 2, [(1, False)], [(i, 1) for i in range(257)]):
            with self.assertRaises(ValueError):
                refinement.plan((0, 0), invalid)
        with patch.object(refinement, "_start", return_value=[0, 1, 1, 0]), self.assertRaises(ValueError):
            refinement.plan((0, 0), [(1, 1), (2, 1)])

    def test_invalid_budget_distance_or_path_fails_the_study(self):
        points = ((301, 260), (301, 262))
        old = panel.Comparison(2, 2, 2, 6, 6, 6)
        valid = refinement.plan(panel.routes.DEPOT, points)
        self.assertEqual(study.score(points, old), 6)
        for change in [dict(length=5), dict(route=[]), dict(waves=5), dict(candidates=23), dict(baseline=99)]:
            with (
                patch.object(refinement, "plan", return_value=dict(valid, **change)),
                self.assertRaises(ValueError),
            ):
                study.score(points, old)

    def test_both_benchmarks_required_and_threshold_is_four_of_six(self):
        rows = [panel.Comparison(20, 2, 2, 100, 100, 50)] * 6
        self.assertTrue(study.aggregate(rows, [90, 90, 100] * 2)["criterion_met"])
        fewer = study.aggregate([panel.Comparison(20, 2, 2, 101, 100, 50)] * 6, [90, 90, 90, 100, 100, 100])
        self.assertTrue(fewer["vs_human"]["criterion_met"])
        self.assertFalse(fewer["vs_planner"]["criterion_met"])
        self.assertFalse(fewer["criterion_met"])
        failure = study.aggregate([panel.Comparison(20, 2, 2, 90, 100, 50)] * 6, [80, 80, 80, 80, 90, 90])
        self.assertTrue(failure["vs_planner"]["criterion_met"])
        self.assertFalse(failure["vs_human"]["halves"]["B"]["criterion_met"])
        self.assertFalse(failure["criterion_met"])
        self.assertFalse(study.aggregate(rows, [90, 90, 90, 90, 90, 101])["criterion_met"])

    def test_frozen_source_mismatches_fail_before_search_or_output(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        source = root / "bad.zip"
        source.write_bytes(b"invalid")
        self.assertEqual(
            hashlib.sha256(study.PANEL_PATH.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), study.PANEL_SHA
        )
        with patch.object(refinement, "plan", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "pinned"):
                study.study(source)
            with patch.object(study, "PANEL_PATH", source), self.assertRaisesRegex(ValueError, "published"):
                study.study(source)
        with (
            patch.object(study, "study", side_effect=AssertionError),
            redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            study.main([str(source), "--out", str(source)])
        self.assertEqual(source.read_bytes(), b"invalid")

    def test_summary_is_aggregate_only_and_preserves_failed_baseline(self):
        result = json.loads((study.ROOT / "reports/refinement/summary.json").read_bytes())
        original = json.loads(study.PANEL_PATH.read_bytes())
        self.assertTrue(result["exploratory"])
        self.assertFalse(result["prior_criterion_met"])
        self.assertEqual(result["protocol_commit"], study.PROTOCOL)
        self.assertEqual(
            result["criterion_met"],
            result["vs_human"]["criterion_met"] and result["vs_planner"]["criterion_met"],
        )
        self.assertFalse(result["criterion_met"])
        self.assertTrue(result["vs_planner"]["criterion_met"])
        for name, counts in (("vs_planner", (5, 1, 0)), ("vs_human", (2, 0, 4))):
            total = result[name]["overall"]
            self.assertEqual(tuple(total[k] for k in ("shorter", "tied", "longer")), counts)
            self.assertEqual(total["refined_distance"], 37200)
        for label, key in (("vs_human", "human_distance"), ("vs_planner", "planner_distance")):
            part = result[label]
            self.assertEqual(part["overall"]["reference_distance"], original["overall"][key])
            for group in ["halves", "by_identifiers", "by_size"]:
                for field in ("attempts", "layouts", "shorter", "tied", "longer"):
                    self.assertEqual(sum(d[field] for d in part[group].values()), part["overall"][field])
            self.assertEqual(
                part["overall"]["refined_distance"],
                sum(d["refined_distance"] for d in part["halves"].values()),
            )
        self.assertNotRegex(json.dumps(result), r'userid|pathpoints|destinationpoints|"route"')
