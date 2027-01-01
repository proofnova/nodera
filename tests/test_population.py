"""Population, indexed choice and world-stream compatibility at scale."""

import unittest
from collections import Counter
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from nodera import scenario, social
from nodera.core import Config, stream
from nodera.engine import Engine, Environment, unexplored_turn


def eager_world(config):
    """Reference order of draws used in 0.2.0, for small test worlds only."""
    rng = stream(config.seed, "world", 0)
    sky, river = {}, {}
    for t in range(-127, config.turns + 1):
        sky[t] = rng.randrange(2)
        if t in (-127, -126, 1, 2):
            value = rng.randrange(2)
        else:
            value = sky[t - 2] ^ (rng.random() < 0.1)
        river[t] = scenario.overrides(t, "river", value) if config.policy == "t18" else value
    return {"sky": sky, "river": river}


class EnvironmentTests(unittest.TestCase):
    def test_history_before_prehistory_cannot_wrap_to_latest_observation(self):
        world = Environment(Config(turns=3))
        world.read("river", 3)
        state = world.rng.getstate()
        for region in ("sky", "river"):
            with self.subTest(region=region), self.assertRaises(ValueError):
                world.read(region, -128)
        self.assertEqual(world.rng.getstate(), state)

    def test_left_to_right_and_random_access_match_original_world(self):
        for config in (Config(seed=-11, turns=75), Config(seed=0), scenario.configuration()):
            with self.subTest(config=config):
                reference = eager_world(config)
                world = Environment(config)
                for t in (-127, -126, 0, 1, 2, 3, 44, config.turns):
                    self.assertEqual(world.read("river", t), reference["river"][t])
                draws = world.rng.getstate()
                for region in ("sky", "river"):
                    for t in reversed(reference[region]):
                        self.assertEqual(world.read(region, t), reference[region][t])
                self.assertEqual(world.rng.getstate(), draws)

    def test_trillion_turn_horizon_only_materializes_the_consumed_prefix(self):
        horizon = 10**12
        with Engine(Config(turns=horizon, agents=2, policy="idle")) as e:
            self.assertEqual([len(data) for data in e.world.data.values()], [0, 0])
            e.run(until=3)
            self.assertEqual([len(data) for data in e.world.data.values()], [131, 131])
            self.assertEqual(e.turn, 3)
            self.assertTrue(e.active)
            e.stop()
        known = {-127, -126, 0, 55, horizon - 1, horizon}
        rng = Random(11)
        for _ in range(100):
            sampled = unexplored_turn(rng, horizon, known)
            self.assertTrue(-127 <= sampled < horizon)
            self.assertNotIn(sampled, known)

    def test_rank_sampling_matches_materialized_complement_and_rng_consumption(self):
        samples = Random(62)
        for turn in (1, 2, 12, 128, 500, 10_000):
            past = range(-127, turn)
            for count in (0, 1, 32, min(128, len(past) - 1)):
                known = set(samples.sample(past, count)) | {-128, turn, turn + 1}
                original = [t for t in past if t not in known]
                actual, expected = Random(19), Random(19)
                for _ in range(32):
                    self.assertEqual(unexplored_turn(actual, turn, known), expected.choice(original))
                self.assertEqual(actual.getstate(), expected.getstate())


class PopulationTests(unittest.TestCase):
    def test_full_population_can_branch_once_without_joining_the_same_turn(self):
        for invalid in (0, 1025, True, 1.5):
            with self.subTest(agents=invalid), self.assertRaises(ValueError):
                Config(agents=invalid)
        count = 1024
        with Engine(Config(turns=2, agents=count, budget=16, policy="idle")) as e:
            roots = set(e.agents)
            self.assertEqual(Counter(a["region"] for a in e.agents.values()), {"sky": 512, "river": 512})
            first = e.step({key: {"type": "fork"} for key in roots})
            self.assertEqual(set(first), roots)
            self.assertEqual(len(e.agents), 2 * count)
            self.assertEqual(e.state["spent"], 5 * count)
            for key, result in first.items():
                child = e.agents[result["result"]["child_id"]]
                parent = e.agents[key]
                self.assertEqual((parent["balance"], child["balance"]), (6, 5))
                self.assertEqual((child["root_id"], child["parent_id"]), (key, key))
                self.assertNotEqual(child["region"], parent["region"])
                self.assertIsNot(child["memory"], parent["memory"])
                self.assertNotIn("pending", child)
            second = e.step({key: {"type": "fork"} for key in e.agents})
            self.assertEqual(len(second), count * 2)
            self.assertTrue(all(row["status"] == "rejected" and row["cost"] == 0 for row in second.values()))
            self.assertEqual(len(e.agents), 2 * count)
            self.assertEqual(sum(e.metadata()["balances"].values()) + e.state["spent"], count * 16)
            self.assertEqual(sum(len(a["history"]) for a in e.agents.values()), count)

    def test_indexed_peer_selection_matches_the_sorted_nonself_list(self):
        with Engine(Config(agents=1024, turns=1, policy="idle")) as e:
            directory = social.Directory(e.agents, e.state["social"], 1)
            for actor in ("a01", "a09", "a99", "a100", "a512", "a1024"):
                previous = sorted(k for k in e.agents if k != actor)
                actual, expected = Random(71), Random(71)
                for _ in range(128):
                    self.assertEqual(directory.choose_other(actor, actual), expected.choice(previous))
                self.assertEqual(actual.getstate(), expected.getstate())

    def test_shared_index_excludes_own_lineage_and_current_turn_for_each_reader(self):
        with Engine(Config(agents=4, turns=3, policy="idle")) as e:
            child = e.step({"a01": {"type": "fork"}})["a01"]["result"]["child_id"]
            query = {"type": "instinct", "region": "sky", "prediction": 1, "response": "local"}
            e.state["personal"]["cases"] = {
                str(i): {
                    "region": "sky",
                    "prediction": 1,
                    "response": "local",
                    "root": root,
                    "success": hit,
                    "published": turn,
                }
                for i, (root, hit, turn) in enumerate(
                    (("a01", True, 1), ("a01", True, 1), ("a02", False, 1), ("a03", True, 2))
                )
            }
            first = e.step({key: query for key in e.agents})
            for key in ("a01", child, "a02"):
                self.assertEqual(first[key]["result"], {"insufficient": True})
            self.assertEqual(first["a04"]["result"]["successes"], 2)
            self.assertEqual(first["a04"]["result"]["failures"], 1)
            following = e.step({key: query for key in e.agents})
            for key, expected in (
                ("a01", (2, 1, 1)),
                (child, (2, 1, 1)),
                ("a02", (2, 3, 0)),
                ("a03", (2, 2, 1)),
                ("a04", (3, 3, 1)),
            ):
                result = following[key]["result"]
                self.assertEqual((result["roots"], result["successes"], result["failures"]), expected)

    def test_resume_020_checkpoint_rebuilds_directory_and_environment(self):
        cfg = Config(agents=3, turns=8, policy="idle", session_length=3)
        signal = {"type": "signal", "to": "a02", "symbol": 2}
        propose = {"type": "handshake", "stage": "propose", "to": "a01"}
        accept = {"type": "handshake", "stage": "accept", "to": "a02"}
        actions = [
            {"a01": signal, "a02": {"type": "explore"}},
            {"a02": propose, "a03": {"type": "fork"}},
            {"a01": accept},
            {
                "a01": {"type": "handshake", "stage": "judge", "to": "a02", "answer": 1},
                "a02": {"type": "handshake", "stage": "judge", "to": "a01", "answer": 0},
            },
            {"a04": {"type": "explore"}},
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy"
            with Engine(cfg, path, run_id="resume") as e:
                e.state["version"] = "0.2.0"
                for frame in actions[:3]:
                    e.step(frame)
            with Engine.resume(path) as resumed, Engine(cfg, run_id="resume") as reference:
                self.assertEqual(resumed.metadata()["engine_version"], "0.2.0")
                self.assertEqual(resumed.turn, 3)
                for frame in actions[3:]:
                    resumed.step(frame)
                for frame in actions:
                    reference.step(frame)
                resumed.run()
                reference.run()
                self.assertEqual(list(resumed.events()), list(reference.events()))
                self.assertEqual(resumed.metadata()["balances"], reference.metadata()["balances"])
                outcomes = [
                    ev["data"]["outcome"] for ev in resumed.events() if ev["kind"] == "handshake_result"
                ]
                self.assertEqual(outcomes, ["mismatch", "mismatch"])
