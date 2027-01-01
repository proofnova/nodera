"""Private evidence, isolated simulations, continuity and permission boundaries."""

import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from nodera import models, personal
from nodera.core import Config, Context, Reject, agent


def score(key, turn, prediction=1, actual=0, symbol=2):
    return {
        "event_id": key,
        "turn": turn,
        "prediction": prediction,
        "actual": actual,
        "correct": prediction == actual,
        "method": "local",
        "action": "wait",
        "signals": [{"sender": "a01", "symbol": symbol}],
        "cost": 0,
        "region": "river",
    }


class PersonalTests(unittest.TestCase):
    def setUp(self):
        self.world = SimpleNamespace(
            config=Config(),
            turn=50,
            state={"personal": {}, "queue": [], "social": {}},
            agents={x: agent(x, "river", 300) for x in ("a05", "a06", "a07", "a08")},
        )
        self.c = self.context("a05")
        self.a = self.c.a

    def context(self, actor):
        c = Context(self.world, actor, {i: "river" for i in self.world.agents})
        c.eid = f"action-{actor}-{self.world.turn}"
        return c

    def test_t08_sleep_preserves_order_and_authority(self):
        first = {"event_id": "obs1", "turn": 4, "region": "river", "value": 1}
        second = {**first, "event_id": "obs2", "turn": 5}
        self.a["memory"] = [first, first.copy(), second]
        self.a["social"] = {"unopened": ["l1"], "listens": {"w1": {"mastered": True}}}
        self.a["frequencies"] = {"a01": {"2": [1, 0]}}
        personal.handle(
            self.c, {"type": "schedule", "condition": "next_session", "memo": "obs1", "expires": 130}
        )
        saved = deepcopy(self.a)
        self.c.eid = "sleep-id"
        result = personal.handle(self.c, {"type": "sleep", "keep": ["obs2"]})
        self.assertEqual((result["before"], result["after"]), (3, 2))
        self.assertEqual(result["source_event_ids"], ["obs1", "obs2"])
        self.assertEqual(result["frequencies"], {"river:1": 2})
        self.assertEqual(result["keep"], ["obs1", "obs2"])
        self.assertEqual(self.a["memory"], [first, second])
        for key in ("frequencies", "social"):
            self.assertEqual(saved[key], self.a[key])
        self.assertEqual(saved["personal"]["schedules"], self.a["personal"]["schedules"])
        with self.assertRaisesRegex(Reject, "FORBIDDEN"):
            personal.handle(self.c, {"type": "sleep", "keep": ["l1"]})

    def test_t09_two_private_failures_in_32_turns(self):
        query = {"type": "dejavu", "plan": "wait", "prediction": 1, "symbol": 2}
        self.a["history"] = [score("old", 17), score("one", 18)]
        self.world.agents["a06"]["history"] = [score("private", 30)]
        first = personal.handle(self.c, query)
        self.assertFalse(first["warning"])
        self.assertTrue(first["insufficient"])
        self.a["history"].append(score("two", 48))
        result = personal.handle(self.c, query)
        self.assertTrue(result["warning"])
        self.assertEqual(result["matches"], ["one", "two"])
        self.world.agents["a06"]["history"] = []
        self.assertEqual(personal.handle(self.c, query), result)
        self.assertFalse(personal.handle(self.c, {**query, "plan": "explore"})["warning"])

    def test_t10_verified_counterexample_and_no_invented_evidence(self):
        self.a["history"] = [score("real", 33)]
        query = {"type": "mirror", "symbol": 2, "expected": 1}
        result = personal.handle(self.c, query)
        self.assertEqual(result["counterexamples"], ["real"])
        self.assertEqual(result["alternative"]["expected"], 0)
        self.assertEqual(personal.handle(self.c, {**query, "symbol": 3})["status"], "unverified")
        with self.assertRaisesRegex(Reject, "FORBIDDEN"):
            personal.handle(self.c, {**query, "evidence": ["another-agent"]})
        self.a["social"]["opened"] = {"l1": {"turn": 34, "region": "sky", "value": 0}}
        self.a["social"]["open_events"] = {"l1": "opened"}
        self.assertEqual(personal.handle(self.c, {**query, "region": "sky"})["counterexamples"], ["opened"])

    def test_t11_replay_same_decision_without_world_effects(self):
        self.a["history"] = [score("real", 48), score("second", 49, actual=1)]
        before = deepcopy(self.world.state), self.c.rng.getstate(), deepcopy(self.a["history"])
        action = {"type": "replay", "event_id": "real", "alternative": 1, "steps": 2}
        same = personal.handle(self.c, action)
        self.assertEqual(same["original"], same["alternative"])
        changed = personal.handle(self.c, {**action, "alternative": 0})
        self.assertEqual(changed["changed"], [48])
        self.assertEqual(changed["alternative"]["accuracy"], 1.0)
        self.assertEqual(changed["peer_response"], "not_evaluable")
        self.assertEqual(changed["origin"], "replay")
        self.assertEqual(before, (self.world.state, self.c.rng.getstate(), self.a["history"]))
        with self.assertRaises(Reject):
            personal.handle(self.c, {**action, "steps": 9})
        with self.assertRaisesRegex(Reject, "FORBIDDEN"):
            personal.handle(self.c, {**action, "event_id": "future"})

    def test_replay_can_abstain_without_cancelling_a_real_send(self):
        self.a["history"] = [{**score("sent", 48), "action": "signal", "cost": 1}]
        self.world.state["queue"].append({"symbol": 1, "to": "a05"})
        result = personal.handle(
            self.c, {"type": "replay", "event_id": "sent", "alternative": {"type": "wait", "prediction": 0}}
        )
        self.assertEqual(result["original"]["cost"], 1)
        self.assertEqual(result["alternative"]["cost"], 0)
        self.assertEqual(self.world.state["queue"], [{"symbol": 1, "to": "a05"}])

    def test_accuracy_regression_above_five_points_blocks_migration(self):
        with patch.object(models, "validate", side_effect=[15, 13]):
            result = personal.handle(self.c, {"type": "migrate", "target": "long"})
        self.assertEqual(result["reason"], "accuracy_drop")
        self.assertTrue(result["rollback"])
        self.assertNotIn("pending_model", self.a["personal"])

    def test_all_reminder_conditions_wait_for_next_session_and_expire(self):
        self.a["history"] = [score("scored", 30)]
        events = []

        def record(owner, kind, service, data, origin, sources, readers):
            events.append((owner, kind, service, data["schedule_id"]))
            return f"e{len(events)}"

        self.world.emit = record
        for condition, value in (("turn", 127), ("next_session", None), ("streak", 2), ("symbol", 0)):
            self.c.eid = condition
            args = {} if value is None else {"value": value}
            personal.handle(
                self.c, {"type": "schedule", "memo": "scored", "condition": condition, "expires": 127, **args}
            )
        self.a["streak"] = 3
        personal.begin(self.c)
        self.assertFalse(events)
        self.world.turn = 126
        personal.begin(self.context("a05"))
        self.assertEqual([event[3] for event in events], ["next_session", "streak"])
        self.world.turn = 127
        personal.begin(self.context("a05"))
        personal.finish(self.context("a05"))
        self.assertEqual(
            events[-2:], [("a05", "reminder", "S10", "turn"), ("a05", "expired", "S10", "symbol")]
        )

    def test_t13_synthetic_failures_are_never_evidence(self):
        self.a["history"] = [score("real", 48)]
        query = {"type": "instinct", "prediction": 1, "region": "river", "response": "local"}
        before = personal.handle(self.c, query), deepcopy(self.a["history"]), self.c.rng.getstate()
        action = {"type": "dream", "condition": "missing", "count": 8, "steps": 8}
        run = personal.handle(self.c, action)
        self.assertEqual(run["origin"], "synthetic")
        self.assertEqual(run["count"] * run["steps"], 64)
        self.assertEqual(personal.handle(self.c, action), run)
        self.assertEqual(before, (personal.handle(self.c, query), self.a["history"], self.c.rng.getstate()))
        with self.assertRaisesRegex(Reject, "FORBIDDEN"):
            personal.handle(self.c, {"type": "share_case", "failure": self.c.eid, "response": "real"})
        for key in ("count", "steps"):
            with self.assertRaises(Reject):
                personal.handle(self.c, {**action, key: 9})

    def test_t15_unverified_is_not_failed(self):
        self.a["history"] = [score("one", 30), score("two", 31)]
        before = deepcopy(self.a)
        result = personal.handle(
            self.c, {"type": "blind_spot", "plan": "signal", "assumptions": ["missing", "sender_change"]}
        )
        self.assertIn("missing", result["missing"])
        self.assertEqual(result["evidence"]["missing"], 0)
        self.assertEqual(result["experiments"][0]["condition"], "missing")
        self.assertEqual(before, self.a)

    def test_t16_external_roots_only_no_public_raw_evidence(self):
        query = {"type": "instinct", "region": "river", "prediction": 1, "response": "local"}
        self.world.agents["a08"]["root_id"] = "a05"
        for actor in self.world.agents:
            self.world.agents[actor]["history"] = [
                score(actor + "-a", 1),
                score(actor + "-b", 2, prediction=0),
                score(actor + "-private", 3),
            ]
            action = {"type": "share_case", "failure": actor + "-a", "response": actor + "-b"}
            context = self.context(actor)
            self.assertFalse(personal.handle(context, action)["duplicate"])
            self.assertTrue(personal.handle(context, action)["duplicate"])
        # No same-turn personal action can read another actor's new submission.
        self.assertTrue(personal.handle(self.c, query)["insufficient"])
        self.world.turn += 1
        c = self.context("a05")
        self.assertEqual(
            personal.handle(c, query),
            {
                "insufficient": False,
                "region": "river",
                "prediction": 1,
                "response": "local",
                "successes": 2,
                "failures": 0,
                "roots": 2,
            },
        )
        del self.world.state["personal"]["cases"]["a07-a"]
        self.assertEqual(personal.handle(c, query), {"insufficient": True})
        with self.assertRaisesRegex(Reject, "FORBIDDEN"):
            personal.handle(c, {"type": "share_case", "failure": "a06-a", "response": "a05-b"})

    def test_predictor_requires_evidence_and_uses_distinct_windows(self):
        signals = [{"sender": "a01", "symbol": 2}]
        self.assertEqual(personal.signal_prediction({"a01": {"2": [0, 1]}}, signals, 0), (0, "local"))
        self.assertEqual(personal.signal_prediction({"a01": {"2": [0, 2]}}, signals, 0), (1, "signal"))
        self.assertEqual(personal.signal_prediction({"a02": {"2": [0, 2]}}, signals, 0), (0, "local"))
        history = [0] * 24 + [1] * 8
        self.assertEqual(models.predict("short", history), 1)
        self.assertEqual(models.predict("long", history), 0)


class ContinuityTests(unittest.TestCase):
    def test_t12_isolated_conversion_and_one_charge_per_attempt(self):
        from nodera.engine import Engine

        e = Engine(Config(turns=8, policy="idle"))
        self.addCleanup(e.close)
        e.run(until=1)
        memo = e.agents["a01"]["memory"][0]["event_id"]
        e.step({"a01": {"type": "sleep", "keep": [memo]}})
        active = e.agents["a01"]
        active["learning"]["example"] = [1.0, 1]
        active["social"]["listens"] = {"w1": {"mastered": True}}
        before = active["balance"]
        ok = e.step({"a01": {"type": "migrate", "target": "long"}})["a01"]
        self.assertEqual(ok["cost"], 4)
        self.assertEqual(ok["result"]["cases"], 20)
        self.assertEqual(ok["result"]["before_hits"] - ok["result"]["after_hits"], 1)
        self.assertTrue(ok["result"]["switched"])
        self.assertEqual(e.agents["a01"]["model"], "short")
        bad = e.step({"a01": {"type": "migrate", "target": "incompatible"}})["a01"]
        self.assertEqual(bad["cost"], 4)
        self.assertFalse(bad["result"]["switched"])
        self.assertTrue(bad["result"]["rollback"])
        self.assertEqual(bad["result"]["reason"], "missing_state")
        e.step({})
        a = e.agents["a01"]
        self.assertEqual(a["balance"], before - 8)
        self.assertEqual(a["model"], "long")
        self.assertEqual(a["learning"]["example"], [1.0, 1])
        self.assertIn(memo, a["personal"]["protected"])
        self.assertTrue(a["social"]["listens"]["w1"]["mastered"])

    def test_t17_future_mail_survives_fork_migration_and_recovery(self):
        from nodera.engine import Engine

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "island"
            e = Engine(Config(turns=8, session_length=4, policy="idle"), directory=path)
            try:
                e.run(until=1)
                memo = e.agents["a01"]["memory"][0]["event_id"]
                schedule = {"type": "schedule", "memo": memo, "condition": "symbol", "value": 2, "expires": 8}
                signal = {"type": "signal", "to": "a01", "symbol": 2}
                scheduled = e.step({"a01": schedule, "a02": signal})["a01"]["result"]
                child = e.step({"a01": {"type": "fork"}})["a01"]["result"]["child_id"]
                e.step({"a01": {"type": "migrate", "target": "long"}, "a02": signal})
                self.assertFalse(any(x["kind"] == "reminder" for x in e.events()))
                e.step({"a02": signal})
            finally:
                e.close()
            e = Engine.resume(path)
            try:
                self.assertEqual(e.agents["a01"]["model"], "long")
                self.assertFalse(e.agents[child]["personal"].get("schedules"))
                rejected = e.step({"a01": schedule})["a01"]
                self.assertEqual(rejected["status"], "rejected")
                e.run()
                deliveries = [
                    (x["owner"], x["turn"], x["data"]["schedule_id"])
                    for x in e.events()
                    if x["kind"] == "reminder"
                ]
                self.assertEqual(deliveries, [("a01", 5, scheduled["schedule_id"])])
            finally:
                e.close()
