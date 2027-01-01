"""Causal boundaries and independently counted outcomes for the mosaic workshops."""

import unittest
from copy import deepcopy
from itertools import combinations, product
from unittest.mock import patch

from nodera import loom


def draw(order, canvas):
    return "".join(canvas[i] for i in order)


class MosaicTests(unittest.TestCase):
    def test_compiled_program_transposes_an_unseen_mosaic(self):
        # Rotation then horizontal reflection is a transpose, even on an asymmetric board.
        order = tuple(x * 8 + y for y in range(8) for x in range(8))
        exam = loom.Examiner(14, {"transpose": order})
        record = dict(id="transpose", left="p1", right="p2", steps=2)
        library, sizes = loom.replay([record], exam)
        self.assertEqual(sizes["transpose"], 2)
        canvas = "".join(chr(0xAC00 + i) for i in range(64))
        self.assertEqual(loom.apply(library["transpose"], canvas), draw(order, canvas))
        for left, right in product(loom.PRIMITIVES.values(), repeat=2):
            self.assertEqual(sorted(left), list(range(64)))
            self.assertEqual(loom.apply(loom.compose(left, right), canvas), draw(right, draw(left, canvas)))

    def test_three_boards_uniquely_identify_every_source_position(self):
        identity = tuple(range(64))
        exam = loom.Examiner(5, {"target": identity})
        self.assertEqual(len(exam.boards), 3)
        self.assertEqual(len(set(zip(*exam.boards, strict=True))), 64)
        # Each omitted board admits some wrong permutation that the full exam rejects.
        for omitted in range(3):
            remaining = [board for i, board in enumerate(exam.boards) if i != omitted]
            x, y = next((a, b) for a, b in combinations(range(64), 2) if all(s[a] == s[b] for s in remaining))
            swapped = list(identity)
            swapped[x], swapped[y] = swapped[y], swapped[x]
            proposal = loom.Trial("p2", "p2", tuple(swapped), ("target",))
            self.assertIsNone(exam.review(proposal))

    def test_ambiguous_public_mosaic_is_not_a_certificate(self):
        blank = "0" * 64
        workshop, exam, display = loom.world(42, blank)
        self.assertEqual((workshop.canvas, display), (blank, blank))
        wrong = workshop.imagine("p2", "p2", loom.PRIMITIVES)  # identity is not a task
        self.assertEqual(len(wrong.matches), 64)
        self.assertIsNone(exam.review(wrong))
        tools, rejected, distinct = loom.invent(workshop, exam, 42, 1, 1, 96, [])
        self.assertTrue(tools)
        self.assertGreater(rejected, 0)
        self.assertLessEqual(distinct, 96)
        # Resolve the correct task among all identical public examples, not just the first match.
        self.assertTrue(any(tool["id"] != wrong.matches[0] for tool in tools))
        loom.replay(tools, exam)
        for invalid in ("", "0" * 63, "4" * 64, "1" * 65, [0] * 64):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                loom.world(42, invalid)

    def test_replay_rejects_partial_cyclic_mislabeled_or_oversized_recipes(self):
        a = dict(id="a", left="p1", right="p2", steps=2)
        b = dict(id="b", left="a", right="p2", steps=3)
        for bad in ([b], [b, a], [dict(a, left="b"), b], [a, a], [dict(a, steps=3)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                loom.replay(bad)
        exam = loom.Examiner(1, {"a": tuple(range(64))})
        with self.assertRaisesRegex(ValueError, "unverified"):
            loom.replay([a], exam)
        with self.assertRaises(ValueError):
            loom.replay([dict(a, id="unknown")], exam)
        recipes = []
        parent = "p1"
        for depth in range(1, 18):
            recipes.append(dict(id=f"x{depth}", left=parent, right=parent, steps=2**depth))
            parent = recipes[-1]["id"]
        self.assertEqual(loom.replay(recipes[:-1])[1]["x16"], loom.MAX_STEPS)
        with self.assertRaisesRegex(ValueError, "length"):
            loom.replay(recipes)


class TransmissionTests(unittest.TestCase):
    def test_founders_are_matched_even_when_the_catalogue_substitutes_local_replicas(self):
        for seed in (1, 5, 42):
            workshop, exam, _ = loom.world(seed)
            config = dict(seed=seed, societies=4, budget=96)
            state, row = loom.advance(workshop, exam, config, 1, {})
            self.assertEqual(row["shared"], row["isolated"])
            self.assertEqual(row["shared"], row["reset"])
            self.assertEqual(row["shared"]["cross"], 0)
            # Another society can win the catalogue tie for a parent independently rediscovered here.
            owners = {t["id"]: t["society"] for t in state["shared"]}
            self.assertTrue(
                any(
                    owners.get(parent, t["society"]) != t["society"]
                    for t in state["shared"]
                    for parent in (t["left"], t["right"])
                )
            )
            for city, local in enumerate(state["isolated"], 1):
                self.assertTrue(all(t["society"] == city and not t["cross"] for t in local))
                loom.replay(local, exam)

    def test_one_society_receives_no_foreign_knowledge(self):
        workshop, exam, _ = loom.world(5)
        state, config = {}, dict(seed=5, societies=1, budget=96)
        for n in range(1, 9):
            state, row = loom.advance(workshop, exam, config, n, state)
            self.assertEqual(row["shared"], row["isolated"])
            self.assertEqual(row["shared"]["cross"], 0)
            shared, _ = loom.replay(state["shared"], exam)
            private, _ = loom.replay(state["isolated"][0], exam)
            self.assertEqual(shared, private)

    def test_reset_reproduces_a_fresh_generation_even_after_shared_discoveries(self):
        workshop, exam, _ = loom.world(1)
        state, config = {}, dict(seed=1, societies=3, budget=96)
        for n in range(1, 5):
            state, row = loom.advance(workshop, exam, config, n, state)
            other, reviewer, _ = loom.world(1)
            _, fresh = loom.advance(other, reviewer, config, n, {})
            self.assertNotIn("reset", state)
            self.assertEqual(row["reset"], fresh["shared"])
            self.assertEqual(row["reset"]["new"], row["reset"]["solved"])
            self.assertEqual(row["reset"]["cross"], 0)

    def test_small_budgets_and_exhausted_pairs_still_account_for_every_probe(self):
        workshop, exam, _ = loom.world(42)
        for budget in (1, 2, 3, 5, 9):
            config = dict(seed=42, societies=2, budget=budget)
            with (
                self.subTest(budget=budget),
                patch.object(workshop, "imagine", wraps=workshop.imagine) as run,
            ):
                _, row = loom.advance(workshop, exam, config, 1, {})
                self.assertEqual(run.call_count, 3 * 2 * budget)
                for arm in loom.ARMS:
                    self.assertEqual(row[arm]["probes"], 2 * budget)
                    self.assertEqual(row[arm]["distinct"], 2 * budget)
        lengths = dict.fromkeys(loom.PRIMITIVES, 1)
        pairs = list(loom.Dreamers(1, 1, 1).propose(lengths, 100))
        self.assertEqual(len(pairs), 100)
        self.assertEqual(set(pairs[:64]), set(product(loom.PRIMITIVES, repeat=2)))

    def test_repeated_trials_cannot_extend_a_recipe_at_the_step_limit(self):
        lengths = {**dict.fromkeys(loom.PRIMITIVES, 1), "full": loom.MAX_STEPS}
        pairs = list(loom.Dreamers(1, 1, 1).propose(lengths, 96))
        self.assertEqual(len(pairs), 96)
        self.assertEqual(set(pairs), set(product(loom.PRIMITIVES, repeat=2)))
        self.assertTrue(all(lengths[a] + lengths[b] <= loom.MAX_STEPS for a, b in pairs))

    def test_shared_counts_reconstructed_from_actual_trials_and_local_provenance(self):
        # The blank input makes false matches frequent while the independent exam stays exact.
        workshop, exam, _ = loom.world(1, "0" * 64)
        config = dict(seed=1, societies=3, budget=96)
        state, cross_total = {}, 0
        imagine = workshop.imagine
        observations = []

        def trace(left, right, library):
            trial = imagine(left, right, library)
            observations.append((set(library), trial))
            return trial

        for generation in range(1, 5):
            observations.clear()
            previous = deepcopy(state)
            with patch.object(workshop, "imagine", trace):
                state, row = loom.advance(workshop, exam, config, generation, state)
            inherited = {t["id"]: t for t in previous.get("shared", [])}
            arrivals = {}
            rejected = distinct = 0
            for city in range(1, 4):
                trials = observations[(city - 1) * 96 : city * 96]
                distinct += len({(p.left, p.right) for _, p in trials})
                # Each city begins with exactly the old public archive. No new certificate can
                # enter another city's workshop, or its own workshop in the same cycle.
                known = set(loom.PRIMITIVES) | set(inherited)
                for cycle in range(1, 5):
                    visible = known.copy()
                    for keys, trial in trials[(cycle - 1) * 24 : cycle * 24]:
                        self.assertEqual(keys, visible)
                        self.assertTrue({trial.left, trial.right} <= visible)
                        images = tuple(draw(trial.order, board) for board in exam.boards)
                        key = next((k for k in trial.matches if exam.answers[k] == images), None)
                        if key is None:
                            rejected += bool(trial.matches)
                        elif key not in known:
                            known.add(key)
                            foreign = any(
                                p in inherited and inherited[p]["society"] != city
                                for p in (trial.left, trial.right)
                            )
                            witness = (cycle, city, trial.left, trial.right, foreign)
                            if key not in arrivals or witness[:2] < arrivals[key][:2]:
                                arrivals[key] = witness
            actual = {t["id"]: t for t in state["shared"]}
            self.assertEqual(set(actual), set(inherited) | set(arrivals))
            lengths = dict.fromkeys(loom.PRIMITIVES, 1)
            for key, tool in actual.items():
                lengths[key] = lengths[tool["left"]] + lengths[tool["right"]]
                self.assertEqual(tool["steps"], lengths[key])
                if key in inherited:
                    self.assertEqual(tool, inherited[key])
                else:
                    self.assertEqual(tool["generation"], generation)
                    self.assertEqual(
                        tuple(tool[k] for k in ("cycle", "society", "left", "right", "cross")), arrivals[key]
                    )
            cross = sum(record[-1] for record in arrivals.values())
            cross_total += cross
            self.assertEqual(
                row["shared"],
                dict(
                    solved=len(actual),
                    new=len(arrivals),
                    longest=max(lengths[k] for k in actual),
                    probes=288,
                    distinct=distinct,
                    cross=cross,
                    rejected=rejected,
                ),
            )
        self.assertGreater(cross_total, 0)
