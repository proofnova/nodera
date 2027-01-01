"""Contract tests for isolated per-query inference and frozen panel learning."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from nodera import generalization as solver
from nodera import panel_learner
from tools import workshop_packets

ROOT = Path(__file__).resolve().parents[1]


def _choice(digit, rule="fixture"):
    return dict(rule=rule, output=[[digit]])


class LearnerTests(unittest.TestCase):
    def test_panel_size_and_color_generalization(self):
        t = json.loads((ROOT / "examples/panel-question.json").read_text())
        demos = [(p["input"], p["output"]) for p in t["train"]]
        desired = [[5, 3, 1], [1, 6, 2]]
        self.assertEqual(panel_learner.proposals(demos, t["query"])[0]["output"], desired)
        items = solver.proposals(demos, t["query"])
        self.assertEqual(items[0]["output"], desired)
        self.assertIn("panels", items[0]["voters"])
        self.assertEqual(panel_learner.proposals(demos + [(demos[0][0], desired)], t["query"]), [])

    def test_distinct_voters_and_order(self):
        votes = solver._vote(
            dict(
                panels=[_choice(1), _choice(1), _choice(4)],
                motifs=[_choice(2), _choice(3)],
                objects=[_choice(3), _choice(2)],
                cells=[_choice(4)],
            )
        )
        self.assertEqual([x["output"][0][0] for x in votes], [2, 3, 4])
        self.assertEqual(votes[0]["voters"], ["motifs", "objects"])
        tied = solver._vote(dict(panels=[_choice(6), _choice(1)], motifs=[_choice(3), _choice(1)]))
        self.assertEqual([x["output"][0][0] for x in tied], [1, 6, 3])

    def test_classroom_priority(self):
        t = json.loads((ROOT / "examples/lesson.json").read_text())
        demos = [(p["input"], p["output"]) for p in t["train"]]
        with patch.object(solver.panel_learner, "proposals", side_effect=RuntimeError):
            answer = solver.proposals(demos, t["query"])[0]
            self.assertEqual((answer["rule"], answer["voters"]), ("lesson/03", ["classroom"]))

    def test_bad_predictions_do_not_vote_or_mutate_another_request(self):
        demos = [([[0]], [[8]])]

        def broken(pairs, query):
            pairs[0][0][0][0] = 9
            query[0][0] = 9
            return [_choice(True)]

        def check(pairs, query):
            self.assertEqual(pairs, demos)
            self.assertEqual(query, [[1]])
            return [_choice(3), _choice(3)]

        pairs = deepcopy(demos)
        modules = dict(panels=SimpleNamespace(proposals=broken), objects=SimpleNamespace(proposals=check))
        with patch.object(solver, "LEARNERS", modules):
            results = solver._run(pairs, [[1]], [])
        self.assertEqual(demos, pairs)
        self.assertEqual(results["errors"], ["panels"])
        self.assertEqual(results["proposals"], [dict(**_choice(3), voters=["objects"])])
        for bad in ([[]], [[True]], [[1], [0, 1]], [[10]]):
            with self.assertRaises(ValueError):
                solver.proposals(demos, bad)

    def test_sampling_is_stable_and_anonymous(self):
        rows = [
            dict(split=s, task=f"private-{s}-{i}.json", cohort="other")
            for s, n in (("training", 197), ("evaluation", 87))
            for i in range(n)
        ]
        sample = workshop_packets.assignment(rows)
        self.assertEqual(sample, workshop_packets.assignment(rows[::-1]))
        self.assertEqual(len(set(sample.values())), 18)
        task = dict(
            train=[dict(input=[[3]], output=[[6]], extra="private")], test=[dict(input=[[4]], output=[[9]])]
        )
        groups = {s: {r["task"]: task for r in rows if r["split"] == s} for s in ("training", "evaluation")}
        for name, raw in workshop_packets.packets(rows, groups).items():
            packet = json.loads(raw)
            self.assertEqual(len(packet), 6)
            self.assertNotIn(b"private", raw)
            for k, entry in packet.items():
                self.assertEqual(entry, dict(train=[dict(input=[[3]], output=[[6]])], queries=[[[4]]]))
                self.assertEqual("abc"[(int(k) - 1) % 3], name)
        with self.assertRaises(ValueError):
            workshop_packets.assignment(rows[1:])
