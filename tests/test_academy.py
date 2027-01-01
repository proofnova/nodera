"""Offline checks for curated sources, bibliographic import and the notebook handoff."""

import argparse
import base64
import hashlib
import io
import json
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from nodera import academy, research_cli

SOURCE = dict(
    id="course-reader",
    field="social",
    topic="공동 학습",
    title="Study of group learning",
    url="https://example.org/reader",
    lesson="학습 자료의 이용 조건을 확인한다.",
    question="공동 작업 후 새 문제의 정답률이 바뀌는가?",
    tags=["learning", "measurement"],
)
IMPORT = ("--field", "social", "--topic", "학습", "--tag", "learning", "--tag", "measurement")


class AcademyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.https = self.enterContext(patch.object(academy.http.client, "HTTPSConnection"))
        self.enterContext(patch("socket.create_connection", side_effect=AssertionError("unexpected network")))
        self.client = self.https.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.parser = argparse.ArgumentParser()
        research_cli.arguments(self.parser.add_subparsers(required=True))

    def command(self, *args, reject=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            parsed = self.parser.parse_args(["research", *map(str, args)])
            if reject:
                with self.assertRaises(SystemExit) as caught:
                    research_cli.main(parsed, self.parser)
                self.assertEqual(caught.exception.code, 2)
                self.assertFalse(out.getvalue())
                return err.getvalue()
            self.assertEqual(research_cli.main(parsed, self.parser), 0)
        return json.loads(out.getvalue())

    def test_bundled_sources_cover_all_fields_and_have_cross_field_connections(self):
        records = academy.catalog()
        self.assertEqual({item["field"] for item in records}, set(academy.FIELDS))
        for item in records:
            with self.subTest(source=item["id"]):
                self.assertTrue(item["lesson"] and item["question"])
                self.assertTrue(2 <= len(item["tags"]) <= 6)
                matches = self.command("connect", item["id"])
                self.assertTrue(matches)
                order = []
                for match in matches:
                    other = match["source"]
                    self.assertNotEqual(item["field"], other["field"])
                    common = set(item["tags"]) & set(other["tags"])
                    self.assertTrue(common)
                    self.assertEqual(match["shared_tags"], sorted(common))
                    order.append((-len(common), other["id"]))
                self.assertEqual(order, sorted(order))
        self.https.assert_not_called()

    def test_search_is_conjunctive_and_distinct_from_tag_connections(self):
        library = self.root / "custom.json"
        academy.save(library, [SOURCE])
        found = self.command("search", "GROUP    학습", "--library", library, "--field", "social")
        self.assertEqual(found, [SOURCE])
        self.assertFalse(self.command("search", "group 학습", "--library", library, "--field", "health"))
        self.assertNotIn(SOURCE, self.command("search", "학습"))
        water = self.command("search", "WaTeR")
        links = self.command("connect", "usgs-streamflow")
        self.assertIn("met-water-lilies", {r["id"] for r in water})
        self.assertNotIn("met-water-lilies", {r["source"]["id"] for r in links})
        self.command("connect", "unlisted", reject=True)
        self.https.assert_not_called()

    def test_review_accepts_the_documented_notebook_as_an_unverified_proposal(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "knowledge-atlas.md"
        notebook = json.loads(
            re.search(r"^```json\n(.*?)\n```", path.read_text(encoding="utf-8"), re.M | re.S)[1]
        )
        target = self.root / "notebook.json"
        academy.save(target, notebook)
        result = self.command("review", target)
        self.assertEqual(result["status"], "proposal")
        self.assertEqual(result["notebook"], notebook)
        self.assertEqual([s["id"] for s in result["sources"]], notebook["sources"])
        self.assertEqual(result["shared_tags"], ["calibration", "measurement"])
        for changed in (
            dict(schema_version=True),
            dict(sources=["unknown", "usgs-streamflow"]),
            dict(sources=["usgs-streamflow", "esa-gaia"]),
            dict(sources=["usgs-streamflow"]),
            dict(method=" "),
            dict(question="x" * 501),
            dict(falsifier="a\u202eb"),
            dict(approved=True),
        ):
            with self.subTest(field=list(changed)):
                target.write_text(json.dumps(dict(notebook, **changed)), encoding="utf-8")
                self.command("review", target, reject=True)
        self.https.assert_not_called()

    def test_duplicate_ids_and_sources_are_rejected_across_merged_libraries(self):
        for i, change in enumerate(
            (dict(id="usgs-streamflow"), dict(url=academy.catalog()[0]["url"].upper()))
        ):
            path = self.root / f"extra-{i}.json"
            academy.save(path, [dict(SOURCE, **change)])
            self.command("search", "--library", path, reject=True)
        with self.assertRaises(ValueError):
            academy.validate([SOURCE] * 501)

    def test_corrupt_metadata_and_unsafe_source_links(self):
        bad_urls = (
            "http://example.org",
            "javascript:void(0)",
            "//example.org",
            "https:/nowhere",
            "https://u:p@example.org",
            "https://example.org:8443/a",
            "https://example.org/a b",
            'https://example.org/"',
            "https://example.org\\@other.example",
            "https://example.org/\n",
        )
        invalid = [
            dict(id="bad id"),
            dict(id=" usgs-streamflow "),
            dict(id="UPPER"),
            dict(id="x" * 61),
            dict(field="other"),
            dict(tags=["same", "same"]),
            dict(tags=[]),
            dict(tags=[[]]),
            dict(tags=["a b"]),
            dict(title=[]),
            dict(topic=""),
            dict(title="a\u200db"),
            dict(title="\ud800"),
            dict(lesson="bad\x00data"),
            dict(injected=True),
        ]
        for fields in [*invalid, *(dict(url=u) for u in bad_urls)]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                academy.validate([dict(SOURCE, **fields)])

    def test_bounded_json_and_no_overwrite_or_symlink_reads(self):
        path = self.root / "data.json"
        for invalid in (
            '{"title":"a","title":"b"}',
            "[[NaN]]",
            "Infinity",
            '{"x":[}',
        ):
            with self.assertRaises(ValueError):
                academy.loads(invalid)
        with self.assertRaises(ValueError):
            academy.validate(academy.loads("[" * 1200 + "]" * 1200))
        with patch.object(academy, "MAX_BYTES", 10):
            path.write_bytes(b" " * 10 + b"0")
            with self.assertRaises(ValueError):
                academy.read(path)
            with self.assertRaises(ValueError):
                academy.save(self.root / "other.json", "가나다")
        self.assertFalse((self.root / "other.json").exists())
        with self.assertRaises(FileExistsError):
            academy.save(path, {})
        link = self.root / "link.json"
        link.symlink_to(path)
        with self.assertRaises(ValueError):
            academy.read(link)

    def test_import_preserves_only_metadata_and_deduplicates_bare_dois(self):
        file, out = self.root / "csl.json", self.root / "metadata.json"
        item = {
            "DOI": "10.1234/CASE?Q#A",
            "title": ["A result", "Other"],
            "abstract": "private",
            "url": "file:///x",
        }
        academy.save(
            file, [item, dict(item, DOI=item["DOI"].lower()), {"DOI": "10.7890/second", "title": "Two"}]
        )
        response = self.command("import", file, *IMPORT, "--out", out)
        self.assertEqual(response, {"records": 2, "status": "metadata_only"})
        first, second = academy.read(out)
        self.assertEqual(first["url"], "https://doi.org/10.1234/case%3Fq%23a")
        self.assertEqual(first["title"], "A result")
        self.assertFalse(first["lesson"] or first["question"])
        self.assertNotIn("private", out.read_text(encoding="utf-8"))
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(self.command("search", first["id"], "--library", out), [first])
        self.command("import", file, *IMPORT, "--out", out, reject=True)
        self.assertEqual(academy.read(out), [first, second])
        self.https.assert_not_called()

    def test_import_never_saves_a_partial_library(self):
        good = {"DOI": "10.1234/sample", "title": "Valid"}
        source, output = self.root / "items.json", self.root / "extra.json"
        for bad in (
            None,
            {"DOI": None},
            {"DOI": "https://doi.org/10.1234/other"},
            {"DOI": "10.12/bad"},
            {"DOI": "10.1234/x y"},
            {"DOI": "10.1234/../record"},
            {"DOI": "10.1234/part/./record"},
            {"title": None},
            {"title": []},
            {"title": [[]]},
            {"title": "\x00"},
        ):
            with self.subTest(changed=bad):
                candidate = dict(good, DOI="10.1234/other") | bad if bad is not None else None
                source.write_text(json.dumps([good, candidate]), encoding="utf-8")
                self.command("import", source, *IMPORT, "--out", output, reject=True)
                self.assertFalse(output.exists())
        self.https.assert_not_called()

    def test_atlas_embeds_metadata_as_inert_json_and_hashes_executable_content(self):
        text = "</script><p>metadata & data</p>\u2028\u2029"
        library, html = self.root / "extra.json", self.root / "atlas.html"
        academy.save(library, [dict(SOURCE, title=text)])
        result = self.command("atlas", "--library", library, "--out", html)
        self.assertEqual(result, {"fields": 6, "records": len(academy.catalog()) + 1})
        contents = html.read_text(encoding="utf-8")
        self.assertNotIn(text, contents)
        encoded = re.search(r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', contents, re.S)[1]
        self.assertNotRegex(encoded, r"[<>&\u2028\u2029]")
        self.assertEqual(json.loads(encoded)[-1]["title"], text)
        self.assertIn("default-src 'none'", contents)
        for tag in ("script", "style"):
            (body,) = re.findall(f"<{tag}>(.*?)</{tag}>", contents, re.S)
            expected = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{expected}'", contents)
        self.command("atlas", "--out", html, reject=True)
        self.assertEqual(html.read_text(encoding="utf-8"), contents)
        self.https.assert_not_called()

    def test_crossref_is_one_bounded_https_query_for_metadata_only(self):
        output = self.root / "metadata.json"
        item = {"DOI": "10.1234/abc", "title": ["공개 자료"], "abstract": "ignore this"}
        self.response.read.return_value = json.dumps({"message": {"items": [item]}}).encode()
        query = "물 & soil?rows=999"
        self.command("crossref", query, "--limit", "3", *IMPORT, "--out", output)
        self.https.assert_called_once_with("api.crossref.org", timeout=20)
        self.client.request.assert_called_once()
        method, path = self.client.request.call_args.args
        self.assertEqual((method, urlsplit(path).path), ("GET", "/works"))
        self.assertEqual(
            parse_qs(urlsplit(path).query),
            {"query.bibliographic": [query], "rows": ["3"], "select": ["DOI,title"]},
        )
        self.response.read.assert_called_once_with(academy.MAX_BYTES + 1)
        self.client.close.assert_called_once()
        self.assertEqual(academy.read(output)[0]["title"], "공개 자료")
        self.assertNotIn("ignore this", output.read_text(encoding="utf-8"))

    def test_crossref_rejects_redirects_oversized_and_invalid_data_without_a_file(self):
        out = self.root / "metadata.json"
        for query, limit in ((" ", 1), ("x" * 201, 1), ("water", 0), ("water", 51), ("water", True)):
            with self.assertRaises(ValueError):
                academy.crossref(query, limit)
        self.https.assert_not_called()
        for status, raw in (
            (302, b"private response"),
            (429, b"private response"),
            (500, b"private response"),
            (200, b"x" * (academy.MAX_BYTES + 1)),
            (200, b"\xff"),
            (200, b'{"message":[] }'),
            (200, b'{"message":{"items":{} }}'),
            (200, b'{"message":{"items":[{"DOI":"invalid"}]}}'),
            (200, b'{"message":{},"message":{"items":[]}}'),
        ):
            with self.subTest(status=status, size=len(raw)):
                self.https.reset_mock()
                self.response.status = status
                self.response.read.return_value = raw
                error = self.command("crossref", "water", *IMPORT, "--out", out, reject=True)
                self.https.assert_called_once()
                self.client.close.assert_called_once()
                if status != 200:
                    self.response.read.assert_not_called()
                self.assertNotIn("private response", error)
                self.assertFalse(out.exists())
        self.https.reset_mock()
        self.client.getresponse.side_effect = TimeoutError()
        self.command("crossref", "water", *IMPORT, "--out", out, reject=True)
        self.client.close.assert_called_once()
        self.assertFalse(out.exists())
