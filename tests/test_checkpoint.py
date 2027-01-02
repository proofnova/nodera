"""All rosters and outcomes here are disposable synthetic fixtures."""

import hashlib
import json
import random
import unittest
from fractions import Fraction
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import checkpoint, enrollment, live
from nodera.runner import exclusive
from tests.test_live import session


class CheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = live.bank()

    def setUp(self):
        self.enterContext(patch.object(live, "bank", return_value=self.bank))
        self.root = Path(self.enterContext(TemporaryDirectory()))
        (self.root / "sessions").mkdir(mode=0o700)
        self.records = [session(self.bank, n) for n in range(64)]

    def save(self, n=64):
        rows = []
        for i, record in enumerate(self.records[:n]):
            code = f"{i + 90:032x}"
            raw = enrollment._encode(record)
            path = self.root / "sessions" / (code + ".json")
            path.write_bytes(raw)
            path.chmod(0o600)
            rows.append(
                dict(
                    code=code,
                    position=i + 1,
                    state="complete",
                    consented=True,
                    reason=None,
                    sha256=hashlib.sha256(raw).hexdigest(),
                )
            )
        enrollment._save(self.root, dict(version=1, bank=enrollment.BANK, invitations=rows))

    def test_no_interim_scores_or_identifiers(self):
        with (
            patch.object(live, "analyze", side_effect=AssertionError),
            patch.object(checkpoint, "_recount", side_effect=AssertionError),
        ):
            for n in (0, 1, 63):
                self.save(n)
                self.assertEqual(
                    checkpoint.check(self.root),
                    dict(
                        status="pending",
                        required=64,
                        sessions=n,
                        remaining=64 - n,
                        criterion_met=None,
                        live_effect_established=False,
                    ),
                )

    def test_small_randomizations_match_full_enumeration(self):
        for size in range(6):
            signs = list(product((-1, 1), repeat=size))
            for case in product(range(-2, 3), repeat=size):
                tail = sum(
                    sum(d * t for d, t in zip(case, sample, strict=True)) >= sum(case) for sample in signs
                )
                self.assertEqual(checkpoint._probability(case), Fraction(tail, len(signs)))

    def test_both_verdicts_and_all_masks(self):
        self.save()
        positive = checkpoint.check(self.root)
        self.assertEqual(positive["net_extra_correct"], 384)
        self.assertEqual(positive["randomization_p_exact"], str(Fraction(1, 2**384)))
        self.assertTrue(positive["criterion_met"])
        self.assertEqual(positive["distinct_assignment_masks"], 64)
        self.assertTrue(positive["independent_review_required"])
        self.assertFalse(positive["live_effect_established"])
        self.assertNotIn(self.records[0]["session"], json.dumps(positive))
        for row in self.records:
            row["mask"] ^= 63
        self.save()
        negative = checkpoint.check(self.root)
        self.assertFalse(negative["criterion_met"])
        self.assertEqual(negative["net_extra_correct"], -384)
        self.assertEqual(negative["participant_net_changes"]["negative"], 64)
        self.assertEqual(negative["randomization_p_exact"], "1")

    def test_thresholds_and_losses(self):
        for net in (19, 20):
            for row in self.records:
                for answer in row["responses"]:
                    answer["final"] = answer["first"]
            for i in range(net):
                self.records[i]["responses"][0 if i % 2 else 6]["final"] = self.bank["tasks"][
                    0 if i % 2 else 6
                ]["correct"]
            self.save()
            verified = checkpoint.check(self.root)
            self.assertEqual(verified["net_extra_correct"], net)
            self.assertIs(verified["criterion_met"], net == 20)
        self.records[20]["responses"][6]["final"] = self.bank["tasks"][6]["correct"]
        self.records[21]["responses"][0]["first"] = self.bank["tasks"][0]["correct"]
        self.save()
        veto = checkpoint.check(self.root)
        self.assertEqual(veto["gates"], {"benefit": True, "randomization": True, "losses": False})
        self.assertFalse(veto["criterion_met"])

    def test_mixed_records_and_disagreement(self):
        rng = random.Random(108)
        for row in self.records:
            for answer in row["responses"]:
                answer.update(first=rng.randrange(3), final=rng.randrange(3))
        self.save()
        actual = checkpoint.check(self.root)
        self.assertTrue(actual["numerical_cross_check"])
        self.assertEqual(sum(actual["participant_net_changes"].values()), 64)
        with patch.object(live, "_tail", return_value=Fraction(0)):
            with self.assertRaisesRegex(ValueError, "disagree"):
                checkpoint.check(self.root)

    def test_locked_or_modified_roster_fails_privately(self):
        self.save(1)
        with exclusive(self.root), self.assertRaisesRegex(ValueError, "busy"):
            checkpoint.check(self.root)
        path = next((self.root / "sessions").iterdir())
        path.write_text("PRIVATE")
        with self.assertRaisesRegex(ValueError, "^cannot validate private roster and responses$"):
            checkpoint.check(self.root)
        self.assertEqual(path.read_text(), "PRIVATE")
