"""Verify the fixed label budget, independent folds, and recorded recipient decisions."""

import csv
import hashlib
import io
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import adaptation as audit
from tools import study_adaptation as study

ROOT = Path(__file__).resolve().parents[1] / "reports"
TRIALS = ROOT / "adaptation" / "trials.csv"
PREVIOUS = ROOT / "measurements" / "trials.csv"


class AdaptationTests(unittest.TestCase):
    def test_filter_and_first_label_per_group(self):
        rows = study.grouped("F,0.200,0.105,0.1,1\nM,0.205,0.100,0.1,2\nI,1,1,0,1\nF,2,1,7,5\n")
        self.assertEqual(list(rows), ["0.1525,0.1000", "1.5000,7.0000"])
        self.assertEqual([y for _, y in rows["0.1525,0.1000"]], [1, 2])

    def test_selection_depends_on_dimensions_only_and_never_uses_the_holdout(self):
        groups = study.grouped("".join(f"F,{i},{i},1,{y}\n" for i in range(1, 26) for y in (1, 2)))
        order = sorted(groups, key=lambda k: hashlib.sha256(k.encode()).hexdigest())
        splits = list(study.splits(groups))
        self.assertEqual(len(splits), 100)
        for fold, repeat, train, test in splits:
            held = set(order[fold::5])
            pool = [k for k in order if k not in held]
            pool.sort(key=lambda k: hashlib.sha256(f"{repeat}|{k}".encode()).hexdigest())
            self.assertEqual(train, [groups[k][0] for k in pool[:8]])
            self.assertEqual(len(set(x for x, _ in train)), 8)
            self.assertCountEqual(test, [row for k in held for row in groups[k]])
            self.assertTrue(set(x for x, _ in train).isdisjoint(x for x, _ in test))

    def test_singular_regression_excluded_from_only_its_comparison(self):
        rows = [((x, 1), x * x) for x in range(1, 9)]
        run = study.score("abalone", 0, 0, rows, [((9, 1), 81)], (4, 2))
        self.assertEqual(run["continuous_sum"], "singular")
        self.assertEqual(audit._comparison([run], "continuous")["runs"], 0)
        self.assertEqual(audit._comparison([run], "local")["runs"], 1)

    def test_aggregate_validation_and_known_decisions(self):
        prior = PREVIOUS.read_text(encoding="utf-8")
        text = TRIALS.read_text(encoding="utf-8")
        result = audit.recount(text, prior)
        self.assertFalse(result["criterion_met"])
        self.assertTrue(result["repair_met"])
        main = result["abalone"]
        self.assertEqual((main["accepted"], main["winning_folds"], main["predictions"]), (43, 0, 83500))
        self.assertEqual([main["comparisons"]["local"][k] for k in ("wins", "ties", "losses")], [7, 66, 27])
        self.assertAlmostEqual(main["mae"]["selected"], 0.08632229836)
        self.assertEqual(main["singular"], 0)
        for i, key, value in (
            (0, "train", "9"),
            (0, "test", "2"),
            (1, "peer_a", "3"),
            (1, "repeat", "0"),
            (0, "accepted", "0"),
            (0, "selected_sum", "0"),
            (0, "penalty", "nan"),
            (102, "linear_sum", "7"),
            (108, "a", "2.5"),
        ):
            rows = list(csv.DictReader(io.StringIO(text)))
            rows[i][key] = value
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=audit.COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.recount(buf.getvalue(), prior)

    def test_published_files_and_source_pins(self):
        result = audit.verify(ROOT)
        self.assertEqual(result["protocol_commit"], audit.PROTOCOL)
        root = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(ROOT / "adaptation", root / "adaptation")
        (root / "measurements").mkdir()
        shutil.copy(PREVIOUS, root / "measurements")
        for path in (
            root / "adaptation" / "summary.json",
            root / "adaptation" / "trials.csv",
            root / "measurements" / "trials.csv",
        ):
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                audit.verify(root)
            path.write_bytes(data)
        (root / "trees.csv").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            study.generate(root)
