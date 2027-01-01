"""Acceptance and failure-injection tests across the engine, storage and supervisor."""

import json
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from nodera import runner, scenario
from nodera.core import SERVICE, SOLO_OFF, Config
from nodera.engine import Engine
from nodera.metrics import summarize

A, B, C, D, E = scenario.A, scenario.B, scenario.C, scenario.D, scenario.E


def signal(to=C, symbol=2):
    return {"type": "signal", "to": to, "symbol": symbol}


def request(engine, actor, action):
    return {
        "agent_id": actor,
        "run_id": engine.run_id,
        "turn": engine.turn + 1,
        "request_id": f"request-{actor}-{engine.turn + 1}",
        "prediction": 1,
        "action": action,
    }


class EngineTests(unittest.TestCase):
    def test_t05_retries_recovery_and_permissions(self):
        config = Config(turns=12, session_length=5, agents=2, policy="idle")

        def send_bar(e):
            refs = []
            for bit in scenario.BAR:
                msg = request(e, A, signal(C, int(bit)))
                reply = e.submit(A, msg)
                self.assertEqual(reply["status"], "accepted")
                self.assertEqual(e.submit(A, msg), reply)
                refs.append(reply["event_id"])
            return refs, msg, reply

        def publish(e, refs):
            msg = request(e, A, {"type": "publish", "source_event_ids": refs})
            reply = e.submit(A, msg)
            self.assertEqual(reply["cost"], 2)
            self.assertEqual(e.submit(A, msg), reply)
            return msg, reply

        def finish(e):
            foreign = e.agents[A]["history"][-1]["event_id"]
            result = e.step(
                {
                    C: {"type": "replay", "event_id": foreign, "alternative": 0},
                    A: {**signal(), "note": "must-never-be-recorded"},
                }
            )
            self.assertEqual(result[C]["code"], "FORBIDDEN")
            self.assertEqual(result[C]["result"], {})
            self.assertEqual(result[A]["code"], "INVALID_ACTION")
            self.assertEqual(result[A]["cost"] + result[C]["cost"], 0)
            e.run()
            self.assertNotIn("must-never-be-recorded", "".join(e.store.lines()))
            self.assertEqual(len(e.state["social"]["works"]), 1)
            self.assertEqual(sum(ev["kind"] == "signal" for ev in e.events()), 8)
            self.assertEqual(e.state["spent"], 10)
            return list(e.events()), e.metadata()["balances"]

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "island"
            with Engine(config, path, run_id="retry") as e:
                refs, msg, reply = send_bar(e)
            with Engine.resume(path) as e:
                self.assertEqual((e.turn, e.session), (8, 2))
                self.assertEqual(e.submit(A, msg), reply)
                self.assertEqual(e.submit(C, msg)["code"], "FORBIDDEN")
                conflict = e.submit(A, {**msg, "prediction": 0})
                self.assertEqual(conflict["code"], "REQUEST_CONFLICT")
                extra = e.submit(A, {**msg, "request_id": "second-choice"})
                self.assertEqual(extra["code"], "TURN_CLOSED")
                self.assertEqual(e.turn, 8)
                msg, reply = publish(e, refs)
            with Engine.resume(path) as e:
                self.assertEqual(e.submit(A, msg), reply)
                recovered = finish(e)
            with Engine(config, run_id="retry") as control:
                refs, _, _ = send_bar(control)
                publish(control, refs)
                self.assertEqual(recovered, finish(control))

    def test_t06_no_exchange_no_works_full_sessions(self):
        with Engine(Config(agents=2, policy="idle")) as e:
            first = e.step({A: {"type": "explore"}})[A]["result"]["observation"]
            self.assertTrue(-127 <= first["turn"] <= 0)
            self.assertEqual(first["region"], "sky")
            e.run()
            self.assertEqual(e.turn, 500)
            self.assertEqual(e.metadata()["reason"], "turn_limit")
            self.assertEqual(
                [ev["turn"] for ev in e.events() if ev["kind"] == "session_start"], [1, 126, 251, 376]
            )
            report = summarize(e.metadata(), e.events())
            self.assertEqual(report["works"]["count"], 0)
            self.assertEqual(report["predictions"]["overall"]["denominator"], 2 * 499)
            self.assertEqual(report["spent"], 1)
            self.assertIsNone(report["signals"]["delta"])
            self.assertTrue(all(len(a["memory"]) == 128 for a in e.agents.values()))

    def test_t07_fork_cap_invalid_symbol_and_no_budget(self):
        with Engine(Config(turns=4, policy="idle")) as e:
            e.step({key: {"type": "fork"} for key in e.agents})
            self.assertEqual(len(e.agents), 16)
            balances = e.metadata()["balances"]
            attempts = e.step({key: {"type": "fork"} for key in e.agents})
            self.assertTrue(all(r["status"] == "rejected" and not r["cost"] for r in attempts.values()))
            self.assertEqual(len(e.agents), 16)
            result = e.step({A: signal(C, 4)})[A]
            self.assertEqual(result["code"], "INVALID_ACTION")
            self.assertEqual(e.metadata()["balances"], balances)
            self.assertFalse(e.state["queue"])
            self.assertEqual(e.state["spent"], 8 * 5)
        with Engine(Config(turns=5, agents=2, budget=1, policy="idle")) as e:
            e.step({A: {"type": "explore"}})
            result = e.step({A: signal(), C: {"type": "explore"}})[A]
            self.assertEqual((result["code"], result["cost"], result["balance_after"]), ("NO_BUDGET", 0, 0))
            self.assertEqual(e.metadata()["reason"], "budget_exhausted")
            self.assertFalse(e.state["queue"])
            self.assertEqual(e.state["spent"], 2)
        with Engine(Config(turns=1, agents=1, budget=6, policy="idle")) as e:
            self.assertEqual(e.step({A: {"type": "fork"}})[A]["code"], "NO_BUDGET")
            self.assertEqual(e.metadata()["balances"], {A: 6})

    def test_failed_transaction_reverts_delivery_events_balances_and_receipts(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollback"
            with Engine(Config(turns=3, agents=2, policy="idle"), path) as e:
                e.step({A: signal()}, request_ids={A: "first"})
                before = (list(e.events()), e.metadata()["balances"])
                commit = e.store.commit

                def fail_during_commit(state, events, receipts, *args, **kwargs):
                    # Trigger a real SQL constraint after the entire event batch
                    # was inserted and before the checkpoint can advance.
                    return commit(state, events, [*receipts, receipts[-1]], *args, **kwargs)

                with patch.object(e.store, "commit", fail_during_commit):
                    with self.assertRaises(sqlite3.IntegrityError):
                        e.step({A: signal(), C: signal(A)}, request_ids={A: "retry"})
                self.assertEqual(e.turn, 1)
                self.assertEqual(before, (list(e.events()), e.metadata()["balances"]))
                self.assertIsNone(e.store.lookup(A, "retry"))
                self.assertEqual(len(e.state["queue"]), 1)
            with Engine.resume(path) as e:
                e.run()
                self.assertEqual(sum(ev["kind"] == "signal" for ev in e.events()), 1)
                self.assertEqual(e.state["spent"], 1)

    def test_in_memory_receipt_conflict_also_rolls_back(self):
        with Engine(Config(agents=2, turns=4, policy="idle")) as e:
            e.step({A: signal()}, request_ids={A: "collision"})
            with self.assertRaises(sqlite3.IntegrityError):
                e.step({A: signal()}, request_ids={A: "collision"})
            self.assertEqual((e.turn, e.state["spent"]), (1, 1))
            self.assertEqual(max(row["turn"] for row in e.events()), 1)
            self.assertEqual(len(e.state["queue"]), 1)

    def test_adaptive_policy_is_reproducible_after_session_and_mid_session_recovery(self):
        config = Config(seed=37, turns=36, session_length=12, agents=4)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "adaptive"
            with Engine(config, path, run_id="deterministic") as e:
                e.run(until=12)
            with Engine.resume(path) as e:
                e.run(until=25)
            with Engine.resume(path) as e, Engine(config, run_id="deterministic") as other:
                e.run()
                other.run()
                self.assertEqual(list(e.events()), list(other.events()))
                self.assertEqual(e.metadata()["balances"], other.metadata()["balances"])
                selected = [x["data"] for x in e.events() if x["kind"] == "action"]
                self.assertTrue(all(x["action"]["type"] in x["available"] for x in selected))
                self.assertEqual({x["reason"] for x in selected}, {"policy", "random"})

    def test_disabled_services_are_absent_from_options_and_settlement(self):
        for condition, disabled in (("solo", ()), ("base", ("S13", "S06"))):
            with (
                self.subTest(condition=condition),
                Engine(Config(turns=7, agents=2, condition=condition, disabled=disabled)) as e,
            ):
                forbidden = SOLO_OFF if condition == "solo" else set(disabled)
                result = e.step({A: signal(), C: {"type": "wait"}})[A]
                self.assertEqual((result["code"], result["cost"]), ("INVALID_ACTION", 0))
                e.run()
                for ev in e.events():
                    if ev["kind"] == "action":
                        self.assertFalse(forbidden.intersection(SERVICE[k] for k in ev["data"]["available"]))
                        if ev["data"]["status"] == "accepted":
                            self.assertNotIn(ev["service_id"], forbidden)
                self.assertFalse(any(ev["kind"] == "signal" for ev in e.events()))

    def test_shuffle_changes_values_only_on_the_same_scripted_schedule(self):
        runs = []
        for condition in ("base", "shuffle"):
            with Engine(Config(seed=6, turns=11, agents=2, condition=condition, policy="idle")) as e:
                for bit in scenario.BAR:
                    e.step({A: signal(C, int(bit))})
                e.run()
                deliveries = [
                    (v["turn"], v["owner"], v["data"]["sender"], v["data"]["symbol"])
                    for v in e.events()
                    if v["kind"] == "signal"
                ]
                observations = [v["data"] for v in e.events() if v["kind"] == "observation"]
                runs.append((observations, deliveries))
        self.assertEqual(runs[0][0], runs[1][0])
        self.assertEqual([d[:3] for d in runs[0][1]], [d[:3] for d in runs[1][1]])
        self.assertNotEqual([d[3] for d in runs[0][1]], [d[3] for d in runs[1][1]])

    def test_t18_one_run_thirteen_services_and_conserved_budget(self):
        with Engine(scenario.configuration()) as e:
            e.run(until=5)
            self.assertEqual((e.agents[A]["balance"], e.agents[B]["balance"]), (148, 147))
            e.run()
            events = list(e.events())
            self.assertEqual({v["run_id"] for v in events}, {e.run_id})
            self.assertEqual(len(events), len({v["event_id"] for v in events}))
            self.assertEqual((e.turn, e.session, len(e.agents)), (131, 2, 9))
            expected = {f"a{i:02}": 300 for i in range(1, 9)}
            expected.update({A: 132, B: 128, C: 296, D: 299, E: 299})
            self.assertEqual(e.metadata()["balances"], expected)
            self.assertEqual((sum(expected.values()), e.state["spent"]), (2354, 46))
            self.assertEqual(sum(expected.values()) + e.state["spent"], 2400)

            actions = {(v["owner"], v["turn"]): v for v in events if v["kind"] == "action"}
            self.assertTrue(all(v["data"]["status"] == "accepted" for v in actions.values()))
            self.assertEqual(
                {v["service_id"] for v in actions.values()} - {"base"}, {f"S{i:02}" for i in range(1, 14)}
            )

            def result(actor, turn):
                return actions[actor, turn]["data"]["result"]

            self.assertEqual(
                e.agents[B]["social"]["opened"][result(A, 105)["letter_id"]], result(B, 106)["observation"]
            )
            original = result(A, 118)["work_id"]
            answer = result(C, 120)["work_id"]
            works = e.state["social"]["works"]
            sends = [actions[A, t]["event_id"] for t in range(110, 118)]
            self.assertEqual(works[original]["source_event_ids"], sends)
            self.assertEqual(works[answer]["original_id"], original)
            self.assertEqual(works[answer]["symbols"], list(map(int, "11101000")))
            self.assertEqual(result(A, 121)["work_id"], answer)

            missed = [
                v["event_id"]
                for v in events
                if v["owner"] == B
                and v["kind"] == "score"
                and v["data"]["turn"] in (114, 116)
                and v["data"]["prediction"] == 1
                and v["data"]["actual"] == 0
            ]
            self.assertEqual(len(missed), 2)
            self.assertEqual(result(B, 119)["matches"], missed)
            self.assertEqual(result(B, 120)["counterexamples"], missed)
            self.assertEqual(result(B, 121)["missing"], ["missing"])
            self.assertEqual(actions[B, 122]["origin"], "replay")
            self.assertEqual(actions[B, 123]["origin"], "synthetic")
            self.assertEqual(result(B, 122)["alternative"]["accuracy"], 1.0)
            replay = actions[B, 122]["event_id"]
            self.assertEqual(result(B, 124)["memo"], replay)
            self.assertIn(replay, result(B, 125)["keep"])
            self.assertTrue(result(B, 126)["switched"])
            self.assertEqual(actions[B, 127]["data"]["model"], "long")
            self.assertEqual(
                [(v["owner"], v["turn"], v["data"]["memo"]) for v in events if v["kind"] == "reminder"],
                [(B, 127, replay)],
            )
            self.assertEqual([result(B, 127)[k] for k in ("roots", "successes", "failures")], [2, 2, 0])
            outcomes = [
                (v["owner"], v["turn"], v["data"]["outcome"])
                for v in events
                if v["kind"] == "handshake_result"
            ]
            self.assertCountEqual(outcomes, [(A, 131, "mismatch"), (B, 131, "mismatch")])
            report = summarize(e.metadata(), events)
            self.assertEqual(report["exchange"]["author_listens"], 1)
            self.assertEqual(report["continuity"]["duplicate_deliveries"], 0)
            self.assertTrue(all(x["reselected"]["rate"] is None for x in report["services"].values()))


class SupervisionTests(unittest.TestCase):
    def test_t07_external_limits_and_safety_stop_leave_a_durable_checkpoint(self):
        with TemporaryDirectory() as tmp:
            for reason, options in (
                ("time_limit", {"seconds": 1e-6}),
                ("memory_limit", {"memory_mib": 1}),
                ("safety_stop", {}),
            ):
                with self.subTest(reason=reason):
                    path = Path(tmp) / reason
                    with Engine(Config(agents=2, turns=500, policy="idle", **options), path) as e:
                        e.step({A: signal()})
                    cancel = Event()
                    if reason == "safety_stop":
                        cancel.set()
                    report = runner.supervise(path, cancel)
                    self.assertEqual(report["reason"], reason)
                    meta = json.loads((path / "run.json").read_text())
                    self.assertEqual(meta["status"], "stopped")
                    self.assertEqual(report, json.loads((path / "summary.json").read_text()))
                    with Engine.resume(path) as e:
                        self.assertFalse(e.active)
                        self.assertEqual(e.turn, meta["last_turn"])
                        self.assertGreaterEqual(e.turn, 1)
                        self.assertEqual(e.state["spent"], 1)
                        self.assertEqual(
                            list(e.events()),
                            [json.loads(line) for line in (path / "events.jsonl").read_text().splitlines()],
                        )
                        if e.turn == 1:
                            undelivered = [v for v in e.events() if v["kind"] == "undelivered"]
                            self.assertEqual([v["data"]["reason"] for v in undelivered], [reason])

    def test_real_policy_filter_blocks_file_network_and_process_access(self):
        # Restrict a disposable process only. Test an empty device, an unconnected
        # socket and a harmless command that exits immediately if the filter fails.
        program = """
import errno, os, socket, sys
from nodera.policy import restrict
restrict()
for attempt in (lambda: os.open(os.devnull, os.O_RDONLY), socket.socket,
                lambda: os.execv(sys.executable, [sys.executable, '-c', 'raise SystemExit(23)'])):
    try:
        attempt()
    except PermissionError as exc:
        if exc.errno != errno.EPERM:
            raise
    else:
        raise SystemExit(24)
print('blocked')
"""
        process = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, timeout=10)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stdout.strip(), "blocked")
