"""Check the public observations alone using synthetic example seeds."""

import json
import math
import unittest
from collections import Counter
from statistics import correlation, mean

from tools.hidden_worlds import worlds


def _fit(rows):
    """Recover both exponents by centered least squares in log space."""
    x, z, y = zip(*[(math.log(x), math.log(z), math.log(y)) for (x, z), y in rows])
    mx, mz, my = mean(x), mean(z), mean(y)
    xx = xz = zz = xy = zy = 0.0
    for u, v, w in zip(x, z, y):
        u, v, w = u - mx, v - mz, w - my
        xx += u * u
        xz += u * v
        zz += v * v
        xy += u * w
        zy += v * w
    det = xx * zz - xz * xz
    a, b = (xy * zz - zy * xz) / det, (zy * xx - xy * xz) / det
    a, b = round(2 * a) / 2, round(2 * b) / 2
    return (a, b), math.exp(my - a * mx - b * mz)


class HiddenWorldsTest(unittest.TestCase):
    def test_replay(self):
        sample = worlds("toy/orbit")
        self.assertEqual(sample[0]["source"][0], [[2.61073178, 9.56700035], 1277.83052])
        self.assertEqual(sample, worlds("toy/orbit"))
        self.assertNotEqual(sample, worlds("toy/pendulum"))
        self.assertEqual(json.loads(json.dumps(sample, allow_nan=False)), sample)

    def test_observations(self):
        sample = worlds("toy/spring")
        self.assertEqual(len(sample), 64)
        seen = set()
        for episode in sample:
            self.assertEqual(set(episode), {"source", "same", "different"})
            for rows in episode.values():
                self.assertEqual(len(rows), 24)
                axes = [[], []]
                for inputs, target in rows:
                    self.assertEqual(len(inputs), 2)
                    self.assertGreater(target, 0)
                    for value in [*inputs, target]:
                        self.assertIsInstance(value, float)
                        self.assertEqual(value, float(f"{value:.9g}"))
                    for axis, value in zip(axes, inputs):
                        self.assertTrue(0.5 <= value <= 10)
                        self.assertNotEqual(value, 1.0)
                        self.assertNotIn(value, seen)
                        seen.add(value)
                        axis.append(math.log(value / 0.5))
                for axis in axes:
                    bins = [int(24 * t / math.log(20)) for t in axis]
                    self.assertEqual(sorted(bins), list(range(24)))
                self.assertLessEqual(abs(correlation(*axes)), 0.45)

    def test_laws_and_scales(self):
        powers = {k / 2 for k in range(-6, 7) if k}
        for seed in ("toy/lever", "toy/wheel"):
            sources, others = [], []
            for episode in worlds(seed):
                fits = {name: _fit(rows) for name, rows in episode.items()}
                self.assertEqual(len({scale for _, scale in fits.values()}), 3)
                for role, ((a, b), scale) in fits.items():
                    self.assertIn(a, powers)
                    self.assertIn(b, powers)
                    self.assertTrue(0.2 - 1e-8 <= scale <= 10 + 1e-8)
                    for (x, z), y in episode[role]:
                        self.assertTrue(math.isclose(y, scale * x**a * z**b, rel_tol=1e-8))
                source, other = fits["source"][0], fits["different"][0]
                self.assertEqual(source, fits["same"][0])
                self.assertNotEqual(source[0], other[0])
                self.assertNotEqual(source[1], other[1])
                self.assertNotEqual(source, other[::-1])
                self.assertNotEqual(source, (-other[0], -other[1]))
                sources.append(source)
                others.append(other)

            self.assertTrue(set(sources).isdisjoint(others))
            for laws in (sources, others):
                self.assertEqual(len(set(laws[:32])), 32)
                self.assertCountEqual(laws[:32], laws[32:])
                for axis in zip(*laws[:32]):
                    counts = Counter(axis)
                    self.assertEqual(set(counts), powers)
                    self.assertEqual(set(counts.values()), {2, 3})
