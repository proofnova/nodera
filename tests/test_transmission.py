"""Transmission must be reproducible and a validation veto must block publication."""

import csv
import io
import json
import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import academy, adaptive, laws, transmission
from tools.study_transmission import replay

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class TransmissionTests(unittest.TestCase):
    def test_registered_score_and_replay(self):
        results = transmission.verify(ROOT / "reports")
        self.assertEqual(results["saved_probes"], 5711)
        self.assertEqual(results["incompatible_overhead"], 31)
        for name, raw in replay().items():
            self.assertEqual(
                raw, (ROOT / "reports" / "transmission" / name).read_bytes().replace(b"\r\n", b"\n")
            )

    def test_inconsistent_cost_rule_or_coverage(self):
        text = (ROOT / "reports/transmission/trials.csv").read_text()
        rows = list(csv.DictReader(io.StringIO(text)))
        for changes in (
            dict(match="rejected"),
            dict(same_probes=2),
            dict(different_solo_rule="8|3"),
            dict(different_correct=9),
            dict(episode=0),
            dict(source_rule="1|2"),
        ):
            f = io.StringIO()
            out = csv.DictWriter(f, fieldnames=transmission.COLUMNS)
            out.writeheader()
            out.writerows([dict(rows[0], **changes), *rows[1:]])
            with self.assertRaises(ValueError):
                transmission.recount(f.getvalue())
        for invalid in ("", text + text, text[: text.rfind("\n", 0, -1)]):
            with self.assertRaises(ValueError):
                transmission.recount(invalid)

    def test_examples_and_transfer(self):
        def example(name):
            return academy.read(EXAMPLES / f"rule-{name}.json")

        donor = laws.discover(example("donor"))
        lesson = donor["lesson"]
        self.assertEqual(lesson, {"version": 1, "powers_twice": [4, 2]})
        for name, peer, predicted in (("recipient", "accepted", 225), ("mismatch", "rejected", 225)):
            data = example(name)
            exact = laws.discover(data, lesson=lesson)
            noisy = adaptive.assess(data, lesson, 0.05)
            self.assertEqual(exact["peer"], peer)
            self.assertAlmostEqual(exact["predictions"][0], predicted)
            self.assertEqual(exact["lesson"], noisy["lesson"])
            self.assertEqual(noisy["peer"], "selected" if peer == "accepted" else peer)
        self.assertEqual(adaptive.assess(example("noisy"), None, 0.05)["peer"], "absent")

    def test_validation_can_veto_an_accepted_prior_and_export(self):
        with TemporaryDirectory() as d:
            lesson = Path(d) / "rule.json"
            academy.save(lesson, dict(version=1, powers_twice=[4, 2]))
            data = EXAMPLES / "rule-noisy.json"
            dest = Path(d) / "export.json"
            args = Namespace(data=data, lesson=lesson, export=dest, max_error=0.01)
            result = adaptive.run(args)
            self.assertEqual(
                (result["peer"], result["status"], result["predictions"]), ("selected", "abstained", [])
            )
            self.assertNotIn("lesson", result)
            self.assertFalse(dest.exists())
            args.max_error = 0.05
            self.assertEqual(adaptive.run(args)["penalty"], result["penalty"])
            self.assertEqual(json.loads(dest.read_bytes()), academy.read(lesson))
            with self.assertRaises(FileExistsError):
                adaptive.run(args)
            for forbidden in (None, True, {"version": 1, "powers_twice": [4, 2], "raw": "hidden"}):
                academy.save(Path(d) / "bad.json", forbidden)
                args.lesson = Path(d) / "bad.json"
                with self.assertRaises(ValueError):
                    adaptive.run(args)
                args.lesson.unlink()

    def test_scale_is_local_and_queries_do_not_influence_the_fit(self):
        data = academy.read(EXAMPLES / "rule-mismatch.json")
        first = adaptive.assess(data, None, 0.001)
        other = adaptive.assess(dict(data, queries=[[3, 11]]), None, 0.001)
        self.assertEqual(first["lesson"], other["lesson"])
        self.assertAlmostEqual(other["local_scale"], 3)
        self.assertAlmostEqual(other["predictions"][0], 1089)
        for limit in (0, True, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                adaptive.assess(data, None, limit)
