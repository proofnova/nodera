"""Independent checks of the frozen relay protocol and its four published cohorts."""

import csv
import hashlib
import io
import json
import math
import unittest
from fractions import Fraction
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import frontier, ledger, loom, relay

ROOT = Path(__file__).resolve().parents[1] / "reports" / "relay"
COHORTS = (("layered", 60001), ("layered", 70001), ("mixed", 80001), ("mixed", 90001))
ARMS = ("relay", "shared", "reserved", "private", "original", "ledger")
PROTOCOL = "f495b636226b1e8517f739084401d5fb988d54ee"
HEADER = ["family", "seed", "arm", "wait", "repeats", *(f"g{i}" for i in range(1, 13))]
BATCH = 4 * 4 * 24


def endpoint(counts):
    return sum(n < 32 for n in counts)


def comparison(rows, baseline):
    gains = [r[baseline]["wait"] - r["relay"]["wait"] for r in rows]
    wins = sum(n > 0 for n in gains)
    losses = sum(n < 0 for n in gains)
    n = wins + losses
    # Enumerate both tails including the observed imbalance, independently of research.paired.
    extreme = sum(math.comb(n, i) for i in range(n + 1) if abs(2 * i - n) >= abs(wins - losses))
    p = Fraction(extreme, 2**n)
    mean = sum(gains) / len(gains)
    decision = "inconclusive"
    if p <= Fraction(1, 160):
        if wins > losses and mean > 0:
            decision = "supports"
        elif wins < losses and mean < 0:
            decision = "opposes"
    return dict(
        pairs=len(gains),
        improved=wins,
        tied=gains.count(0),
        worse=losses,
        mean_gain=mean,
        sign_p=float(p),
        result=decision,
    )


def attempts(fn, *args):
    """Count every constructed proposal, including public misses and repeated pairs."""
    trace = []
    imagine = loom.Workshop.imagine

    def logged(ws, left, right, library):
        trial = imagine(ws, left, right, library)
        trace.append(((left, right), trial.order))
        return trial

    with patch.object(loom.Workshop, "imagine", logged):
        result = fn(*args)
    return result, trace


def mixed_answers(seed):
    """Construct permutations directly, independent of the production composition and builder."""
    rng = Random(f"nodera-v1:{seed}:relay:mixed:0")
    previous = list(loom.PRIMITIVES.values())
    earlier = []
    forbidden = {tuple(range(64)), *previous}
    answers = []
    for depth in range(8):
        if depth:
            candidates = []
            for new, old in product(previous, earlier):
                candidates.extend(((new, old), (old, new)))
        else:
            candidates = list(product(previous, repeat=2))
        rng.shuffle(candidates)
        operations = dict.fromkeys(tuple(a[i] for i in b) for a, b in candidates)
        layer = [op for op in operations if op not in forbidden][:8]
        forbidden.update(layer)
        answers.extend(layer)
        earlier.extend(previous)
        previous = layer
    rng.shuffle(answers)
    return {f"t{i}": op for i, op in enumerate(answers, 1)}


class RelaySchedulerTests(unittest.TestCase):
    def test_private_failures_are_local_but_certified_recipes_are_public(self):
        lengths = dict.fromkeys("abcde", 1)
        universe = set(product(lengths, repeat=2))
        logs = [{(city, city)} for city in "abcd"]
        for shared in (True, False):
            batches = relay.schedule(lengths, logs, set(), shared, False, 42, 4)
            for i, batch in enumerate(batches):
                self.assertEqual(len(batch), 24)
                self.assertEqual(len(set(batch)), 24)
                if shared:
                    self.assertEqual(set(batch[:21]), universe - set.union(*logs))
                else:
                    self.assertEqual(set(batch), universe - logs[i])
        public = {("a", "b")}
        for batch in relay.schedule(lengths, [set() for _ in logs], public, False, False, 42, 4):
            self.assertEqual(set(batch), universe - public)
            self.assertIn(("b", "a"), batch)

    def test_reservations_preserve_private_priorities_and_exhaust_distinct_pairs(self):
        lengths = dict.fromkeys("abcdefghij", 1)
        pairs = list(product(lengths, repeat=2))
        preferred = [set(pairs[i * 24 : (i + 1) * 24]) for i in range(4)]
        logs = [set(pairs) - mine for mine in preferred]
        reserved = relay.schedule(lengths, logs, set(), False, True, 42, 4)
        self.assertEqual(list(map(set, reserved)), preferred)
        logs = [{pairs[-i]} for i in range(1, 5)]
        joint = relay.schedule(lengths, logs, set(), True, True, 42, 4)
        self.assertEqual(set.union(*map(set, joint)), set(pairs[:96]))
        for shared in (True, False):
            small = dict.fromkeys("abcdefghi", 1)
            batches = relay.schedule(small, logs, set(), shared, True, 42, 4)
            order = [p for slot in zip(*batches, strict=True) for p in slot]
            self.assertEqual(len(order), 96)
            self.assertEqual(set(order[:81]), set(product(small, repeat=2)))
            self.assertEqual(len(set(order[81:])), 15)
            self.assertTrue(all(len(set(b)) == 24 for b in batches))

    def test_length_interleaving_cap_and_empty_workshop(self):
        lengths = {str(i): 1 + i % 2 for i in range(8)}
        lengths["impossible"] = 65536
        logs = [set() for _ in range(4)]
        for batch in relay.schedule(lengths, logs, set(), True, False, 42, 4):
            self.assertEqual([lengths[a] == lengths[b] for a, b in batch], [True, False] * 12)
            self.assertTrue(all(lengths[a] + lengths[b] <= 65536 for a, b in batch))
        for reserve in (True, False):
            self.assertEqual(
                relay.schedule({"x": 32768}, logs, set(), True, reserve, 42, 4), [[("x", "x")] * 24] * 4
            )
        for lengths, books in (({}, logs), ({"x": 32769}, logs), ({"x": 1}, logs[:3])):
            with self.assertRaises(ValueError):
                relay.schedule(lengths, books, set(), False, True, 42, 4)

    def test_one_new_certificate_per_round_never_visible_in_its_own_round(self):
        # The very first proposal succeeds in every wave. The next 95 may not read it.
        ws, _, _ = loom.world(60001)
        orders, recipes = {}, []
        library = ws.primitives.copy()
        for wave in range(4):
            a, b = (f"t{wave}" if wave else "p1"), "p3"
            recipes.append((a, b))
            key = f"t{wave + 1}"
            orders[key] = library[key] = loom.compose(library[a], library[b])
        judge = loom.Examiner(60001, orders)
        workshop = loom.Workshop(ws.canvas, {k: loom.apply(op, ws.canvas) for k, op in orders.items()})
        books, logs = [], [set() for _ in range(4)]
        filler = ("p2", "p2")
        snapshots = []
        original = workshop.imagine

        def choose(lengths, histories, certified, shared, reserve, seed, turn):
            wave = turn - 4
            self.assertEqual(len(snapshots), wave * 96)
            self.assertEqual(set(lengths), set(ws.primitives) | set(list(orders)[:wave]))
            self.assertEqual(certified, set(recipes[:wave]))
            self.assertEqual(len(books), wave)
            if wave:
                self.assertEqual(histories[0], {filler, *recipes[:wave]})
                self.assertEqual(histories[1:], [{filler}] * 3)
            return [[recipes[wave]] + [filler] * 23] + [[filler] * 24 for _ in range(3)]

        def observe(a, b, library):
            snapshots.append(set(library))
            return original(a, b, library)

        with patch.object(relay, "schedule", choose), patch.object(workshop, "imagine", observe):
            relay._rounds(workshop, judge, 60001, 2, books, logs, False, True)
        self.assertEqual(len(snapshots), 384)
        for pos, names in enumerate(snapshots):
            self.assertEqual(names, set(ws.primitives) | set(list(orders)[: pos // 96]))
        self.assertEqual([(b["cycle"], b["steps"]) for b in books], [(1, 2), (2, 3), (3, 4), (4, 5)])
        loom.replay(books, judge)


class RelayEvidenceTests(unittest.TestCase):
    def test_independent_recount_of_every_trajectory_and_eight_primary_decisions(self):
        raw = (ROOT / "trials.csv").read_bytes().replace(b"\r\n", b"\n")
        records = csv.reader(io.StringIO(raw.decode("ascii")), strict=True)
        self.assertEqual(next(records), HEADER)
        cohorts = []
        decisions = []
        for family, start in COHORTS:
            rows = []
            for seed in range(start, start + 64):
                row = {"seed": seed}
                for arm in ARMS:
                    fields = next(records)
                    self.assertEqual(fields[:3], [family, str(seed), arm])
                    self.assertEqual(len(fields), 17)
                    wait, repeats, *counts = map(int, fields[3:])
                    self.assertEqual(counts, sorted(counts))
                    self.assertTrue(0 <= counts[0] <= counts[-1] <= 64)
                    self.assertTrue(0 <= repeats <= 4608 - counts[-1])
                    self.assertEqual(wait, endpoint(counts))
                    row[arm] = dict(wait=wait, repeats=repeats, solved=counts)
                self.assertEqual(len({row[a]["solved"][0] for a in ARMS}), 1)
                rows.append(row)
            arms = {}
            for arm in ARMS:
                values = [r[arm] for r in rows]
                arms[arm] = dict(
                    mean_wait=sum(v["wait"] for v in values) / 64,
                    misses=sum(v["solved"][-1] < 32 for v in values),
                    mean_final_solved=sum(v["solved"][-1] for v in values) / 64,
                    mean_repeats=sum(v["repeats"] for v in values) / 64,
                )
            effects = {}
            for name, off, on in (
                ("share_without_reservations", "private", "shared"),
                ("share_with_reservations", "reserved", "relay"),
                ("reserve_with_private_memory", "private", "reserved"),
                ("reserve_with_shared_memory", "shared", "relay"),
            ):
                effects[name] = dict(
                    mean_wait_saved=sum(r[off]["wait"] - r[on]["wait"] for r in rows) / 64,
                    mean_repeats_avoided=sum(r[off]["repeats"] - r[on]["repeats"] for r in rows) / 64,
                )
            comparisons = {arm: comparison(rows, arm) for arm in ("original", "ledger")}
            passed = [c["result"] == "supports" for c in comparisons.values()]
            decisions.extend(passed)
            cohorts.append(
                dict(
                    family=family,
                    first_seed=start,
                    observations=rows,
                    arms=arms,
                    effects=effects,
                    comparisons=comparisons,
                    criterion_met=all(passed),
                )
            )
        self.assertIsNone(next(records, None))
        self.assertEqual(decisions, [True] * 7 + [False])
        expected = dict(
            schema_version=1,
            protocol_commit=PROTOCOL,
            cohorts=cohorts,
            threshold=1 / 160,
            criterion_met=all(decisions),
        )
        self.assertEqual(relay.load(ROOT), expected)
        for cohort in cohorts:
            del cohort["observations"]
        expected["trials_sha256"] = hashlib.sha256(raw).hexdigest()
        self.assertEqual(json.loads((ROOT / "summary.json").read_bytes()), expected)

    def test_replay_and_recount_proposals_for_each_family_and_old_policies(self):
        published = relay.load(ROOT)
        for cohort in published["cohorts"]:
            family, seed = cohort["family"], cohort["first_seed"]
            with self.subTest(family=family, seed=seed):
                row, trace = attempts(relay.simulate, family, seed)
                self.assertEqual(row, cohort["observations"][0])
                self.assertEqual(
                    relay.simulate(family, seed, primary_only=True),
                    {name: row[name] for name in ("seed", "relay", "original", "ledger")},
                )
                self.assertEqual(len(trace), BATCH * (1 + 11 * len(ARMS)))
                original, exam, _ = loom.world(seed)
                ws, judge = relay.world(family, seed)
                self.assertEqual(
                    (ws.canvas, ws.primitives, judge.boards),
                    (original.canvas, original.primitives, exam.boards),
                )
                # Decode the examiner's three four-colour boards back into permutations.
                labels = {x: i for i, x in enumerate(zip(*judge.boards, strict=True))}
                self.assertEqual(len(labels), 64)
                answers = {
                    k: tuple(labels[x] for x in zip(*images, strict=True))
                    for k, images in judge.answers.items()
                }
                self.assertEqual(len(set(answers.values())), 64)
                if family == "mixed":
                    self.assertEqual(answers, mixed_answers(seed))
                else:
                    self.assertEqual(judge.answers, exam.answers)
                    self.assertEqual(ws.examples, original.examples)
                    prior, old_trace = attempts(ledger.simulate, seed)
                    cfg = dict(seed=seed, societies=4, budget=96, tapestry=None)
                    legacy = frontier.simulate(cfg, 12)
                    self.assertEqual(
                        row["original"]["solved"], [g["shared"]["solved"] for g in legacy["timeline"]]
                    )
                targets = set(answers.values())
                for i, arm in enumerate(ARMS):
                    start = BATCH * (1 + 11 * i)
                    trials = trace[:BATCH] + trace[start : start + 11 * BATCH]
                    solved, seen, counts = set(), set(), []
                    for j, (pair, order) in enumerate(trials, 1):
                        seen.add(pair)
                        if order in targets:
                            solved.add(order)
                        if j % BATCH == 0:
                            counts.append(len(solved))
                    self.assertEqual(
                        row[arm], dict(solved=counts, wait=endpoint(counts), repeats=4608 - len(seen))
                    )
                    if family == "layered" and arm in ("original", "ledger"):
                        old_arm = "coordinated" if arm == "ledger" else "original"
                        self.assertEqual(row[arm], {k: prior[old_arm][k] for k in row[arm]})
                        offset = ledger.ARMS.index(old_arm) * 4608
                        self.assertEqual(trials, old_trace[offset : offset + 4608])

    def test_invalid_invocations_and_endpoint_boundaries(self):
        for family, seed in (("unknown", 1), ("mixed", True), ("layered", 2**53), ("mixed", -(2**53))):
            with self.assertRaises(ValueError):
                relay.world(family, seed)
        for jobs in (0, True, 17):
            with self.assertRaises(ValueError):
                relay.study(jobs)
        for values, expected in (([32] * 12, 0), ([31] * 11 + [32], 11), ([31] * 12, 12)):
            self.assertEqual(relay._wait(values), expected)

    def test_missing_divergent_noncanonical_and_changed_evidence_fails_closed(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        trials, summary = tmp / "trials.csv", tmp / "summary.json"
        raw = (ROOT / "trials.csv").read_bytes().replace(b"\r\n", b"\n")
        lines = raw.splitlines(keepends=True)
        saved = (ROOT / "summary.json").read_bytes()
        with self.assertRaises(ValueError):
            relay.load(tmp)
        trials.write_bytes(raw)
        with self.assertRaises(ValueError):
            relay.load(tmp)
        for bad in (b"{}", b'{"x":1,"x":2}', saved.replace(b'"schema_version": 1', b'"schema_version": 2')):
            summary.write_bytes(bad)
            with self.assertRaises(ValueError):
                relay.load(tmp)
        summary.write_bytes(saved)
        mutations = {
            "missing": b"".join(lines[:-1]),
            "surplus": raw + lines[-1],
            "duplicate": raw.replace(lines[1], lines[2], 1),
            "bad header": raw[1:],
            "unclosed quote": raw + b'"',
            "oversize": b"x" * (512 * 1024 + 1),
        }
        for name, index, value in (
            ("family", 0, "mixed"),
            ("seed", 1, "60002"),
            ("arm", 2, "ledger"),
            ("wait", 3, "12"),
            ("negative", 4, "-1"),
            ("too many repetitions", 4, "4608"),
            ("noncanonical", 3, "01"),
            ("first generation", 5, "0"),
            ("declining", 6, "1"),
            ("unreachable", 16, "65"),
            ("changed intermediate count", 7, "56"),
        ):
            cells = lines[1].decode().rstrip().split(",")
            self.assertNotEqual(cells[index], value)
            cells[index] = value
            mutations[name] = raw.replace(lines[1], (",".join(cells) + "\n").encode(), 1)
        for name, content in mutations.items():
            with self.subTest(name=name), self.assertRaises((ValueError, csv.Error)):
                trials.write_bytes(content)
                relay.load(tmp)
        # A matching regenerated digest is only an integrity check. True replay must still disagree.
        changed = mutations["changed intermediate count"]
        metadata = json.loads(saved)
        metadata["trials_sha256"] = hashlib.sha256(changed).hexdigest()
        trials.write_bytes(changed)
        summary.write_text(json.dumps(metadata), encoding="utf-8")
        with patch.object(relay, "study", return_value=relay.load(ROOT)) as study:
            with self.assertRaisesRegex(ValueError, "differ from the replay"):
                relay.run(1, check=tmp)
            study.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()
