"""Follow a real founding cohort's ledger, then exercise the protocol's decision boundaries."""

import unittest
from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import Mock

from nodera import inquiry
from nodera.core import COST, Config
from nodera.engine import Engine


def founders():
    return inquiry.found(42, 1, "inherit", {"rules": [], "works": []})


class InquiryLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = Config(seed=42, agents=12, turns=96)
        with Engine(config, civilization=founders()) as engine:
            cls.roots = engine.run()["roots"]
            cls.stats = engine.state["civilization"]["stats"]
            cls.events = {event["event_id"]: event for event in engine.events()}
        cls.kinds = defaultdict(list)
        for event in cls.events.values():
            cls.kinds[event["kind"]].append(event)

    def source(self, event, kind):
        refs = [self.events[key] for key in event["source_event_ids"]]
        matches = [ref for ref in refs if ref["kind"] == kind]
        self.assertEqual(len(matches), 1, (event["event_id"], kind))
        return matches[0]

    def test_two_independent_paid_dreams_per_collaboration(self):
        self.assertTrue(self.kinds["joint_dream"])
        self.assertEqual(self.stats["dreams"], len(self.kinds["joint_dream"]))
        for joint in self.kinds["joint_dream"]:
            invitation = self.source(joint, "dream_invitation")
            self.assertLess(invitation["turn"], joint["turn"])
            authors = []
            for event in (invitation, joint):
                action = self.source(event, "action")
                self.assertEqual(event["origin"], "synthetic")
                self.assertEqual((action["owner"], action["turn"]), (event["owner"], event["turn"]))
                self.assertEqual(action["service_id"], "S06")
                self.assertEqual(action["data"]["action"]["type"], "dream")
                self.assertEqual(action["data"]["status"], "accepted")
                self.assertEqual(action["data"]["cost"], COST["dream"])
                authors.append(self.roots[action["owner"]])
            self.assertEqual(len(set(authors)), 2)
            self.assertEqual(authors, joint["data"]["authors"])
            first, second = invitation["data"]["errors"], joint["data"]["errors"]
            self.assertEqual(joint["data"]["combined"], [a + b for a, b in zip(first, second, strict=True)])

        self.assertTrue(self.kinds["hypothesis"])
        for proposal in self.kinds["hypothesis"]:
            dream = self.source(proposal, "joint_dream")["data"]
            self.assertIsNone(dream["reviewing"])
            self.assertEqual(proposal["origin"], "synthetic")
            self.assertEqual(proposal["data"]["trials"], 0)
            self.assertEqual(proposal["data"]["authors"], dream["authors"])
            self.assertEqual(proposal["data"]["meaning"], dream["combined"].index(min(dream["combined"])))

    def test_only_one_independent_forecast_per_word_and_turn(self):
        proposals = {e["data"]["id"]: e for e in self.kinds["hypothesis"]}
        seen = set()
        for event in self.kinds["rule_forecast"]:
            vote = event["data"]
            target = vote["word"], vote["turn"]
            self.assertNotIn(target, seen)
            seen.add(target)
            claim = proposals[vote["id"]]
            self.assertEqual(vote["word"], claim["data"]["word"])
            self.assertGreater(event["turn"], claim["turn"])
            self.assertEqual(vote["turn"], event["turn"])
            self.assertEqual(vote["root"], self.roots[event["owner"]])
            self.assertNotIn(vote["root"], claim["data"]["authors"])
            signal = self.source(event, "signal")
            self.assertEqual((signal["service_id"], signal["origin"]), ("S13", "observed"))
            self.assertEqual((signal["turn"], signal["owner"]), (event["turn"], event["owner"]))
            glyph = claim["data"]["word"].index(str(signal["data"]["symbol"]))
            self.assertEqual(vote["glyph"], glyph)
            self.assertEqual(vote["prediction"], glyph ^ claim["data"]["meaning"])

    def test_evidence_is_scored_against_the_next_real_observation(self):
        scored = []
        for evidence in self.kinds["rule_evidence"]:
            forecast = self.source(evidence, "rule_forecast")
            score = self.source(evidence, "score")
            observation = self.source(score, "observation")
            for event in (evidence, score, observation):
                self.assertEqual(event["origin"], "observed")
                self.assertEqual(event["owner"], forecast["owner"])
                self.assertEqual(event["turn"], forecast["turn"] + 1)
            self.assertEqual(score["data"]["turn"], forecast["turn"])
            self.assertEqual(observation["data"]["region"], "river")
            actual = observation["data"]["value"]
            self.assertEqual(score["data"]["actual"], actual)
            self.assertEqual(evidence["data"]["hit"], forecast["data"]["prediction"] == actual)
            for key in ("id", "root"):
                self.assertEqual(evidence["data"][key], forecast["data"][key])
            scored.append(forecast["event_id"])
        self.assertCountEqual(scored, [e["event_id"] for e in self.kinds["rule_forecast"]])

    def test_adoption_requires_both_glyphs_and_a_quorum_of_real_witnesses(self):
        self.assertTrue(self.kinds["rule_accepted"])
        for event in self.kinds["rule_accepted"]:
            rule = event["data"]
            evidence = [self.events[key] for key in event["source_event_ids"]]
            self.assertEqual(len(evidence), 12)
            self.assertEqual(rule["trials"], len(evidence))
            self.assertTrue(
                all(e["kind"] == "rule_evidence" and e["data"]["id"] == rule["id"] for e in evidence)
            )
            votes = [self.source(e, "rule_forecast")["data"] for e in evidence]
            self.assertEqual(len({v["turn"] for v in votes}), 12)
            self.assertEqual({v["glyph"] for v in votes}, {0, 1})
            self.assertEqual(rule["roots"], len({v["root"] for v in votes}))
            self.assertGreaterEqual(rule["roots"], 2)
            self.assertEqual(rule["support"], sum(e["data"]["hit"] for e in evidence))
            self.assertGreaterEqual(rule["support"], 10)

    def test_live_use_and_shadow_counts_share_the_same_decisions(self):
        accepted = {e["data"]["id"]: e for e in self.kinds["rule_accepted"]}
        river = [e for e in self.kinds["score"] if e["data"]["region"] == "river"]
        early = [e for e in river if e["data"]["turn"] <= 24]
        used = [e for e in river if "rule" in e["data"]]
        self.assertTrue(any(e["data"]["prediction"] != e["data"]["without_rule"] for e in used))
        for event in used:
            action = self.source(event, "action")
            verdict = accepted[event["data"]["rule"]]
            self.assertGreater(action["turn"], verdict["turn"])
            rule = verdict["data"]
            symbols = (str(s["symbol"]) for s in event["data"]["signals"])
            glyph = next(rule["word"].index(s) for s in symbols if s in rule["word"])
            self.assertEqual(action["data"]["prediction"], glyph ^ rule["meaning"])
            self.assertEqual(action["data"]["method"], "community")
            for field in ("rule", "prediction", "without_rule"):
                self.assertEqual(action["data"][field], event["data"][field])

        def hits(rows, key="prediction"):
            return sum(e["data"][key] == self.source(e, "observation")["data"]["value"] for e in rows)

        self.assertEqual(self.stats["signals"], len(self.kinds["signal"]))
        self.assertEqual((self.stats["trials"], self.stats["hits"]), (len(river), hits(river)))
        self.assertEqual((self.stats["early_trials"], self.stats["early_hits"]), (len(early), hits(early)))
        self.assertEqual((self.stats["used"], self.stats["correct"]), (len(used), hits(used)))
        self.assertEqual(self.stats["without_rule_hits"], hits(used, "without_rule"))


def descendant(indices, *, shifted=False):
    """Certify the founders' original convention, before any reversal."""
    base = founders()
    rules = []
    for i in indices:
        word = base["words"][i]
        meaning = word.index(base["alphabets"][i][0])
        rules.append(
            dict(
                id=f"g1.h{i + 1}",
                word=word,
                meaning=meaning,
                state="accepted",
                support=12,
                trials=12,
                roots=2,
            )
        )
    return inquiry.found(42, 2, "inherit", {"rules": rules, "works": []}, shifted=shifted)


def send(alphabet, bit, *receivers):
    return {
        f"a{i:02}": dict(type="signal", to=receiver, symbol=int(alphabet[bit]))
        for i, receiver in enumerate(receivers, 1)
    }


class InquiryBoundaryTests(unittest.TestCase):
    def test_rejection_at_nine_and_adoption_at_ten_real_hits(self):
        for hits, state in ((9, "rejected"), (10, "accepted")):
            with self.subTest(hits=hits):
                # Only the second dialect is known. Two authors first learn the other one.
                society = descendant([1])
                alphabet = society["alphabets"][0]
                with Engine(Config(agents=8, turns=20, policy="idle"), civilization=society) as engine:
                    engine.world.read = lambda region, turn: turn % 2
                    for turn in range(1, 4):
                        engine.step(send(alphabet, turn % 2, "a05", "a06"))
                    engine.step()
                    for author in ("a05", "a06"):
                        engine.step({author: dict(type="dream", condition="missing")})
                    self.assertEqual(society["stats"]["proposals"], 1)
                    self.assertFalse(society["discoveries"])
                    # Each send is read one turn later and scored two turns later.
                    for i in range(12):
                        bit = (engine.turn + 1) % 2
                        engine.step(send(alphabet, bit ^ int(i >= hits), ("a07", "a08")[i % 2]))
                    engine.step()
                    self.assertFalse(society["discoveries"])
                    engine.step()
                (verdict,) = society["discoveries"]
                self.assertEqual((verdict["support"], verdict["state"]), (hits, state))
                self.assertEqual(verdict["word"] in society["active"], state == "accepted")
                self.assertEqual(society["stats"]["used"], 0)

    def shifted_window(self, receivers, *, varying=True):
        society = descendant([0, 1], shifted=True)
        with Engine(Config(agents=8, turns=14, policy="idle"), civilization=society) as engine:
            engine.world.read = lambda region, turn: turn % 2 if varying else 0
            for turn in range(1, 13):
                bit = turn % 2 if varying else 0
                actions = send(society["alphabets"][0], bit, *receivers)
                if 5 <= turn <= 11:
                    for actor in ("a05", "a06"):
                        actions[actor] = dict(type="dream", condition="missing")
                engine.step(actions)
            engine.step()
            self.assertFalse(society["discoveries"])
            engine.step()
            return society, list(engine.events())

    def test_challenge_requests_an_independent_check_before_retiring_a_stale_rule(self):
        society, events = self.shifted_window(("a05", "a06", "a07"))
        challenges = [e for e in events if e["kind"] == "dream_audit" and e["data"]["challenged"]]
        self.assertTrue(challenges)
        for challenge in challenges:
            self.assertEqual(challenge["origin"], "synthetic")
            (check,) = [
                e
                for e in events
                if e["kind"] == "rule_forecast" and challenge["event_id"] in e["source_event_ids"]
            ]
            self.assertGreater(check["turn"], challenge["turn"])
            self.assertEqual(check["owner"], "a07")
        (verdict,) = society["discoveries"]
        self.assertEqual((verdict["state"], verdict["support"]), ("retired", 0))
        self.assertNotIn(verdict["word"], society["active"])
        self.assertEqual(len([e for e in events if e["kind"] == "rule_evidence"]), 12)

    def test_twelve_misses_are_insufficient_without_two_roots_and_both_glyphs(self):
        for receivers, varying in ((("a05",), True), (("a05", "a06"), False)):
            with self.subTest(receivers=receivers):
                society, events = self.shifted_window(receivers, varying=varying)
                votes = [e["data"] for e in events if e["kind"] == "rule_evidence"]
                self.assertEqual(len(votes), 12)
                self.assertFalse(any(v["hit"] for v in votes))
                self.assertEqual(len(society["active"]), 2)
                self.assertFalse(society["discoveries"])

    def test_synthetic_score_cannot_become_a_real_vote(self):
        society = descendant([0])
        word, claim = next(iter(society["active"].items()))
        context = SimpleNamespace(turn=3, a={"root_id": "a05"}, emit=Mock())
        review = dict(
            id=claim["rule"]["id"], word=word, turn=2, root="a05", prediction=1, glyph=0, event_id="forecast"
        )
        score = dict(turn=2, actual=1, origin="synthetic", event_id="simulation")
        with self.assertRaises(ValueError):
            inquiry._assess(context, society, review, score)
        context.emit.assert_not_called()
        self.assertFalse(claim["window"])
