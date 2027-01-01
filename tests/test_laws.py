"""Exercise the bounded numeric learner without using study inputs."""

import json
import math
import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import laws


def sample(c=3, a=2, b=-1):
    rows = [[[x, z], c * x**a * z**b] for x, z in ((1, 3), (2, 5), (4, 1), (6, 2), (5, 2), (2, 1))]
    return dict(train=rows[:4], validation=rows[4:], queries=[[7, 1]])


class LawsTest(unittest.TestCase):
    def test_peer_is_portable_and_recalibrated(self):
        source = laws.discover(sample())
        self.assertEqual(source["lesson"], {"version": 1, "powers_twice": [4, -2]})
        peer = laws.discover(sample(8), lesson=source["lesson"])
        self.assertEqual((peer["probes"], peer["peer"]), (1, "accepted"))
        self.assertAlmostEqual(peer["local_scale"], 8)
        self.assertAlmostEqual(peer["predictions"][0], 392)
        self.assertEqual([len(laws.candidates(i)) for i in (1, 2, 3)], [12, 168, 2196])

    def test_wrong_advice_has_a_cost_and_is_never_counted_twice(self):
        solo = laws.discover(sample())
        for other, extra in (([6, 6], 1), ([0, 1], 0)):
            peer = laws.discover(sample(), lesson={"version": 1, "powers_twice": other})
            self.assertEqual(peer["peer"], "rejected")
            self.assertEqual(peer["predictions"], solo["predictions"])
            self.assertEqual(peer["probes"], solo["probes"] + extra)

    def test_validation_vetoes_and_never_overwrites(self):
        with TemporaryDirectory() as d:
            f = Path(d) / "input.json"
            dest = Path(d) / "lesson.json"
            args = Namespace(data=f, export=dest, lesson=None, tolerance=1e-6)
            data = sample()
            data["validation"][0][1] *= 1.1
            f.write_text(json.dumps(data))
            result = laws.run(args)
            self.assertEqual((result["probes"], result["predictions"]), (168, []))
            self.assertFalse(dest.exists())
            f.write_text(json.dumps(sample()))
            self.assertTrue(laws.run(args)["exported"])
            with self.assertRaises(FileExistsError):
                laws.run(args)
            self.assertEqual(json.loads(dest.read_text()), laws.discover(sample())["lesson"])

    def test_malformations_leakage_and_ambiguous_inputs(self):
        good = {"version": 1, "powers_twice": [4, -2]}
        for lesson in (
            dict(good, version=True),
            dict(good, scale=100),
            *[
                dict(good, powers_twice=p)
                for p in ([1, True], [1, 1.0], [0, 0], [1], [7, 1], ["code", 2], None)
            ],
        ):
            with self.assertRaises(ValueError):
                laws.discover(sample(), lesson=lesson)
        for t in (0, True, math.nan, math.inf, 1.01):
            with self.assertRaises(ValueError):
                laws.discover(sample(), tolerance=t)
        for x in ([], [True, 1], [0, 1], [1, 3], [2, 1], [1, 1e40], [1, -1], [1, math.nan]):
            with self.assertRaises(ValueError):
                laws.discover(dict(sample(), queries=[x]))
        with self.assertRaises(ValueError):
            laws.discover(dict(sample(), train=[[[x, x * x], 1] for x in range(1, 5)]))
        with self.assertRaises(ValueError):
            laws.discover(dict(sample(), answers=[1]))

    def test_centered_search_matches_explicit_least_squares(self):
        for width in (1, 2, 3):
            rows = [([x, 2 + x % 3, 1 + x % 4][:width], (1 + x**1.5) * (1 + x % 5)) for x in range(1, 14)]

            def mse(p):
                scale = laws.calibrate(rows, p)
                return math.fsum(math.log(laws.predict(p, scale, x) / y) ** 2 for x, y in rows)

            p, scale = laws.best(rows)
            self.assertEqual(p, min(laws.candidates(width), key=mse))
            self.assertEqual(scale, laws.calibrate(rows, p))
