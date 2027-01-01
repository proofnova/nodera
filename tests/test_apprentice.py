"""Guard the one-way handoff, the later intervention and their public evidence."""

import csv
import hashlib
import html
import io
import json
import re
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import apprentice, briefs, revision, teaching_audit
from tools import apprentice_packets, apprentice_view, study_revision

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


class TeachingTests(unittest.TestCase):
    def test_registered_rules_and_pins(self):
        for module in (study_revision, study_revision.first):
            for name, digest in module.PINS.items():
                raw = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(hashlib.sha256(raw).hexdigest(), digest, name)
        self.assertEqual(list(apprentice.lessons()), list(apprentice.RULES))
        self.assertEqual(len(apprentice.RULES), 30)
        for entry in apprentice.lessons().values():
            self.assertLessEqual(len(entry["title"]), 65)
            self.assertLessEqual(len(entry["rule"]), 1600)
            self.assertNotIn("[[", entry["rule"])

    def test_no_query_or_filenames_in_teaching_packets(self):
        tasks = {
            s: {
                f"{s}-{k:02}.json": dict(
                    train=[dict(input=[[0]], output=[[1]], extra="private")],
                    test=[dict(input=[[3]], output=[[8]])],
                )
                for k in range(20)
            }
            for s in ("training", "evaluation")
        }
        packets = apprentice_packets.packets(tasks)
        self.assertEqual(list(packets), list("abc"))
        self.assertEqual(list(map(len, packets.values())), [10] * 3)
        for item in packets.values():
            self.assertTrue(all(v == [dict(input=[[0]], output=[[1]])] for v in item.values()))
        rows = [
            dict(
                lesson=k, taught="0", assigned_status="demo_wrong", task="training-01.json", split="training"
            )
            for k in ("06", "07", "18", "21", "30")
        ]
        later = json.loads(study_revision.packet(tasks, rows))
        self.assertEqual(later["06"]["queries"], [[[3]]])
        self.assertEqual(set(later["07"]), {"title", "rule", "failure", "train", "queries"})

    def test_unlabeled_example_and_input_validation(self):
        data = json.loads((ROOT / "examples/lesson.json").read_text())
        demos = [(p["input"], p["output"]) for p in data["train"]]
        for module in (apprentice, revision):
            self.assertEqual(
                module.proposals(demos, data["query"]),
                [dict(rule="lesson/03", output=[[0, 4, 0], [6, 6, 0]])],
            )
            for bad in ([], [[True]], [[0], [9, 1]], [[2] * 31], [[10]], [[1.0]]):
                with self.assertRaises(ValueError):
                    module.proposals(demos, bad)
            with self.assertRaises(ValueError):
                module.predict([], [[[1]]])

    def test_gate_takes_all_examples_and_deduplicates_outputs(self):
        def choose(i):
            return lambda g: g if g[0][0] < 2 else [[i]]

        rules = {
            "01": lambda g: [[0]],
            "02": lambda g: g if g[0][0] < 2 else None,
            "03": choose(4),
            "04": choose(4),
            "05": choose(5),
            "06": choose(6),
            "07": choose(7),
        }
        with patch.object(apprentice, "RULES", rules):
            result = apprentice.predict([([[0]], [[0]]), ([[1]], [[1]])], [[[9]]])
        self.assertEqual((result["01"]["gate"], result["01"]["failed"]), ("wrong", 1))
        self.assertEqual(result["02"]["answers"], [("abstain", None)])
        self.assertEqual([k for k, _ in apprentice.ranked(result, 0)], ["03", "05", "06"])
        self.assertEqual(apprentice._apply(lambda g: [[11]], [[0]]), ("invalid", None))
        self.assertEqual(apprentice._apply(lambda g: g[2], [[0]]), ("error", None))

    def test_all_queries_are_required(self):
        record = {"gate": "fit", "answers": [("grid", ((1,),)), ("abstain", None)]}
        self.assertEqual(study_revision.first._result(record, [((1,),), ((1,),)]), "query_abstain")
        record["answers"][1] = ("grid", ((2,),))
        self.assertEqual(study_revision.first._result(record, [((1,),), ((1,),)]), "query_wrong")

    def test_recount_does_not_pool_or_relabel_results(self):
        report = teaching_audit.verify(REPORTS)
        self.assertEqual(report["apprentice"]["taught"], 25)
        self.assertEqual(report["revision"]["retained"], 25)
        self.assertEqual(report["revision"]["repaired"], 5)
        for name in ("apprentice", "revision"):
            self.assertTrue(report[name]["criterion_met"])
            self.assertFalse(report[name]["transfer_met"])
        first, rows = teaching_audit._load(REPORTS, "apprentice")
        second, revised = teaching_audit._load(REPORTS, "revision")
        next(r for r in revised if r["cohort"] == "missed")["cohort"] = "other"
        with self.assertRaises(ValueError):
            teaching_audit._second(revised, second, rows)
        next(r for r in rows if r["lesson"])["rotated_lesson"] = "00"
        with self.assertRaises(ValueError):
            teaching_audit._first(rows, first)

    def test_offline_explorer_matches_both_tables(self):
        raw = (REPORTS / "apprentice/explorer.html").read_bytes().replace(b"\r\n", b"\n")
        page = raw.decode()
        cards = json.loads(html.unescape(page.split('<template id="data">')[1].split("</template>")[0]))
        self.assertEqual(len(cards), 30)
        self.assertEqual(sum(len(c["tests"]) for c in cards), 37)
        self.assertFalse(re.search(r"<script[^>]+src=|fetch\(|localStorage", page))
        for key, field in (("apprentice", "prediction"), ("revision", "revised")):
            table = csv.DictReader(io.StringIO((REPORTS / key / "trials.csv").read_text()))
            rows = {r["lesson"]: r for r in table if r["lesson"]}
            for c in cards:
                row = rows[c["label"]]
                self.assertEqual(c["name"], row["task"])
                self.assertEqual(
                    [int(t[field] == t["output"]) for t in c["tests"]],
                    list(map(int, row["ranks"].split("|"))),
                )
        license_text = html.unescape(page.split('<pre lang="en">')[1].split("</pre>")[0])
        self.assertIn("Apache License", license_text)
        self.assertEqual(apprentice_view.render(cards, license_text), raw)
        cards[0]["rule"] = "</template><script>alert(1)</script>"
        self.assertNotIn(b"<script>alert(1)", apprentice_view.render(cards, license_text))

    def test_modified_evidence_fails_closed(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for key in ("apprentice", "teaming", "revision"):
                path = root / key
                path.mkdir()
                for file in ("trials.csv", "summary.json"):
                    shutil.copyfile(REPORTS / key / file, path / file)
            for key in ("apprentice", "teaming", "revision"):
                summary = root / key / "summary.json"
                for lang in ("ko", "en"):
                    text = briefs.explain(summary, lang)["text"]
                    self.assertLessEqual(len(text), 850)
                    self.assertNotIn("assignmentId", text)
                for file in (root / key / "trials.csv", summary):
                    prior = file.read_bytes()
                    file.write_bytes(prior + b" ")
                    with self.assertRaises(ValueError):
                        teaching_audit.verify(root)
                    if file == summary:
                        with self.assertRaises(ValueError):
                            briefs.explain(file, "ko")
                    file.write_bytes(prior)


if __name__ == "__main__":
    unittest.main()
