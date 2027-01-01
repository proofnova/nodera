"""Service integration checks for mail, signals, work provenance and consent."""

import unittest

from nodera import social

BAR = list(map(int, "00010111"))


class LearningTests(unittest.TestCase):
    def test_t04_circular_benchmark(self):
        self.assertEqual(social.benchmark(BAR, 3), [0.5] + [1.0] * 7)
        self.assertEqual(social.benchmark(BAR, 1), [0.5] * 8)

    def test_online_prediction_has_no_circular_primer(self):
        memory = {}
        hits = social._play(BAR, memory)
        self.assertEqual(hits[-2:], [8, 8])
        self.assertTrue(memory["mastered"])
        self.assertEqual(memory["table"][""], [1, 0, 0, 0])
        self.assertEqual(sum(map(sum, memory["table"].values())), 64)
        self.assertEqual(social._play(BAR, memory), [8] * 8)


A, B, C = "a01", "a09", "a02"


def signal(to, symbol):
    return {"type": "signal", "to": to, "symbol": symbol}


def check(stage, peer, **kwargs):
    return {"type": "handshake", "stage": stage, "to": peer, **kwargs}


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        from nodera.core import Config
        from nodera.engine import Engine

        self.e = Engine(Config(turns=140, policy="idle"))
        self.addCleanup(self.e.close)

    def branch(self):
        self.e.run(until=4)
        answers = self.e.step({A: {"type": "fork"}})
        self.assertEqual(answers[A]["result"]["child_id"], B)
        self.assertNotIn(B, answers)
        a, b = self.e.agents[A], self.e.agents[B]
        self.assertEqual((a["balance"], b["balance"]), (148, 147))
        self.assertEqual((a["region"], b["region"]), ("sky", "river"))
        self.assertEqual(a["root_id"], b["root_id"])
        self.assertEqual(a["memory"], b["memory"])
        self.assertIsNot(a["memory"], b["memory"])

    def test_t01_branch_delay_and_ownership(self):
        self.branch()
        e = self.e
        e.run(until=103)
        self.assertNotEqual(e.agents[A]["memory"][-1], e.agents[B]["memory"][-1])
        obs = e.agents[A]["memory"][-1]
        post = {"type": "post", "observation_id": obs["event_id"]}
        early = e.step({A: post})[A]
        self.assertEqual((early["status"], early["cost"]), ("rejected", 0))
        sent = e.step({A: post})[A]["result"]
        self.assertEqual(sent["deliver_at"], 106)
        letter_id = sent["letter_id"]
        opening = {"type": "open", "letter_id": letter_id}
        results = e.step({A: post, B: opening, C: opening})
        self.assertEqual(results[C]["code"], "FORBIDDEN")
        self.assertEqual(results[A]["status"], "rejected")
        self.assertEqual(results[B]["cost"], 1)
        self.assertEqual(
            e.agents[B]["social"]["opened"][letter_id], {k: obs[k] for k in ("turn", "region", "value")}
        )
        self.assertEqual(e.step({B: opening})[B]["code"], "FORBIDDEN")
        letter = next(ev for ev in e.events() if ev["kind"] == "letter")
        self.assertEqual(letter["data"], {"sender": A, "letter_id": letter_id})

    def test_post_rejects_prebranch_and_foreign_observations(self):
        self.branch()
        before = self.e.agents[A]["memory"][0]["event_id"]
        self.e.run(until=104)
        foreign = self.e.agents[C]["memory"][-1]["event_id"]
        for ref in (before, foreign, "fabricated"):
            result = self.e.step({A: {"type": "post", "observation_id": ref}})[A]
            self.assertEqual(result["code"], "FORBIDDEN")
        self.assertNotIn("posted", self.e.agents[A]["social"])

    def publish(self):
        self.branch()
        e = self.e
        e.run(until=109)
        refs = []
        for symbol in BAR:
            refs.append(e.step({A: signal(B, symbol)})[A]["event_id"])
        result = e.step({A: {"type": "publish", "source_event_ids": refs}})[A]
        self.assertEqual(result["cost"], 2)
        return result["result"]["work_id"], refs

    def test_t02_only_real_ordered_sends(self):
        key, refs = self.publish()
        e = self.e
        deliveries = [
            (ev["turn"], ev["data"]["symbol"])
            for ev in e.events()
            if ev["kind"] == "signal" and ev["owner"] == B
        ]
        self.assertEqual(deliveries, list(zip(range(111, 119), BAR)))
        work = e.state["social"]["works"][key]
        self.assertEqual(work["symbols"], BAR)
        self.assertEqual(work["source_event_ids"], refs)
        self.assertEqual(work["public_turn"], 119)
        publish = {"type": "publish", "source_event_ids": refs}
        results = e.step({A: {**publish, "source_event_ids": refs[::-1]}, C: publish})
        self.assertEqual(results[A]["code"], "INVALID_ACTION")
        self.assertEqual(results[C]["code"], "FORBIDDEN")
        duplicate = e.step({A: publish})[A]
        self.assertTrue(duplicate["result"]["duplicate"])
        self.assertEqual(duplicate["cost"], 0)
        self.assertEqual(duplicate["result"]["work_id"], key)

    def test_t03_reply_and_private_learning(self):
        key, _ = self.publish()
        e = self.e
        listen = {"type": "listen", "work_id": key}
        reply = {"type": "reply", "work_id": key, "transform": "reverse"}
        results = e.step({C: listen, A: reply})
        self.assertEqual(results[A]["code"], "FORBIDDEN")
        heard = results[C]["result"]
        self.assertTrue(heard["first_listen"])
        self.assertTrue(heard["mastered"])
        self.assertEqual(len(heard["hits"]), 8)
        self.assertNotIn("listens", e.agents[B]["social"])
        answer = e.step({C: reply})[C]["result"]["work_id"]
        work = e.state["social"]["works"][answer]
        self.assertEqual(work["symbols"], list(map(int, "11101000")))
        self.assertEqual(work["original_id"], key)
        self.assertEqual(work["public_turn"], 121)
        results = e.step({A: {**listen, "work_id": answer}, C: listen})
        self.assertEqual(results[A]["status"], "accepted")
        self.assertTrue(results[C]["result"]["already_mastered"])
        # Reversing the reply points to the existing work; it cannot create a cycle.
        collision = e.step({A: {**reply, "work_id": answer}})[A]
        self.assertEqual(collision["cost"], 0)
        self.assertEqual(collision["result"]["work_id"], key)
        self.assertIsNone(e.state["social"]["works"][key]["original_id"])
        self.assertEqual(len(e.state["social"]["works"]), 2)
        feedback = next(ev for ev in e.events() if ev["kind"] == "feedback")
        self.assertEqual(feedback["owner"], A)
        self.assertEqual(feedback["data"]["gain"], heard["gain"])

    def test_same_turn_publication_tie_and_next_turn_visibility(self):
        e = self.e
        sources = {A: [], C: []}
        for symbol in BAR:
            result = e.step({C: signal(A, symbol), A: signal(C, symbol)})
            for actor in sources:
                sources[actor].append(result[actor]["event_id"])
        results = e.step({actor: {"type": "publish", "source_event_ids": sources[actor]} for actor in (C, A)})
        self.assertEqual((results[A]["cost"], results[C]["cost"]), (2, 0))
        self.assertEqual(results[A]["result"]["work_id"], results[C]["result"]["work_id"])
        self.assertEqual(len(e.state["social"]["works"]), 1)
        action = next(
            ev for ev in e.events() if ev["turn"] == 9 and ev["kind"] == "action" and ev["owner"] == "a03"
        )
        self.assertNotIn("listen", action["data"]["available"])

    def test_strict_signal_format(self):
        for action in (
            signal(C, True),
            signal(C, "0"),
            signal(C, [0]),
            signal(A, 0),
            signal(C, 4),
            {**signal(C, 0), "note": "extra"},
        ):
            result = self.e.step({A: action})[A]
            self.assertEqual((result["status"], result["cost"]), ("rejected", 0))
        self.assertFalse(any(ev["kind"] == "signal" for ev in self.e.events()))

    def test_t14_sealed_judgments_and_expiration(self):
        e = self.e
        e.step({A: signal(C, 2)})
        e.step({C: check("propose", A)})
        e.step({A: check("accept", C)})
        verdict = e.step({A: check("judge", C, answer=1), C: check("judge", A, answer=0)})
        for actor in (A, C):
            self.assertEqual(set(verdict[actor]["result"]), {"handshake_id"})
        self.assertFalse(any(ev["kind"] == "handshake_result" for ev in e.events()))
        e.step({A: check("propose", C)})
        delivered = [ev for ev in e.events() if ev["kind"] == "handshake_result"]
        self.assertEqual({ev["owner"] for ev in delivered}, {A, C})
        for ev in delivered:
            self.assertEqual(ev["turn"], 5)
            self.assertEqual(set(ev["data"]), {"handshake_id", "outcome"})
            self.assertEqual(ev["data"]["outcome"], "mismatch")
        duplicate = e.step({C: check("propose", A)})[C]
        self.assertEqual(duplicate["status"], "rejected")
        e.run(until=10)
        expired = [
            ev
            for ev in e.events()
            if ev["kind"] == "handshake_result" and ev["data"]["outcome"] == "deferred"
        ]
        self.assertEqual({ev["owner"] for ev in expired}, {A, C})
        self.assertFalse(e.state["social"]["checks"])
        self.assertEqual(e.step({C: check("accept", A)})[C]["status"], "rejected")

    def test_one_sided_judgment_is_deferred(self):
        e = self.e
        e.step({A: signal(C, 2)})
        e.step({C: check("propose", A)})
        e.step({A: check("accept", C)})
        e.step({A: check("judge", C, answer=1)})
        e.step({})
        result = [ev["data"]["outcome"] for ev in e.events() if ev["kind"] == "handshake_result"]
        self.assertEqual(result, ["deferred", "deferred"])

    def test_rotate_and_recommendation_are_listener_specific(self):
        key, _ = self.publish()
        e = self.e
        e.step({C: {"type": "listen", "work_id": key, "selection": "recommended"}})
        recommend = {"type": "listen", "work_id": key, "selection": "recommended"}
        results = e.step({C: recommend, A: recommend})
        self.assertEqual(results[C]["status"], "rejected")
        self.assertEqual(results[A]["status"], "accepted")
        result = e.step({C: {"type": "reply", "work_id": key, "transform": "rotate"}})
        new_key = result[C]["result"]["work_id"]
        self.assertEqual(e.state["social"]["works"][new_key]["symbols"], BAR[1:] + BAR[:1])

    def test_unaccepted_judgment_cannot_reveal_a_case_or_change_the_table(self):
        e = self.e
        e.step({A: signal(C, 3)})
        e.step({C: check("propose", A)})
        denied = e.step({A: check("judge", C, answer=0)})[A]
        self.assertEqual(denied["cost"], 0)
        self.assertFalse(any(ev["kind"] == "handshake_case" for ev in e.events()))
        e.step({A: check("accept", C)})
        e.step({A: check("judge", C, answer=1), C: check("judge", A, answer=1)})
        e.step({})
        cases = [ev["data"]["symbol"] for ev in e.events() if ev["kind"] == "handshake_case"]
        self.assertEqual(cases, [3, 3])
        outcomes = [ev["data"]["outcome"] for ev in e.events() if ev["kind"] == "handshake_result"]
        self.assertEqual(outcomes, ["match", "match"])
        self.assertEqual(sum(e.agents[C]["frequencies"][A]["3"]), 1)
