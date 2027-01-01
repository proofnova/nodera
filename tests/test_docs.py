"""Keep the shipped documentation and examples runnable from a source checkout."""

import json
import re
import tomllib
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

from nodera import __version__, metrics, scenario
from nodera.core import SERVICE
from nodera.engine import Engine

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
FENCES = re.compile(r"^```(\w*)[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)


def local_links(doc):
    text = FENCES.sub("", doc.read_text(encoding="utf-8"))
    markdown = re.findall(r"(!?)\[[^\]\n]*\]\(([^)\s]+)", text)
    html = re.findall(r"""\b(src|href)\s*=\s*["']([^"']+)["']""", text)
    for kind, url in markdown + html:
        link = urlsplit(url)
        if link.scheme or link.netloc or not link.path:
            continue
        path = (doc.parent / unquote(link.path)).resolve()
        if not path.is_relative_to(ROOT / "runs"):
            yield path, kind in ("!", "src")


class DocumentationTests(unittest.TestCase):
    def test_local_links_and_readme_image(self):
        docs = [README, *(ROOT / "docs").rglob("*.md"), *(ROOT / "reports").rglob("*.md")]
        images = []
        for doc in docs:
            for target, image in local_links(doc):
                with self.subTest(document=doc.name, target=target):
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists())
                    if image and doc == README:
                        self.assertTrue(target.is_file() and target.stat().st_size > 0)
                        images.append(target)
        self.assertTrue(images, "README needs a local image")

    def test_package_version(self):
        with (ROOT / "pyproject.toml").open("rb") as project:
            self.assertEqual(tomllib.load(project)["project"]["version"], __version__)

    def test_documented_actions_and_reference_summary_match_t18(self):
        with Engine(scenario.configuration()) as engine:
            run = engine.run()
            summary = metrics.summarize(run, engine.events())
            accepted = {
                json.dumps(event["data"]["action"], sort_keys=True)
                for event in engine.events()
                if event["kind"] == "action" and event["data"]["status"] == "accepted"
            }
        demonstrated = set()
        for name in ("personal.md", "social.md"):
            text = (ROOT / "docs" / name).read_text(encoding="utf-8")
            for language, block in FENCES.findall(text):
                if language not in ("json", "jsonl"):
                    continue
                for example in block.splitlines() if language == "jsonl" else [block]:
                    with self.subTest(document=name, example=example):
                        action = json.loads(example)
                        self.assertIn(json.dumps(action, sort_keys=True), accepted)
                        demonstrated.add(SERVICE[action["type"]])
        self.assertEqual(demonstrated, set(metrics.SERVICES))

        published = json.loads((ROOT / "reports/t18-summary.json").read_text(encoding="utf-8"))
        for record in (published, summary):
            del record["elapsed_seconds"], record["run_id"]
        self.assertEqual(published, summary)


class PublishedCivilizationTests(unittest.TestCase):
    def test_study_claims_recompute_from_public_pair_counts(self):
        import csv
        from statistics import mean

        # Recalculate the headlines without the aggregation implementation.
        root = ROOT / "reports" / "civilization"
        for folder, early, overall, retired in (
            ("stable", [23.74, 28.55, 29.28], 7.44, 0),
            ("shift", [23.74, -10.94, 29.17], 3.82, 16),
        ):
            with (root / folder / "pairs.csv").open(encoding="utf-8") as file:
                pairs = list(csv.DictReader(file))
            self.assertTrue(all(v.isdecimal() for row in pairs for v in row.values()))
            self.assertEqual(len(pairs), 32)
            self.assertEqual(
                {(int(r["founder_seed"]), int(r["generation"])) for r in pairs},
                {(index * 10000 + 1, g) for index in range(8) for g in range(1, 5)},
            )

            def gap(row, period=""):
                def rate(mode):
                    return int(row[mode + period + "hits"]) / int(row[mode + period + "trials"])

                return 100 * (rate("inherit_") - rate("reset_"))

            self.assertTrue(all(gap(r) == 0 for r in pairs if r["generation"] == "1"))
            values = [
                round(mean(gap(r, "early_") for r in pairs if r["generation"] == generation), 2)
                for generation in ("2", "3", "4")
            ]
            self.assertEqual(values, early)
            self.assertEqual(round(mean(gap(r) for r in pairs if r["generation"] != "1"), 2), overall)
            self.assertEqual(sum(int(r["inherit_retired"]) for r in pairs), retired)

    def test_example_chronicle_is_reproducible_from_the_shipped_csv(self):
        import csv
        from tempfile import TemporaryDirectory

        from nodera.chronicle import build

        root = ROOT / "reports" / "civilization" / "example"
        with (root / "generations.csv").open(encoding="utf-8") as file:
            rows = []
            for row in csv.DictReader(file):
                converted = {"condition": row["condition"]}
                for key, value in row.items():
                    if key in ("motifs", "discoveries"):
                        converted[key] = json.loads(value)
                    elif value.isdecimal():
                        converted[key] = int(value)
                rows.append(converted)
        with TemporaryDirectory() as folder:
            build(rows, folder)
            for name in ("generations.csv", "chronicle.md", "civilization.json"):
                self.assertEqual((Path(folder) / name).read_bytes(), (root / name).read_bytes())
