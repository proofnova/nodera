"""Offline proof checks. No solver installation or human data required."""

import json
import unittest
from itertools import permutations
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nodera import tours
from tools import study_tours

ROOT = Path(__file__).resolve().parents[1]


class ToursTests(unittest.TestCase):
    def test_dual_certificate_with_disconnected_squares_and_invalid_cuts(self):
        points = [(0, 0), (1, 0), (1, 1), (0, 1), (10, 1), (11, 1), (11, 0), (10, 0)]
        unit = tours.SCALE
        cert = dict(
            degrees=[i * unit for i in (9, 10, 9, 10, 0, 1, 0, 1)], subtours=[[[0, 1, 2, 3], 18 * unit]]
        )
        self.assertEqual(tours.lower_bound(points, cert), 24)
        self.assertEqual(tours.cost(points, [0, 1, 7, 6, 5, 4, 2, 3, 0]), 24)
        for side, z in [([0, 0], 1), ([0, 8], 1), (list(range(8)), 1), ([1, 2], -1)]:
            with self.assertRaises(ValueError):
                tours.lower_bound(points, dict(cert, subtours=[[side, z]]))

    def test_corrected_bound_never_exceeds_enumerated_optimum(self):
        rng = Random(42)
        for n in range(3, 8):
            points = [(3 * i, 3 * rng.randrange(5)) for i in range(n)]
            best = min(tours.cost(points, [0, *order, 0]) for order in permutations(range(1, n)))
            for _ in range(25):
                cert = dict(
                    degrees=[rng.randrange(-8, 20) * 999999 for _ in points],
                    subtours=[[sorted(rng.sample(range(n), n - 1)), rng.randrange(1, 8000000)]],
                )
                self.assertLessEqual(tours.lower_bound(points, cert), best)

    def test_reject_repeated_open_and_noninteger_orders(self):
        for order in ([0, 1, 1, 0], [0, 2, 1, 1], [0, True, 2, 0], [0, 1, 0]):
            with self.assertRaises(ValueError):
                tours.cost([(0, 0), (1, 2), (2, 2)], order)

    def test_both_halves_required_and_ties_in_denominator(self):
        def compare(lengths):
            return tours.summarize(
                [
                    dict(
                        attempts=2,
                        identifiers=2,
                        best_recorded=100,
                        length=d,
                        sites=[0] * 150,
                        gap=d - 80,
                        lower_bound=80,
                        refined=200,
                    )
                    for d in lengths
                ]
            )

        self.assertTrue(compare([90, 90, 100] * 2)["criterion_met"])
        mixed = compare([90] * 4 + [100, 100])
        self.assertTrue(mixed["overall"]["criterion_met"])
        self.assertFalse(mixed["criterion_met"])
        self.assertEqual(mixed["halves"]["B"]["tied"], 2)
        self.assertFalse(compare([90, 90, 120] * 2)["criterion_met"])

    def test_reject_wrong_archive_before_loading_solvers(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "wrong.zip"
            path.write_bytes(b"incorrect")
            with self.assertRaisesRegex(ValueError, "pinned"):
                study_tours.generate(path, "0" * 40, 1)

    def test_public_replay(self):
        root = ROOT / "reports"
        if not (root / "tours/summary.json").exists():
            self.skipTest("source freeze precedes scoring")
        summary = tours.verify(root)
        self.assertEqual(summary["overall"]["attempts"], 2826)
        rows = json.loads((root / "tours/routes.json").read_bytes())
        self.assertEqual(len(rows), 6)
        for row in rows:
            self.assertFalse(
                {"userid", "pathpoints", "best_recorded", "attempts", "identifiers"} & row.keys()
            )
            with self.assertRaises(ValueError):
                tours.check_route(dict(row, gap=row["gap"] + 1))
