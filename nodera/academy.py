"""Read-only research catalogues. Source metadata, interpretation and proposals have separate fields."""

import hashlib
import http.client
import json
import re
import unicodedata
from importlib.resources import files
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from . import observatory
from .batch import _unique

FIELDS = ("natural", "engineering", "health", "agriculture", "social", "humanities")
KEYS = {"id", "field", "topic", "title", "url", "lesson", "question", "tags"}
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
MAX_BYTES = 4 << 20


def require(condition, message="invalid research record"):
    if not condition:
        raise ValueError(message)


def clean(value, limit, *, empty=False, multiline=False):
    require(type(value) is str and len(value) <= limit and (empty or value.strip()))
    require(
        all((ch == "\n" and multiline) or unicodedata.category(ch) not in {"Cc", "Cs", "Cf"} for ch in value)
    )
    return value.strip()


def loads(raw):
    def reject(_):
        raise ValueError("invalid nonfinite number")

    try:
        return json.loads(raw, object_pairs_hook=_unique, parse_constant=reject)
    except (RecursionError, UnicodeError, ValueError):
        raise ValueError("invalid JSON document") from None


def read(path):
    path = Path(path)
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_BYTES,
        "expected a regular file of at most 4 MiB",
    )
    return loads(path.read_text(encoding="utf-8"))


def save(path, data):
    path = Path(path)
    payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    require(len(payload.encode()) <= MAX_BYTES, "research document exceeds 4 MiB")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(payload)


def validate(records):
    require(type(records) is list and 1 <= len(records) <= 500, "a library needs 1..500 records")
    ids, urls = set(), set()
    for entry in records:
        require(type(entry) is dict and entry.keys() == KEYS)
        key, url, tags = entry["id"], entry["url"], entry["tags"]
        require(clean(key, 60) == key and NAME.fullmatch(key) and key not in ids and entry["field"] in FIELDS)
        require(clean(url, 1000) == url and not any(c.isspace() or c in '\\<>"' for c in url))
        link = urlsplit(url)
        require(
            link.scheme == "https"
            and link.hostname
            and link.username is None
            and link.password is None
            and link.port in (None, 443)
            and url.casefold() not in urls,
            "expected a unique public HTTPS reference",
        )
        for k in ("topic", "title", "lesson", "question"):
            clean(entry[k], 100 if k == "topic" else 1200, empty=k in ("lesson", "question"))
        require(
            type(tags) is list
            and 1 <= len(tags) <= 12
            and all(type(t) is str and NAME.fullmatch(t) for t in tags)
        )
        require(len(set(tags)) == len(tags))
        ids.add(key)
        urls.add(url.casefold())
    return records


def findings():
    """Curated outcomes for the four published protocols. Never scan a local workspace."""
    return loads(files("nodera").joinpath("findings.json").read_text(encoding="utf-8"))


def catalog(library=None):
    bundled = loads(files("nodera").joinpath("research_seeds.json").read_text(encoding="utf-8"))
    return validate(bundled + validate(read(library)) if library else bundled)


def search(records, query="", field=None):
    words = clean(query, 300, empty=True).casefold().split()

    def matches(r):
        text = " ".join(
            [r["id"], r["field"], r["topic"], r["title"], r["lesson"], r["question"], *r["tags"]]
        ).casefold()
        return (not field or r["field"] == field) and all(w in text for w in words)

    return [r for r in records if matches(r)]


def connect(records, source):
    item = next((r for r in records if r["id"] == source), None)
    require(item, "unknown source ID")
    output = []
    for r in records:
        common = sorted(set(r["tags"]) & set(item["tags"]))
        if common and r["field"] != item["field"]:
            output.append(dict(source=r, shared_tags=common))
    return sorted(output, key=lambda x: (-len(x["shared_tags"]), x["source"]["id"]))


def review(notebook, records):
    require(
        type(notebook) is dict
        and notebook.keys() == {"schema_version", "sources", "question", "method", "falsifier"}
    )
    require(type(notebook["schema_version"]) is int and notebook["schema_version"] == 1)
    ids = notebook["sources"]
    require(type(ids) is list and len(ids) == 2 and all(type(k) is str for k in ids))
    index = {r["id"]: r for r in records}
    require(all(k in index for k in ids), "the two references must be in the library")
    a, b = map(index.get, ids)
    require(a["field"] != b["field"], "choose sources from two different fields")
    proposal = dict(notebook)
    for k in ("question", "method", "falsifier"):
        proposal[k] = clean(notebook[k], 500 if k == "question" else 1000, multiline=True)
    return dict(
        status="proposal",
        notebook=proposal,
        sources=[a, b],
        shared_tags=sorted(set(a["tags"]) & set(b["tags"])),
    )


def render(records):
    template = files("nodera").joinpath("atlas.html").read_text(encoding="utf-8")
    for tag in ("style", "script"):
        template = template.replace(f"__{tag.upper()}_HASH__", observatory._digest(template, tag))
    escapes = {ord(c): f"\\u{ord(c):04x}" for c in "<>&\u2028\u2029"}
    data = json.dumps(validate(records), ensure_ascii=False, separators=(",", ":")).translate(escapes)
    return template.replace("__RECORDS__", data)


def import_doi(items, field, topic, tags):
    """Keep bibliographic data only. Never infer a finding from a title."""
    require(type(items) is list and 1 <= len(items) <= 500, "expected 1..500 DOI records")
    entries = []
    seen = set()
    for item in items:
        require(type(item) is dict, "expected a DOI record")
        doi = clean(item.get("DOI"), 240).lower()
        require(re.fullmatch(r"10\.[0-9]{4,9}/[!-~]+", doi), "expected a bare DOI")
        require(not any(seg in (".", "..") for seg in doi.split("/")), "invalid DOI path")
        if doi in seen:
            continue
        seen.add(doi)
        title = item.get("title")
        if type(title) is list and title:
            title = title[0]
        key = "doi-" + hashlib.sha256(doi.encode()).hexdigest()[:24]
        entries.append(
            dict(
                id=key,
                field=field,
                topic=topic,
                title=clean(title, 1200),
                url="https://doi.org/" + quote(doi, safe="/"),
                lesson="",
                question="",
                tags=tags,
            )
        )
    return validate(entries)


def crossref(query, limit):
    """Only this explicit command contacts the fixed metadata provider. No redirects or article downloads."""
    query = clean(query, 200)
    require(type(limit) is int and 1 <= limit <= 50, "expected 1..50 works")
    args = urlencode({"query.bibliographic": query, "rows": limit, "select": "DOI,title"})
    client = http.client.HTTPSConnection("api.crossref.org", timeout=20)
    try:
        client.request(
            "GET",
            "/works?" + args,
            headers={
                "User-Agent": "NODERA/0.9 (https://github.com/proofnova/nodera)",
                "Accept": "application/json",
            },
        )
        response = client.getresponse()
        require(response.status == 200, f"Crossref returned HTTP {response.status}")
        raw = response.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES, "metadata response too large")
        result = loads(raw)
        require(
            type(result) is dict
            and type(result.get("message")) is dict
            and type(result["message"].get("items")) is list
        )
        return result["message"]["items"]
    finally:
        client.close()
