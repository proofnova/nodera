import tempfile
import unittest
from pathlib import Path

from nodera import circuits as c
from nodera.academy import read, save
from tools import study_circuits as study

SQUARE = [(0, 0), (0, 1), (1, 1), (1, 0)]


def rows():
    return [
        dict(id=i, cities=n, order=[*range(n), 0], human_best=10.0, program=9.0)
        for i, n in enumerate(c.SIZES)
    ]


class CircuitsTests(unittest.TestCase):
    def test_closure_and_multiplicities(self):
        self.assertEqual(c.distance(SQUARE, SQUARE), 4)
        self.assertEqual(c.distance(SQUARE + [(0, 0)], SQUARE), 4)
        self.assertEqual(c.distance(SQUARE + [(0, 0)], SQUARE + [(0, 0)]), 4)
        for bad in (SQUARE[:-1], SQUARE + [(1, 0)], SQUARE[1:] + [SQUARE[1]]):
            with self.assertRaises(ValueError):
                c.distance(bad, SQUARE)

    def test_reference_search(self):
        points = SQUARE + [(0, 1)]
        order, length = c.search(points)
        self.assertEqual(length, 4)
        self.assertEqual(c.search(reversed(points)), (order, length))
        self.assertEqual(sorted(order[:-1]), list(range(5)))

    def test_observations_require_the_same_people(self):
        head = "graphID,participantID,xCoordTour,yCoordTour,tourCost\n"
        one = '0,p,"0,0,1,1,","0,1,1,0,",999\n'
        two = '1,p,"0,0,1,1,","0,1,1,0,",0\n'
        self.assertEqual(study.records(head + one + two, [SQUARE] * 2, 1), [4.0, 4.0])
        for bad in (one + one, one + two.replace(",p,", ",q,"), one, one + two.replace("0,1,1,0", "0,1")):
            with self.assertRaises(ValueError):
                study.records(head + bad, [SQUARE] * 2, 1)

    def test_ties_and_strict_majority(self):
        data = rows()
        for row in data[-3:]:
            row["program"] = 10.0 - 1e-10
        report = c.summarize(data, "a" * 40)
        self.assertTrue(report["groups"]["all"]["passed"])
        self.assertEqual(report["groups"]["B"]["ties"], 3)
        self.assertFalse(report["criterion_met"])
        data[-1]["program"] = 20.0
        self.assertFalse(c.aggregate(data[-6:])["passed"])
        data[-2]["program"] = 9.0
        self.assertEqual(c.aggregate(data[-6:])["wins"], 4)
        self.assertFalse(c.aggregate(data[-6:])["passed"])

    def test_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "Graph0.lib"
            raw.write_text("wrong")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                study.source(raw.name, study.HASHES[0], root)
            f = root / "circuits" / "summary.json"
            report = c.summarize(rows(), "a" * 40)
            save(f, report)
            self.assertTrue(c.check_summary(read(f))["criterion_met"])
            f.unlink()
            report["criterion_met"] = False
            save(f, report)
            with self.assertRaisesRegex(ValueError, "inconsistent report"):
                c.check_summary(read(f))
            data = rows()
            data[0]["order"][1] = 0
            with self.assertRaises(ValueError):
                c.summarize(data, "a" * 40)
