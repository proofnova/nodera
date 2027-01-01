"""Public reports in both languages, including missing observations and adverse outcomes."""

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import chronicle, frontier, metrics
from nodera.briefs import explain
from nodera.core import Config
from nodera.engine import Engine

REPORTS = Path(__file__).resolve().parents[1] / "reports"
EXAMPLES = {
    "frontier": "frontier/example/frontier.json",
    "civilization": "civilization/example/civilization.json",
    "world": "t18-summary.json",
    "experiment": "reference/comparison.csv",
    "frontier_study": "frontier/study/study.csv",
    "civilization_study": "civilization/shift/study.csv",
}
SECRET = "private-memo-NEVER-QUOTE"


def example(kind):
    return json.loads((REPORTS / EXAMPLES[kind]).read_text(encoding="utf-8"))


class BriefTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def save(self, data, name="frontier.json"):
        target = self.path / name
        target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return target

    def invalid(self, path):
        with self.assertRaises(ValueError) as caught:
            explain(path)
        self.assertNotIn(SECRET, str(caught.exception))
        self.assertNotIn(str(self.path), str(caught.exception))

    def test_all_exports_fit_chat_and_keep_evidence_caveat_and_action(self):
        for kind, name in EXAMPLES.items():
            for language in ("ko", "en"):
                with self.subTest(kind=kind, language=language):
                    path = REPORTS / name
                    brief = explain(path, language)
                    if kind != "world":
                        self.assertEqual(brief, explain(path.parent, language))
                    self.assertEqual(
                        set(brief),
                        {
                            "kind",
                            "language",
                            "title",
                            "summary",
                            "evidence",
                            "impact",
                            "caution",
                            "next_step",
                            "details",
                            "text",
                        },
                    )
                    self.assertEqual((brief["kind"], brief["language"]), (kind, language))
                    self.assertTrue(brief["details"])
                    self.assertTrue(all(set(d) == {"title", "text"} for d in brief["details"]))
                    text = brief["text"]
                    self.assertLessEqual(len(text), 850)
                    self.assertIn(brief["evidence"][0], text)
                    for key in ("title", "summary", "impact", "caution", "next_step"):
                        self.assertTrue(brief[key])
                        self.assertIn(brief[key], text)
                    if language == "en":
                        self.assertNotRegex(json.dumps(brief, ensure_ascii=False), r"[가-힣]")
                    else:
                        self.assertRegex(text, r"[가-힣]")

    def test_known_losses_are_visible_even_when_the_average_is_positive(self):
        front = explain(REPORTS / "frontier/study")
        self.assertIn("+10.47", front["summary"])
        self.assertIn("뒤진 경우 4회", front["text"])
        civ = explain(REPORTS / "civilization/example")
        for value in ("+2.92%p", "+15.81%p", "11.36%p", "28개"):
            self.assertIn(value, civ["text"])
        self.assertTrue(any("폐기" in d["title"] and "12건 중 2건" in d["text"] for d in civ["details"]))
        self.assertIn("-0.05 pp", explain(REPORTS / "reference", "en")["text"])
        self.assertIn("7 of 24", explain(REPORTS / "civilization/shift", "en")["text"])
        self.assertIn("+7.44", explain(REPORTS / "civilization/stable")["text"])

    def test_real_negative_frontier_outcome_and_reconstructed_parent_tools(self):
        negative = frontier.simulate(dict(seed=2, societies=3, budget=32, tapestry=None), 3)
        path = self.save(negative)
        self.assertIn("1 fewer task", explain(path, "en")["text"])
        self.assertIn("1개 덜", explain(self.path)["text"])
        shown = explain(REPORTS / "frontier/example")
        source = example("frontier")
        self.assertEqual(len(shown["details"]), source["generations"] + len(source["tools"]))
        self.assertTrue(any("T35 → T59" in x["text"] for x in shown["details"]))

    def test_no_scores_or_descendant_pairs_are_not_zero_effects(self):
        with Engine(Config(agents=2, turns=1, policy="idle")) as engine:
            summary = metrics.summarize(engine.run(), engine.events())
        path = self.save(summary, "summary.json")
        self.assertIn("no scored forecasts", explain(path, "en")["text"])
        self.assertNotIn("0.00%", explain(path)["text"])
        attrs = dict.fromkeys(
            (
                "dreams",
                "proposals",
                "accepted",
                "rejected",
                "retired",
                "inherited",
                "inherited_works",
                "new_works",
                "remixes",
                "signals",
                "hits",
                "trials",
                "early_hits",
                "early_trials",
                "used",
                "correct",
                "active",
            ),
            0,
        )
        row = dict(attrs, generation=1, condition="inherit", seed=1, agents=8, last_turn=1)
        for rows in ([row], [row, dict(row, condition="reset")]):
            chronicle.build(rows, self.path)
            brief = explain(self.path / "civilization.json")
            self.assertIn("비교할 수 있는 후속 세대가 없습니다", brief["summary"])
            self.assertNotIn("0.00%", brief["text"])

    def test_untrusted_free_text_names_paths_and_identifiers_are_never_published(self):
        world = example("world")
        world["run_id"] = SECRET
        world["balances"] = {SECRET: world["remaining"]}
        world["works"]["learning"][0]["listener"] = SECRET
        world["events"] = [{"actor": SECRET, "message": SECRET}]
        world["private"] = str(self.path)
        front = example("frontier")
        front["primitives"][0]["name"] = SECRET
        for report, name in ((world, "summary.json"), (front, "frontier.json")):
            rendered = json.dumps(explain(self.save(report, name)), ensure_ascii=False)
            self.assertNotIn(SECRET, rendered)
            self.assertNotIn(str(self.path), rendered)
            self.assertNotIn("a01", rendered)
        path = self.path / "comparison.csv"
        with (REPORTS / EXAMPLES["experiment"]).open(encoding="utf-8") as source:
            rows = list(csv.reader(source))[:4]
        rows[1][rows[0].index("run_id")] = SECRET
        with path.open("w", encoding="utf-8", newline="") as output:
            csv.writer(output).writerows(rows)
        self.assertNotIn(SECRET, json.dumps(explain(path)))

    def test_rejects_bad_numbers_forged_references_and_unknown_states(self):
        for field, value in (
            ("solved", True),
            ("cross", -1),
            ("new", 2.5),
            ("probes", "384"),
            ("solved", 2**90),
        ):
            data = example("frontier")
            data["timeline"][1]["shared"][field] = value
            self.invalid(self.save(data))
        for field, value in (("id", SECRET), ("left", "t500"), ("right", SECRET), ("cross", 1)):
            data = example("frontier")
            data["tools"][0][field] = value
            self.invalid(self.save(data))
        for key, value in (("state", SECRET), ("word", "<&"), ("meaning", 2)):
            data = example("civilization")
            data["discoveries"][0][key] = value
            self.invalid(self.save(data, "civilization.json"))
        for bad in (float("nan"), float("inf"), -102, True):
            data = example("civilization")
            data["transfer"]["early"]["mean_gap_pp"] = bad
            self.invalid(self.save(data, "civilization.json"))
        for key, value in (("policy", SECRET), ("reason", SECRET), ("services", None)):
            data = example("world")
            data[key] = value
            self.invalid(self.save(data, "summary.json"))

    def test_csv_rejects_partial_pairs_repeats_and_untrusted_columns(self):
        for kind, n in (("frontier_study", 4), ("civilization_study", 2), ("experiment", 4)):
            source = REPORTS / EXAMPLES[kind]
            with source.open(encoding="utf-8") as file:
                rows = list(csv.reader(file))[:n]
            target = self.path / source.name
            for bad in (
                rows[:-1],
                rows + rows[1:],
                [rows[0] + ["private"], *[r + [SECRET] for r in rows[1:]]],
            ):
                with target.open("w", encoding="utf-8", newline="") as file:
                    csv.writer(file).writerows(bad)
                self.invalid(target)
        path = self.path / "study.csv"
        path.write_text("seed,arm,arm\n0,shared,shared\n", encoding="utf-8")
        self.invalid(path)

    def test_rejects_unsupported_or_excessive_sources_before_opening_them(self):
        raw = self.save({"secret": SECRET}, "events.jsonl")
        link = self.path / "summary.json"
        link.symlink_to(raw)
        large = self.path / "comparison.csv"
        with large.open("wb") as f:
            f.truncate((16 << 20) + 1)
        with patch("builtins.open", side_effect=AssertionError("unexpected read")):
            for path in (link, raw, large, self.path):
                self.invalid(path)
        with self.assertRaises(ValueError):
            explain(REPORTS / "reference", SECRET)
        dup = self.path / "frontier.json"
        dup.write_text('{"schema_version": 1, "schema_version": 1}', encoding="utf-8")
        self.invalid(dup)

    def test_longest_timeline_stays_bounded_and_does_not_expand_ancestry(self):
        report = frontier.simulate(dict(seed=17, societies=1, budget=1, tapestry=None), 256)
        brief = explain(self.save(report), "en")
        self.assertEqual(len(brief["details"]), 256 + len(report["tools"]))
        self.assertLessEqual(len(brief["details"]), 320)
        self.assertLessEqual(len(brief["text"]), 850)
        self.assertLessEqual(len(brief["text"].split()), 160)
