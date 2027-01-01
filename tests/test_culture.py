"""Trace actual signals through S11 across separate, independently funded worlds."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import culture, metrics
from nodera.core import Config
from nodera.engine import Engine

A, B = "a01", "a02"
BAR = [0, 0, 0, 1, 0, 1, 1, 1]
ORIGINAL = {
    "public_id": "g1.w1",
    "generation": 1,
    "origin_id": "g1.w1",
    "origin_generation": 1,
    "parent_id": None,
    "transform": None,
    "symbols": BAR,
}


def world(generation, works, turns, *, agents=2, policy="idle", condition="base", directory=None):
    return Engine(
        Config(seed=42, turns=turns, agents=agents, policy=policy, condition=condition),
        directory,
        civilization={"generation": generation, "works": works},
    )


def publish(engine, bars):
    """Each composer actually sends its own bar before submitting provenance."""
    senders = list(engine.agents)[: len(bars)]
    sources = {actor: [] for actor in senders}
    for i in range(8):
        receipts = engine.step(
            {
                actor: {"type": "signal", "to": B if actor == A else A, "symbol": bar[i]}
                for actor, bar in zip(senders, bars, strict=True)
            }
        )
        for actor in senders:
            sources[actor].append(receipts[actor]["event_id"])
    return engine.step({k: {"type": "publish", "source_event_ids": ids} for k, ids in sources.items()})


class CultureTests(unittest.TestCase):
    def test_three_generations_preserve_lineage_without_private_state_or_free_learning(self):
        with world(1, [], 10) as first:
            receipt = publish(first, [BAR])[A]
            key = receipt["result"]["work_id"]
            first.step({B: {"type": "listen", "work_id": key}})
            original = culture.collect(first)
            self.assertEqual(original["works"], [ORIGINAL])
            self.assertEqual(original["motifs"], ["000", "001", "010", "011", "101"])
            self.assertEqual(culture.collect(first), original)

        with world(2, original["works"], 4) as second:
            second.step()
            works = second.state["social"]["works"]
            inherited = next(iter(works))
            self.assertNotEqual(inherited, key)
            self.assertEqual(second.state["spent"], 0)
            for agent in second.agents.values():
                self.assertEqual(agent["balance"], 300)
                self.assertNotIn("listens", agent["social"])
                self.assertNotIn("sent", agent["social"])
            self.assertTrue(
                all("listen" in ev["data"]["available"] for ev in second.events() if ev["kind"] == "action")
            )
            # A's ID is reused. The old composer neither receives feedback nor votes.
            reply = {"type": "reply", "work_id": inherited, "transform": "reverse"}
            result = second.step({A: {"type": "listen", "work_id": inherited}, B: reply})
            self.assertEqual(result[B]["code"], "FORBIDDEN")
            self.assertTrue(result[A]["result"]["first_listen"])
            self.assertNotIn("symbols", result[A]["result"])
            self.assertEqual(second.state["queue"], [])
            new_work = second.step({A: reply})[A]
            self.assertEqual(new_work["cost"], 2)
            self.assertEqual(second.step({A: reply})[A]["cost"], 0)
            self.assertEqual(second.state["spent"], 4)
            report = metrics.summarize(second.metadata(), second.events())
            self.assertEqual(report["exchange"]["distinct_roots"], 0)
            records = {ev["event_id"]: ev for ev in second.events()}
            (source,) = records[new_work["event_id"]]["source_event_ids"]
            self.assertEqual(records[source]["kind"], "inherited_work")
            self.assertEqual(records[source]["data"]["public_id"], "g1.w1")
            (origin,) = records[source]["source_event_ids"]
            self.assertEqual(records[origin]["kind"], "heritage")
            self.assertEqual(records[origin]["readers"], ["engine"])
            carried = culture.collect(second)
            self.assertEqual(carried["inherited_works"], 1)
            self.assertEqual(carried["new_works"], 1)
            self.assertEqual(carried["remixes"], 1)
            self.assertEqual(carried["inherited_listeners"], 1)
            self.assertEqual(carried["listener_pairs"], 1)
            self.assertEqual(
                carried["works"][0],
                {
                    **ORIGINAL,
                    "public_id": "g2.w1",
                    "generation": 2,
                    "parent_id": "g1.w1",
                    "transform": "reverse",
                    "symbols": BAR[::-1],
                },
            )
            self.assertNotIn(second.run_id, json.dumps(carried))

        with world(3, carried["works"], 3) as third:
            third.step()
            parent = next(k for k, w in third.state["social"]["works"].items() if w["public_id"] == "g2.w1")
            third.step({B: {"type": "listen", "work_id": parent}})
            third.step({B: {"type": "reply", "work_id": parent, "transform": "rotate"}})
            final = culture.collect(third)
            self.assertEqual(final["remixes"], 1)
            current = final["works"][0]
            self.assertEqual((current["generation"], current["parent_id"]), (3, "g2.w1"))
            self.assertEqual((current["origin_generation"], current["origin_id"]), (1, "g1.w1"))
            self.assertEqual(current["symbols"], BAR[::-1][1:] + BAR[-1:])
            self.assertNotIn("g1.w1", [work["public_id"] for work in final["works"]])

    def test_archived_sequences_deduplicate_and_expire_without_an_audience(self):
        with world(2, [ORIGINAL], 9) as e:
            result = publish(e, [BAR])[A]
            self.assertEqual(result["cost"], 0)
            self.assertTrue(result["result"]["duplicate"])
            self.assertEqual(e.state["spent"], 8)
            rollup = culture.collect(e)
            self.assertEqual((rollup["new_works"], rollup["remixes"]), (0, 0))
            self.assertEqual(rollup["works"], [])
            self.assertEqual(rollup["motifs"], [])

    def test_reception_and_bounded_selection(self):
        n = culture.CAPACITY + 2
        with world(1, [], 10, agents=n) as e:
            bars = [list(map(int, f"{i:08b}")) for i in range(n)]
            replies = publish(e, bars)
            chosen = replies[A]["result"]["work_id"]
            e.step({B: {"type": "listen", "work_id": chosen}})
            report = culture.collect(e)
            self.assertEqual(report["new_works"], n)
            self.assertEqual(len(report["works"]), culture.CAPACITY)
            self.assertEqual(report["works"][0]["symbols"], bars[0])
            self.assertLessEqual(len(report["motifs"]), 5)
            for row in report["works"]:
                self.assertEqual(set(row), set(ORIGINAL))
                self.assertIn(row["symbols"], bars)

    def test_restore_does_not_reimport_or_double_count_plays(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "generation"
            with world(2, [ORIGINAL], 3, directory=path) as e:
                e.step()
                key = next(iter(e.state["social"]["works"]))
                listen = {"type": "listen", "work_id": key}
                e.step({A: listen})
            with Engine.resume(path) as restored:
                restored.step({A: listen, B: listen})
                report = culture.collect(restored)
                self.assertEqual((report["listener_pairs"], report["inherited_listeners"]), (2, 2))
                self.assertEqual(sum(ev["kind"] == "inherited_work" for ev in restored.events()), 1)
                self.assertEqual(report["works"], [ORIGINAL])
                self.assertEqual(restored.state["spent"], 6)

    def test_policy_can_choose_inherited_works_and_solo_cannot(self):
        with world(2, [ORIGINAL], 40, agents=4, policy="adaptive") as e:
            e.run()
            self.assertGreater(culture.collect(e)["listener_pairs"], 0)
        with world(2, [ORIGINAL], 2, condition="solo") as e:
            e.run()
            self.assertEqual(culture.collect(e)["inherited_works"], 0)
            self.assertFalse(any(ev["kind"] == "heritage" for ev in e.events()))

    def test_malformed_or_private_material_fails_before_registration(self):
        other = {**ORIGINAL, "public_id": "g1.w2", "origin_id": "g1.w2"}
        for heritage in (
            [{**ORIGINAL, "author": A}],
            [{**ORIGINAL, "event_id": "e1"}],
            [{**ORIGINAL, "symbols": BAR[:-1]}],
            [{**ORIGINAL, "symbols": [True] * 8}],
            [{**ORIGINAL, "symbols": [4] * 8}],
            [{**ORIGINAL, "symbols": "00010111"}],
            [{**ORIGINAL, "origin_generation": True}],
            [{**ORIGINAL, "public_id": "a01"}],
            [{**ORIGINAL, "parent_id": "g1.w1", "transform": "reverse"}],
            [{**ORIGINAL, "public_id": "g2.w1", "generation": 2}],
            [ORIGINAL, other],
            [ORIGINAL, {**ORIGINAL, "symbols": BAR[::-1]}],
            [
                ORIGINAL,
                {
                    **other,
                    "symbols": [0] * 8,
                    "origin_id": "g1.w1",
                    "parent_id": "g1.w1",
                    "transform": "reverse",
                },
            ],
            [ORIGINAL] * (culture.CAPACITY + 1),
        ):
            with self.subTest(heritage=heritage), world(2, heritage, 1) as e:
                with self.assertRaises(ValueError):
                    e.step()
                self.assertEqual(e.turn, 0)
                self.assertEqual(list(e.events()), [])
                self.assertFalse(e.state["social"].get("works"))
