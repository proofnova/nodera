"""Invented examples and scores test the text benchmark without downloading any source rows."""

import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import strings_audit as audit
from tools import study_strings as study


def _rows(earlier=17, solved=20):
    rows = []
    for size, count in audit.SIZES.items():
        for _ in range(count):
            index = len(rows)
            # All one-demo tasks succeed. Their gains must not count toward the primary criterion.
            old = "hit" if 21 <= index < 21 + earlier else "abstain"
            new = "hit" if index < 21 + solved else "miss"
            rows.append(
                dict(
                    task=str(index + 1),
                    inputs=str(size),
                    elementary="|".join([old] * size),
                    full="|".join([new] * size),
                    predictions_sha256=f"{index:064x}",
                )
            )
    return rows


class StringStudyTests(unittest.TestCase):
    def test_extract_literals_only_and_group_duplicates_before_folding(self):
        raw = b'(constraint (= (f "a (b)" 1) "a b"))\n(constraint (= (f "" 2) "none"))\n'
        task, signature, count = study._parse(raw + raw.splitlines(keepends=True)[0])
        self.assertEqual((signature, count), ("SIS", 3))
        self.assertEqual(task, [(("a (b)", 1), "a b"), (("", 2), "none")])
        for bad in (b'"x"', b"true", b'(f "recursive")', b'"ok")) (unexpected'):
            with self.assertRaises(ValueError):
                study._parse(raw + b'(constraint (= (f "" 2) ' + bad + b"))")
        with self.assertRaises(ValueError):
            study._parse(b'(constraint (= (f "a") 1))\n(constraint (= (f "a") true))')

    def test_holdout_is_absent_and_all_predictions_precede_grading(self):
        tasks = [[((char,), char.upper()) for char in chars] for chars in ("abc", "xy")]
        seen = []
        status = study._status

        def predict(demos, query):
            i = len(seen)
            task = tasks[0 if i < 3 else 1]
            self.assertEqual(demos, [pair for pair in task if pair[0] != query])
            seen.append(query)
            demos.clear()
            return None, dict(rule="private-annotation", output=query[0].upper())

        def grade(entry, target):
            self.assertEqual(len(seen), 5)
            return status(entry, target)

        with patch.object(study, "predict", predict), patch.object(study, "_status", grade):
            rows = study.trials(tasks)
        self.assertEqual(seen, [(x,) for x in "abcxy"])
        self.assertEqual(rows[0]["elementary"], "abstain|abstain|abstain")
        self.assertEqual(rows[0]["full"], "hit|hit|hit")
        self.assertNotIn("private-annotation", json.dumps(rows))
        self.assertEqual(len(tasks[0]), 3)

    def test_typed_outputs_and_retention_even_when_elementary_is_wrong(self):
        def answer(x):
            return dict(rule="constant", output=x)

        self.assertEqual(study._status(answer(True), 1), "miss")
        self.assertEqual(study._status(answer(0), False), "miss")
        self.assertEqual(study._status(answer("1"), 1), "miss")
        self.assertEqual(study._status(answer(False), False), "hit")
        for changed in [None, answer(True), answer(1.0), answer("1"), dict(rule="other", output=1)]:
            with (
                patch.object(study, "predict", return_value=(answer(1), changed)),
                self.assertRaises(ValueError),
            ):
                study.trials([[(("x",), 2), (("y",), 3)]])

    def test_thresholds_depend_only_on_the_primary_tasks(self):
        result = audit.summarize(_rows())
        self.assertTrue(result["criterion_met"])
        self.assertEqual(result["primary"]["tasks"], 79)
        self.assertEqual(result["primary"]["inputs"], 319)
        self.assertEqual(result["one_demo"]["full"]["hits"], 42)
        self.assertEqual(result["total"]["inputs"], 361)
        self.assertEqual(result["primary"]["gained"], 3)
        self.assertFalse(audit.summarize(_rows(earlier=18))["criterion_met"])
        self.assertFalse(audit.summarize(_rows(earlier=16, solved=19))["criterion_met"])
        rows = _rows()
        rows[40]["full"] = "hit|miss|hit"
        self.assertFalse(audit.summarize(rows)["criterion_met"])

    def test_reject_changed_status_duplicate_task_and_malformed_digest(self):
        rows = _rows()
        for change in [
            dict(task="2"),
            dict(inputs="02"),
            dict(full="hit"),
            dict(full="hit|partial"),
            dict(elementary="hit|miss"),
            dict(predictions_sha256="f" * 63),
            dict(answer="extra"),
        ]:
            with self.assertRaises(ValueError):
                audit.summarize([rows[0] | change, *rows[1:]])
        with self.assertRaises(ValueError):
            audit.summarize(rows[:-1])

    def test_fake_source_replay_and_checksum_gate(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        data = root / "data"
        data.mkdir()
        source = root / "nodera" / "text_rules.py"
        source.parent.mkdir()
        source.write_bytes(b"# artificial test fixture\n")
        sizes = [size for size, n in audit.SIZES.items() for _ in range(n)]
        signatures = [types for types, n in study.TYPES.items() for _ in range(n)]
        manifest = ""
        for i, (size, signature) in enumerate(zip(sizes, signatures, strict=True)):
            lines = []
            for j in range(size):
                values = {"S": f'"not-for-export-{i}-{j}"', "I": str(i * 100 + j), "B": "false"}
                args = " ".join(values[t] for t in signature[:-1])
                lines.append(f"(constraint (= (f {args}) {values[signature[-1]]}))\n")
            if i == 0:
                lines.append(lines[0])
            path = data / f"{i:03}.sl"
            path.write_bytes("".join(lines).encode("ascii"))
            manifest += f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        self.enterContext(patch.object(audit, "MANIFEST", hashlib.sha256(manifest.encode()).hexdigest()))
        self.enterContext(patch.object(study, "PROGRAM_SHA", hashlib.sha256(source.read_bytes()).hexdigest()))
        self.enterContext(patch.object(study, "ROOT", root))
        stub = self.enterContext(patch.object(study, "predict", return_value=(None, None)))
        args = ["--programs-commit", "1" * 40, "--data", str(data)]
        folder = root / "strings"
        with redirect_stdout(io.StringIO()):
            study.main([*args, "--out", str(folder)])
            study.main([*args, "--check", str(folder)])
        self.assertEqual(stub.call_count, 2 * 361)
        table = folder / "trials.csv"
        self.assertNotIn("not-for-export", table.read_text())
        report = json.loads((folder / "summary.json").read_bytes())
        with patch.object(audit, "_published", return_value=report):
            result = audit.verify(root)
            self.assertEqual(result["total"]["full"]["abstentions"], 361)
            report["criterion_met"] = 0
            with self.assertRaises(ValueError):
                audit.verify(root)
            report["criterion_met"] = False
            table.write_bytes(table.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                audit.verify(root)
        with self.assertRaises(ValueError):
            study.generate(data, "invalid")
        source.write_bytes(b"# altered\n")
        with self.assertRaises(ValueError):
            study.generate(data, "1" * 40)
        path.write_bytes(b"invalid\n")
        with self.assertRaises(ValueError):
            study.load_tasks(data)
        self.assertEqual(stub.call_count, 2 * 361)
