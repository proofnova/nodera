"""Optional SMT checks are independent of simulation and skip without z3-solver."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import prove_overflow as proof

ROOT = Path(__file__).resolve().parents[1]
z3 = proof.z3


@unittest.skipIf(z3 is None, "install the optional proof dependency")
class OverflowProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = proof.prove()

    def test_checked_in_obligations_all_independently_refuted(self):
        published = json.loads((ROOT / "reports/evidence/proof.json").read_bytes())
        self.assertEqual(self.report["policy"], "overflow-v1")
        self.assertEqual(self.report["solver"]["logic"], "QF_LIA")
        self.assertEqual(len(self.report["obligations"]), 10)
        self.assertEqual(set(self.report["obligations"].values()), {"unsat"})
        for key in ("obligations", "witnesses", "lower_reserve_counterexample"):
            self.assertEqual(self.report[key], published[key])

    def test_quantity_and_consent_witnesses_require_real_flows(self):
        rows = self.report["witnesses"]
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(row["result"] == "sat" for row in rows.values()))
        donor, recipient = rows["consenting_donor"], rows["exempt_recipient"]
        self.assertEqual(donor["protected"]["sent"], 5)
        self.assertTrue(recipient["inputs"]["withheld"])
        self.assertEqual(donor["protected"]["sent"], recipient["protected"]["received"])
        self.assertEqual(recipient["protected"]["served"] - recipient["local"]["served"], 5)
        self.assertEqual(rows["exempt_donor"]["protected"]["sent"], 0)
        self.assertEqual(rows["exempt_donor"]["protected"]["spill"], 5)
        self.assertEqual(rows["sharing_paused"]["protected"]["received"], 0)
        for case in rows.values():
            self.assertEqual(case["local"]["stored"], case["protected"]["stored"])

    def test_lower_reserve_fails_on_second_step(self):
        counter = self.report["lower_reserve_counterexample"]
        self.assertEqual(counter["result"], "sat")
        first, second = counter["first"], counter["second"]
        self.assertLess(counter["reserve"], first["inputs"]["capacity"])
        self.assertEqual(first["lower_reserve"]["served"], first["local"]["served"])
        self.assertEqual(first["lower_reserve"]["stored"], 8)
        self.assertEqual(first["local"]["stored"], 24)
        self.assertEqual(second["local"]["served"], 70)
        self.assertEqual(second["lower_reserve"]["served"], 54)
        for mode in ("local", "lower_reserve"):
            self.assertEqual(first[mode]["stored"] + second["captured"], second[mode]["served"])

    def test_sat_negation_fails_if_an_implementation_uses_a_lower_reserve(self):
        inputs = proof._inputs()
        local, less = proof._transition(inputs, reserve=0)
        with self.assertRaisesRegex(RuntimeError, "got sat"):
            proof._refute(inputs, "unchanged_closing_stock", less["stored"] == local["stored"])

    def test_unknown_or_unsat_witness_fails_without_overwriting_previous_evidence(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        output = folder / "proof.json"
        output.write_bytes(b"previous")
        for outcome in (z3.unknown, z3.sat, z3.unsat):
            with (
                patch.object(z3, "SolverFor") as factory,
                patch.object(sys, "argv", ["prove_overflow", "--out", str(output)]),
                redirect_stderr(io.StringIO()),
            ):
                factory.return_value.check.return_value = outcome
                self.assertNotEqual(proof.main(), 0)
                self.assertEqual(output.read_bytes(), b"previous")

    def test_arithmetic_is_not_limited_to_machine_words_or_the_simulator_capacity(self):
        x = proof._inputs()
        large = 10**60
        fixed = dict(
            capacity=large,
            opening=0,
            captured=2 * large + 9,
            demand=large,
            requested=10,
            offered=0,
            sharing=True,
            withheld=False,
        )
        solver = proof._solver(x, fixed)
        _, after = proof._transition(x)
        solver.add(after["sent"] == 9, after["stored"] == large, after["served"] == large)
        self.assertEqual(solver.check(), z3.sat)

    def test_cli_recomputes_evidence_and_rejects_edit(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        output = directory / "result.json"

        def cli(flag):
            with (
                patch.object(sys, "argv", ["prove_overflow", flag, str(output)]),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
            ):
                return proof.main()

        self.assertEqual(cli("--out"), 0)
        self.assertEqual(json.loads(output.read_bytes()), self.report)
        self.assertEqual(cli("--check"), 0)
        output.write_bytes(output.read_bytes().replace(b'"unsat"', b'"sat"', 1))
        self.assertNotEqual(cli("--check"), 0)
