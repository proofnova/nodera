"""All tests run without the original IQ1 images, private records or Pillow."""

import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import matrix_rule, reasoning
from tools import check_reasoning, study_reasoning

ROOT = Path(__file__).resolve().parents[1] / "reports"


class ReasoningTests(unittest.TestCase):
    def test_prepared_choices_and_answer_ranks_are_recoverable(self):
        report = json.loads((ROOT / "reasoning/summary.json").read_bytes())
        seed = bytes.fromhex(report["shuffle_seed_hex"])
        for i, row in enumerate(report["items"], 1):
            order = study_reasoning.permutation(seed, i)
            self.assertEqual(sorted(order), list(range(1, 9)))
            self.assertEqual(row["key"], study_reasoning.LABELS[order.index(8)])
            self.assertEqual(row["key"], reasoning.answer(seed, i))
        other = bytes(32)
        with self.assertRaisesRegex(ValueError, "shuffle seed"):
            reasoning.summarize(reasoning.predictions(ROOT), other, report["items"], report["histograms"], 0)

    def test_baseline_cannot_peek_at_missing_cell_or_metadata(self):
        black, white = bytes(30000), bytes([255]) * 30000
        prompt = bytearray([255]) * 270000
        options = [black] * 7 + [white]
        self.assertEqual(matrix_rule.choose(bytes(prompt), options), "H")
        for y in range(200, 300):
            start = (y * 300 + 200) * 3
            prompt[start : start + 300] = bytes(300)
        self.assertEqual(matrix_rule.choose(bytes(prompt), options), "H")
        self.assertEqual(matrix_rule.choose(bytes(prompt), [white] * 8), "A")
        with self.assertRaises(ValueError):
            matrix_rule.choose(bytes(prompt), options + [white])

    def test_group_and_score_checks(self):
        data = reasoning.verify(ROOT)
        self.assertFalse(data["criterion_met"])
        self.assertTrue(data["agent_above_mean_all_blocks"])
        all_items = data["groups"]["all"]
        self.assertEqual((all_items["human_correct"], all_items["p95"], all_items["maximum"]), (4924, 20, 24))
        self.assertEqual(all_items["program"]["correct"], 7)
        self.assertEqual(all_items["agent"]["correct"], 23)
        self.assertFalse(all_items["agent"]["above_maximum"])
        self.assertEqual(sum(all_items["agent"]["rows_" + k] for k in ("below", "above", "tied")), 400)
        self.assertFalse(data["groups"]["first"]["agent"]["above_p95"])

    def test_strict_gates_and_histogram_integrity(self):
        items = [dict(human_correct=400, key="A")]
        choices = [dict(agent="A", program="A")]
        result = reasoning.block(items, [0, 400], choices)
        self.assertFalse(result["program"]["above_mean"])
        self.assertFalse(result["program"]["above_p95"])
        self.assertEqual(result["agent"]["rows_tied"], 400)
        for corrupt in ([1, 399], [0, 399], [0, True], [0, 400, 0]):
            with self.assertRaises(ValueError):
                reasoning.block(items, corrupt, choices)

    def test_unexplained_codes_do_not_remove_observations(self):
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([*(f"Q{i}" for i in range(1, 26)), "score", "gender", "age"])
        writer.writerow(["10", "NA", "", "0", "1", "7", "other"] + ["1"] * 18 + ["3", "x", "x"])
        items = [dict.fromkeys(reasoning.RESPONSES, 0) for _ in range(25)]
        hist, discrepancies = study_reasoning.responses(buf.getvalue(), items)
        self.assertEqual(discrepancies, 1)
        self.assertEqual(hist["all"][1], 1)
        self.assertEqual(sum(i["missing"] for i in items), 3)
        self.assertEqual(sum(i["unrecognized"] for i in items), 1)
        self.assertEqual(sum(i["wrong"] for i in items), 20)

    def test_damaged_archive_and_changed_prediction_files_rejected(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root / "IQ1.zip"
        path.write_bytes(b"not the pinned file")
        with self.assertRaisesRegex(ValueError, "IQ1"):
            study_reasoning.sheets(path, bytes(32))
        with self.assertRaisesRegex(ValueError, "IQ1"):
            check_reasoning.check(path, ROOT)
        folder = root / "reasoning"
        folder.mkdir()
        (folder / "predictions.json").write_bytes((ROOT / "reasoning/predictions.json").read_bytes() + b" ")
        with self.assertRaises(ValueError):
            reasoning.predictions(root)

    def test_optimistic_sensitivity_retains_all_rows(self):
        rows = [["0"] * 25 for _ in range(400)]
        fake = {"groups": {}, "histograms": {}}
        for name, (a, b) in reasoning.BLOCKS.items():
            fake["groups"][name] = {k: dict(correct=0) for k in reasoning.METHODS}
            fake["histograms"][name] = [400] + [0] * (b - a)
        stress = check_reasoning.sensitivity(rows, fake)["all_zero_codes_given_credit"]["all"]
        self.assertEqual((stress["zeros"], stress["p95"], stress["human_mean"]), (10000, 25, 25))
        self.assertEqual(stress["agent"]["rows_above"], 400)
        with self.assertRaises(ValueError):
            check_reasoning.sensitivity(rows[:399], fake)
