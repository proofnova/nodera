"""Reproduce a paired Gomoku reanalysis from its pinned external archive."""

import argparse
import csv
import hashlib
import io
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import advice
from nodera.academy import require

PROTOCOL = "228dd0960f031e7a3dc6fc760d05cdab7e96e0cc"
COLUMNS = (
    "Participant_ID",
    "Task_Order",
    "Time_Limit",
    "Trial",
    "User_Correct_Initial",
    "AI_Correct",
    "advice_congruence",
    "User_Correct_Final",
    "User_AI_Match_Final",
)


def _decode(archive):
    """The archive digest pins the workbook layout, including Data as the second sheet."""
    require(archive.is_file() and not archive.is_symlink(), "expected a regular archive")
    with archive.open("rb") as stream:
        raw = stream.read(1 << 20)
    require(hashlib.sha256(raw).hexdigest() == advice.SOURCE, "archive SHA-256 mismatch")
    with ZipFile(io.BytesIO(raw)) as source:
        book = source.read("AI_Assisted_Congruence_Dataset.xlsx")
    with ZipFile(io.BytesIO(book)) as workbook:
        strings = [
            "".join(node.itertext()) for node in ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))
        ]
        sheet = ElementTree.fromstring(workbook.read("xl/worksheets/sheet2.xml")).find("{*}sheetData")
    for i, row in enumerate(sheet, 1):
        values = []
        for letter, cell in zip("ABCDEFGHI", row[:9], strict=True):
            require(cell.get("r") == f"{letter}{i}")
            value = cell.findtext("{*}v")
            values.append(strings[int(value)] if cell.get("t") == "s" else value)
        if i == 1:
            require(tuple(values) == COLUMNS)
        else:
            yield values[0], *map(int, values[1:])


def validate(records):
    """Check all prescribed sessions and replace participant codes with temporary local integers."""
    ids = {}
    sessions = {}
    tasks = set()
    rows = []
    for code, order, timed, trial, first, tip, same, last, matched in records:
        require(code and order in range(1, 11) and trial in range(1, 13))
        require({timed, first, tip, same, last, matched} <= {0, 1})
        require((not same or first == tip) and (not matched or last == tip))
        person = ids.setdefault(code, len(ids))
        require(sessions.setdefault((person, order), timed) == timed, "inconsistent session timing")
        require((person, order, trial) not in tasks, "duplicate trial")
        tasks.add((person, order, trial))
        rows.append((person, timed, first, tip, same, last))
    require(len(ids) == 40 and len(rows) == 4800, "expected 40 complete records of 120 trials")
    for person in range(40):
        require(sum(sessions[person, i] for i in range(1, 11)) == 5, "unbalanced timing conditions")
    return rows


def aggregate(rows):
    cells = Counter()
    changes = [defaultdict(int), defaultdict(int)]
    for person, timed, initial, tip, same, final in rows:
        cells[timed, initial, tip, final, same] += 1
        changes[timed][person] += final - initial
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(advice.COLUMNS)
    histograms = {}
    for timed, name in enumerate(advice.CONDITIONS):
        histograms[name] = dict(Counter(str(d) for d in changes[timed].values()))
        for key in advice.COMBINATIONS:
            writer.writerow([name, *key, cells[(timed, *key, 1)], cells[(timed, *key, 0)]])
    text = out.getvalue()
    return text, advice.recount(text, histograms)


def sql_check(db, rows, text, result):
    """Recount the four binary dimensions and signs directly from temporary rows."""
    db.execute(
        "CREATE TEMP TABLE moves (person int, timed int, before_hit int, tip int, same int, after_hit int) ON COMMIT DROP"
    )
    with db.cursor() as cur, cur.copy("COPY pg_temp.moves FROM STDIN") as stream:
        for row in rows:
            stream.write_row(row)
    cells = db.execute("""
        SELECT timed, before_hit, tip, after_hit, sum(same), count(*) - sum(same)
        FROM pg_temp.moves GROUP BY 1,2,3,4
    """).fetchall()
    counts = {(advice.CONDITIONS[t], a, b, c): (same, other) for t, a, b, c, same, other in cells}
    for name, a, b, c, same, other in list(csv.reader(io.StringIO(text)))[1:]:
        require(counts.pop((name, int(a), int(b), int(c)), (0, 0)) == (int(same), int(other)))
    require(not counts)
    totals = db.execute("""
        WITH persons AS (
          SELECT timed, person, count(*) AS n, sum(before_hit) AS a, sum(tip) AS b, sum(after_hit) AS c,
                 count(*) FILTER (WHERE before_hit < after_hit) AS recovered,
                 count(*) FILTER (WHERE before_hit > after_hit) AS lost
          FROM pg_temp.moves GROUP BY timed, person
        )
        SELECT timed, count(*), min(n), max(n), sum(a), sum(b), sum(c), sum(recovered), sum(lost),
               count(*) FILTER (WHERE c > a), count(*) FILTER (WHERE c = a), count(*) FILTER (WHERE c < a)
        FROM persons GROUP BY timed ORDER BY timed
    """).fetchall()
    keys = ("initial", "advice", "final", "recoveries", "losses", "positive", "tied", "negative")
    for t, (name, row) in enumerate(zip(advice.CONDITIONS, totals, strict=True)):
        stats = result["conditions"][name]
        require(row == (t, 40, 60, 60, *(stats[k] for k in keys)), "PostgreSQL aggregate mismatch")


def generate(archive, *, postgres=False):
    rows = validate(_decode(archive))
    text, result = aggregate(rows)
    if postgres:
        url = os.environ.get("NODERA_TEST_DATABASE_URL", "").strip()
        require(url, "set NODERA_TEST_DATABASE_URL to a trusted test database")
        try:
            import psycopg
        except ImportError:
            raise ValueError("install the postgres extra to use --postgres") from None
        try:
            with psycopg.connect(url) as db:
                sql_check(db, rows, text, result)
                db.rollback()
        except psycopg.Error:
            raise ValueError("PostgreSQL verification failed") from None
    data = text.encode()
    result.update(
        protocol_commit=PROTOCOL,
        schema_version=1,
        source="https://doi.org/10.5281/zenodo.23526490",
        source_sha256=advice.SOURCE,
        credit="Kyung Min Kim, In-Seok Heo and Young Woo Kim (2026). Behavioral and Eye-Tracking Data on AI-Assisted Gomoku Decision-Making. CC BY 4.0. Reaggregated by NODERA.",
        license="https://creativecommons.org/licenses/by/4.0/",
        trials_sha256=hashlib.sha256(data).hexdigest(),
        scope="External retrospective analysis of predefined advice. No unaided review arm or NODERA participants. The same 40 people appear in both conditions.",
    )
    return {
        "trials.csv": data,
        "summary.json": (json.dumps(result, indent=2, sort_keys=True) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, help="directory with the two published files")
    mode.add_argument("--out", type=Path, help="new output directory")
    parser.add_argument("--postgres", action="store_true", help="also check with NODERA_TEST_DATABASE_URL")
    args = parser.parse_args(argv)
    try:
        files = generate(args.archive, postgres=args.postgres)
        if args.check:
            for name, data in files.items():
                with (args.check / name).open("rb") as stream:
                    require(stream.read(1 << 20).replace(b"\r\n", b"\n") == data, f"{name} changed")
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, data in files.items():
                with (args.out / name).open("xb") as stream:
                    stream.write(data)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                postgres=args.postgres,
                criterion_met=json.loads(files["summary.json"])["criterion_met"],
            )
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
