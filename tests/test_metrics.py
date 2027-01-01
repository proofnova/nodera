"""Regression checks for section 7.4. All samples are synthetic audit fixtures."""

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera.core import COST, Config
from nodera.engine import Engine
from nodera.metrics import compare, summarize


def event(kind, turn, data, actor="a", origin="observed"):
    return {"kind": kind, "turn": turn, "owner": actor, "origin": origin, "data": data, "run_id": "island"}


def action(turn, kind, *, actor="a", reason="policy", options=None, result=None, **args):
    return event(
        "action",
        turn,
        {
            "action": {"type": kind, **args},
            "local_prediction": 0,
            "available": options if options is not None else ["wait", kind],
            "reason": reason,
            "status": "accepted",
            "cost": COST[kind],
            "result": result or {},
        },
        actor,
    )


def score(turn, actual, *, symbol=None, actor="a", prediction=0, origin="observed"):
    signals = [] if symbol is None else [{"sender": "b", "symbol": symbol}]
    return event(
        "score",
        turn + 1,
        {
            "turn": turn,
            "actual": actual,
            "prediction": prediction,
            "correct": actual == prediction,
            "signals": signals,
            "region": "river",
            "action": "wait",
        },
        actor,
        origin,
    )


def report(events, condition="base", seed=42):
    run = dict(
        run_id=f"{condition}-{seed}",
        seed=seed,
        condition=condition,
        config={"policy": "adaptive"},
        last_turn=100,
        reason="complete",
        elapsed_seconds=0.5,
        balances={"a": 12, "b": 4, "c": 6},
        roots={"a": "a", "b": "b", "c": "a"},
    )
    return summarize(run, iter(events))


def synthetic_runs(seeds):
    """Generate a reverse-ordered stream of small, non-private summaries."""
    template = report([action(1, "wait"), score(1, 0)])
    for seed in range(seeds, 0, -1):
        for condition in ("solo", "shuffle", "base"):
            yield {**template, "seed": seed, "run_id": f"{seed}-{condition}", "condition": condition}


class EvaluationTests(unittest.TestCase):
    def test_zero_is_distinct_from_missing_and_single_use(self):
        events = [
            action(1, "sleep"),
            action(2, "fork", result={"child_id": "c"}),
            action(10, "sleep"),
            action(11, "wait", options=["wait", "sleep"]),
            action(12, "sleep", reason="random"),
            action(13, "sleep", reason="forced"),
            action(14, "sleep", options=["sleep"]),
        ]
        summary = report(events)
        self.assertEqual(summary["services"]["S01"]["reselected"]["rate"], 0)
        self.assertIsNone(summary["services"]["S12"]["reselected"]["rate"])
        self.assertEqual(summary["services"]["S12"]["reselected"]["missing"], "one_shot_only")
        self.assertEqual(summary["choices"], {"forced": 1, "random": 1, "policy": 5})
        self.assertEqual(summary["spent"], 10)
        self.assertEqual(summary["remaining"], 22)
        self.assertEqual(summary["works"]["count"], 0)
        self.assertIsNone(summary["signals"]["delta"])
        self.assertIsNone(summary["predictions"]["overall"]["rate"])
        self.assertEqual(len(summary["services"]), 13)
        json.dumps(summary, allow_nan=False)

    def test_reselection_counts_individuals_once_and_excludes_forced_first_use(self):
        events = [
            action(1, "sleep", reason="random"),
            action(1, "sleep", actor="b"),
            action(1, "sleep", actor="c", reason="forced"),
            action(11, "sleep"),
            action(11, "sleep", actor="b", reason="random"),
            action(11, "sleep", actor="c"),
            action(12, "sleep"),
        ]
        item = report(events)["services"]["S01"]
        self.assertEqual(item["reselected"]["numerator"], 1)
        self.assertEqual(item["reselected"]["denominator"], 2)
        self.assertEqual(item["users"], 3)

    def test_shuffled_replay_preserves_timing_and_uses_no_future_labels(self):
        events = []
        for t in range(1, 41):
            signal = {"sender": "b", "symbol": t % 2}
            events.extend([event("signal", t, signal), action(t, "wait"), score(t, t % 2, symbol=t % 2)])
        # No observed target after the last submission. Do not shuffle it in.
        events.append(event("signal", 41, {"sender": "b", "symbol": 3}))
        events.append(action(41, "wait"))
        signals = report(events)["signals"]
        self.assertEqual(signals, report(events)["signals"])
        self.assertEqual(signals["delivered"], 41)
        self.assertEqual(signals["scored_deliveries"], 40)
        # Two high observations are required before the live predictor leaves 0.
        self.assertEqual(signals["actual"]["numerator"], 38)
        self.assertEqual(signals["shuffled"]["denominator"], 40)
        self.assertGreater(signals["delta"], 0)
        self.assertEqual(signals["live_by_timing"]["consecutive"]["denominator"], 39)

    def test_single_pass_can_release_or_reuse_raw_records(self):
        # A record buffer reused by a streaming cursor would corrupt any
        # evaluator that materialized the events or saved them for a later pass.
        records = [
            action(1, "sleep"),
            score(1, 1, symbol=1),
            action(2, "wait"),
            score(2, 0),
            action(3, "sleep"),
        ]

        def cursor():
            buffer = {}
            for row in records:
                buffer.clear()
                buffer.update(row)
                yield buffer
            buffer.clear()

        self.assertEqual(report(cursor()), report(records))

    def test_compare_rejects_empty_iterator(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "at least one"):
                compare(iter(()), Path(tmp))

    def test_large_unsorted_stream_exports_ordered_pairs(self):
        seeds = 4_000
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "aggregate"
            compare(synthetic_runs(seeds), target)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["aggregate"])
            for name, conditions, column in (
                ("comparison.csv", ("base", "shuffle", "solo"), "condition"),
                ("deltas.csv", ("shuffle", "solo"), "control"),
            ):
                with (target / name).open(encoding="utf-8") as file:
                    reader = csv.DictReader(file)
                    for seed in range(1, seeds + 1):
                        for condition in conditions:
                            row = next(reader)
                            self.assertEqual((int(row["seed"]), row[column]), (seed, condition))
                            if column == "control":
                                self.assertEqual(row["base_run_id"], f"{seed}-base")
                                self.assertEqual(row["control_run_id"], f"{seed}-{condition}")
                    self.assertIsNone(next(reader, None))
            report_md = (target / "report.md").read_text(encoding="utf-8")
            self.assertIn("시드 4,000개로 12,000회 실행했습니다", report_md)
            self.assertIn("기호 대조 | +0.00%p (4,000)", report_md)

    def test_comparison_isolated_by_policy_and_stable_for_large_integer_seeds(self):
        template = report([])
        large = 2**100
        rows = [
            dict(template, seed=large, run_id="last"),
            dict(template, seed=10, run_id="alternative", condition="solo"),
            dict(template, seed=10, run_id="base-z", spent=9),
            dict(template, seed=10, run_id="base-a", spent=2),
            dict(template, seed=10, run_id="different-policy", policy="idle", condition="solo"),
            dict(template, seed=10, run_id="base-zz", disabled=["S09"]),
            dict(template, seed=2, run_id="middle"),
            dict(template, seed=-large, run_id="first"),
        ]
        with TemporaryDirectory() as tmp:
            target = Path(tmp)
            compare(iter(rows), target)
            with (target / "comparison.csv").open(encoding="utf-8") as file:
                self.assertEqual(
                    [int(r["seed"]) for r in csv.DictReader(file)], sorted(r["seed"] for r in rows)
                )
            with (target / "deltas.csv").open(encoding="utf-8") as file:
                deltas = list(csv.DictReader(file))
            self.assertEqual([r["control_run_id"] for r in deltas], ["base-a", "base-zz", "alternative"])
            self.assertTrue(all(r["base_run_id"] == "base-z" for r in deltas))
            self.assertEqual(deltas[0]["spent"], "7")

    def test_late_input_failure_cleans_spool_and_preserves_existing_output(self):
        def interrupted():
            yield from synthetic_runs(2)
            raise ValueError("late validation failure")

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "aggregate"
            compare(synthetic_runs(1), target)
            expected = {p.name: p.read_bytes() for p in target.iterdir()}
            with self.assertRaisesRegex(ValueError, "late validation failure"):
                compare(interrupted(), target)
            self.assertEqual({p.name: p.read_bytes() for p in target.iterdir()}, expected)
            self.assertEqual(list(Path(tmp).iterdir()), [target])

    def test_real_engine_replay_matches_live_predictions(self):
        with Engine(Config(agents=2, turns=22, policy="idle")) as engine:
            for turn in range(22):
                engine.step({"a01": {"type": "signal", "to": "a02", "symbol": turn % 2}})
            summary = summarize(engine.metadata(), engine.events())
        signals = summary["signals"]
        self.assertEqual(signals["delivered"], 21)
        self.assertEqual(signals["actual"]["denominator"], 20)
        self.assertEqual(signals["actual"], signals["live_by_timing"]["received"])
        self.assertEqual(summary["spent"] + summary["remaining"], 600)

    def test_fork_copies_previous_tables_only(self):
        events = [
            action(1, "wait"),
            score(1, 1, symbol=2),
            action(2, "wait"),
            score(2, 1, symbol=2),
            action(3, "fork", result={"child_id": "c"}),
            action(4, "wait", actor="c"),
            score(4, 1, symbol=2, actor="c"),
        ]
        self.assertEqual(report(events)["signals"]["actual"]["numerator"], 1)

    def test_authors_variations_and_lineage(self):
        events = [
            action(1, "publish", result=dict(work_id="w1", original_id=None, duplicate=False)),
            action(2, "reply", actor="b", result=dict(work_id="w2", original_id="w1", duplicate=False)),
            action(3, "reply", actor="c", result=dict(work_id="w2", original_id="w1", duplicate=True)),
            action(
                4,
                "listen",
                result=dict(
                    work_id="w2",
                    original_id="w1",
                    author="b",
                    hits=[3, 5, 6, 6, 7, 8, 8, 8],
                    first_listen=True,
                    mastered=True,
                    already_mastered=False,
                ),
            ),
            event("signal", 4, {"sender": "c", "symbol": 1}, actor="a"),
        ]
        data = report(events)
        self.assertEqual(data["exchange"], dict(answered_works=1, author_listens=1, distinct_roots=2))
        self.assertEqual(data["works"]["count"], 2)
        self.assertEqual(data["works"]["learning"][0]["gain"], 5 / 8)
        self.assertEqual(data["works"]["new_variations"]["rate"], 3 / 8)
        self.assertEqual(data["works"]["repetition"]["rate"], 1)

    def test_alerts_omit_unconfirmed_and_synthetic_and_same_turn_predictions(self):
        warning = action(1, "dejavu", plan="wait", prediction=1, symbol=None, result={"warning": True})
        events = [
            warning,
            score(1, 0, prediction=1),
            action(2, "instinct", region="river", prediction=1, result={"insufficient": True}),
            score(2, 0, prediction=1, origin="synthetic"),
            action(3, "wait"),
            score(3, 0, prediction=1),
            action(4, "wait"),
            score(4, 0, prediction=1, symbol=3),
        ]
        data = report(events)
        self.assertEqual(data["predictions"]["overall"]["denominator"], 3)
        self.assertEqual(data["assistance"]["dejavu"]["repeated_failures"]["numerator"], 1)
        self.assertEqual(data["assistance"]["instinct"]["advisories"], 0)

    def test_migration_rollback_and_duplicate_reminders(self):
        events = [
            action(1, "migrate", result=dict(switched=True, preserved=5, required=5)),
            action(2, "migrate", result=dict(switched=False, rollback=True)),
            event("reminder", 3, {"schedule_id": "n"}),
            event("reminder", 4, {"schedule_id": "n"}),
        ]
        continuity = report(events)["continuity"]
        self.assertEqual(continuity["preservation"]["rate"], 1)
        self.assertEqual(continuity["rollback"]["rate"], 1)
        self.assertEqual(continuity["duplicate_deliveries"], 1)

    def test_csv_pairs_only_matching_seeds_and_keeps_null(self):
        runs = [
            report([action(1, "sleep"), score(1, 0)]),
            report([action(1, "wait"), score(1, 1)], "solo"),
            report([], "shuffle"),
            report([], "solo", seed=13),
        ]
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            compare(iter(runs), directory)
            output = (directory / "report.md").read_text(encoding="utf-8")
            self.assertIn("시드 2개로 4회 실행했습니다", output)
            self.assertIn("단독 탐색 | +100.00%p (1)", output)
            self.assertIn("기본 대비 차이](deltas.csv)", output)
            with (directory / "comparison.csv").open() as file:
                self.assertEqual(len(list(csv.DictReader(file))), 4)
            with (directory / "deltas.csv").open() as file:
                pairs = list(csv.DictReader(file))
            self.assertEqual(len(pairs), 2)
            rows = {r["control"]: r for r in pairs}
            self.assertEqual(float(rows["solo"]["overall_accuracy"]), 1)
            self.assertEqual(float(rows["solo"]["spent"]), 1)
            self.assertEqual(rows["shuffle"]["overall_accuracy"], "")
            self.assertEqual(rows["solo"]["signal_delta"], "")
