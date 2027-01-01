"""Reproduce the preregistered aggregate reanalysis of the Pardos and Bhandari study."""

import argparse
import csv
import hashlib
import io
import json
import os
import sys
from collections import Counter
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import tutoring
from nodera.academy import require

PROTOCOL = "17de897e954f59bc26a3311a17425a4fbb059dd8"
HEADER = (
    "anonUserID",
    "lesson",
    "condition",
    "preTest",
    "postTest",
    "sessionTime",
    "totalUniqueSteps",
    "learningGain",
)
LESSONS = {
    "Solve Equations Using the Subtraction and Addition Properties of Equality": "addition",
    "Solve linear equations using a general strategy": "equations",
    "Find a linear equation": "linear",
    "Independent and mutually exclusive events": "probability",
}
# The source truncates both 1/3 and 2/3 after three decimal places.
CORRECT = {"0": 0, "0.333": 1, "0.666": 2, "1": 3}


def _decode(archive):
    require(archive.is_file() and not archive.is_symlink(), "expected a regular CSV file")
    with archive.open("rb") as stream:
        raw = stream.read(1 << 20)
    require(hashlib.sha256(raw).hexdigest() == tutoring.SOURCE, "archive SHA-256 mismatch")
    yield from csv.reader(io.StringIO(raw.decode("utf-8")), strict=True)


def validate(records):
    """Validate the private file and immediately discard IDs, timing and supplied gains."""
    reader = iter(records)
    require(tuple(next(reader, ())) == HEADER, "unexpected columns")
    ids = set()
    rows = []
    for row in reader:
        require(len(row) == len(HEADER))
        person, lesson, arm, pre, post, _, steps, _ = row
        require(person.strip() and person not in ids, "missing or duplicate participant")
        ids.add(person)
        require(lesson in LESSONS and arm in tutoring.ARMS)
        require(steps == "11" and pre in CORRECT and post in CORRECT, "incomplete or invalid scores")
        rows.append((LESSONS[lesson], arm, CORRECT[pre], CORRECT[post]))
    require(len(rows) == 274, "expected 274 completers")
    return rows


def aggregate(rows):
    counts = Counter(rows)
    require(counts.keys() <= set(tutoring.CELLS), "unknown category")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(tutoring.COLUMNS)
    for cell in tutoring.CELLS:
        writer.writerow([*cell, counts[cell]])
    text = out.getvalue()
    return text, tutoring.recount(text)


def sql_check(db, rows, text, result):
    """Cross-check score tables and both weighted differences from ephemeral, ID-free data."""
    db.execute("""
        CREATE TEMP TABLE tutoring_scores (
            lesson text, arm text, before_score int, after_score int
        ) ON COMMIT DROP
    """)
    with db.cursor() as cur, cur.copy("COPY pg_temp.tutoring_scores FROM STDIN") as stream:
        for row in rows:
            stream.write_row(row)
    observed = db.execute("""
        SELECT lesson, arm, before_score, after_score, count(*)
        FROM pg_temp.tutoring_scores GROUP BY 1,2,3,4
    """).fetchall()
    counts = {tuple(row[:4]): row[4] for row in observed}
    for lesson, arm, pre, post, n in list(csv.reader(io.StringIO(text)))[1:]:
        require(counts.pop((lesson, arm, int(pre), int(post)), 0) == int(n), "score counts disagree")
    require(not counts)
    for key, comparator in zip(("primary", "secondary"), tutoring.ARMS[1:], strict=True):
        difference, positive = db.execute(
            """
            WITH totals AS (
                SELECT lesson, arm, count(*)::numeric AS n, avg(after_score - before_score) / 3 AS gain
                FROM pg_temp.tutoring_scores GROUP BY 1,2
            ), contrasts AS (
                SELECT a.n * b.n / (a.n + b.n) AS weight, a.gain - b.gain AS delta
                FROM totals a JOIN totals b USING (lesson) WHERE a.arm = %s AND b.arm = %s
            )
            SELECT sum(weight * delta) / sum(weight), count(*) FILTER (WHERE delta > 0)
            FROM contrasts
        """,
            (tutoring.ARMS[0], comparator),
        ).fetchone()
        require(abs(float(difference) - result[key]["gain_difference"]) < 1e-12, "weighted gains disagree")
        require(positive == result[key]["positive_lessons"], "lesson signs disagree")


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
        source="https://doi.org/10.6084/m9.figshare.23935269.v1",
        source_sha256=tutoring.SOURCE,
        paper="https://doi.org/10.1371/journal.pone.0304013",
        credit="Zachary Pardos and Shreya Bhandari (2023). Figshare 23935269 v1. Aggregated and reanalysed by NODERA. CC BY 4.0 per the paper's data availability statement.",
        license="https://creativecommons.org/licenses/by/4.0/",
        trials_sha256=hashlib.sha256(data).hexdigest(),
        scope="External randomized practice study. Same three questions before and after practice. Completers only. No item-level revisions or NODERA participants.",
    )
    return {
        "trials.csv": data,
        "summary.json": (json.dumps(result, indent=2, sort_keys=True) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="unmodified Figshare Participants.csv")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, help="directory with the published files")
    mode.add_argument("--out", type=Path, help="new output directory")
    parser.add_argument("--postgres", action="store_true", help="also check with NODERA_TEST_DATABASE_URL")
    args = parser.parse_args(argv)
    try:
        files = generate(args.archive, postgres=args.postgres)
        if args.check:
            for name, data in files.items():
                path = args.check / name
                require(path.is_file() and not path.is_symlink(), "expected a published file")
                with path.open("rb") as stream:
                    require(stream.read(1 << 20).replace(b"\r\n", b"\n") == data, f"{name} changed")
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, data in files.items():
                with (args.out / name).open("xb") as stream:
                    stream.write(data)
    except (ValueError, OSError, csv.Error) as exc:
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
