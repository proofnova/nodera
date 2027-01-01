"""Cross-check the fixed, workshop and paired comparisons directly in a temporary PostgreSQL session."""

import argparse
import csv
import hashlib
import io
import json
import os
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera.comparison import _published
from tools import study_bounds as study
from tools.study_induction import _read, _require

# Group first by input. Drop an entire task if any of its input groups is missing.
SQL = """
WITH by_input AS (
    SELECT p.name,p.idx,p.split,p.hit,
           count(a.n) AS visits,
           avg((a.c>0 AND a.c=a.n)::int) AS lo,
           avg((a.c>0)::int) AS hi
      FROM pg_temp.predictions p
      LEFT JOIN pg_temp.attempts a ON (p.split,p.name,p.idx)=(a.split,a.name,a.idx)
                                  AND (a.n>0 OR %s)
     WHERE p.method=%s
     GROUP BY 1,2,3,4
), by_task AS (
    SELECT split,name,count(*) AS queries,sum(visits) AS attempts,
           avg(lo) AS lo,avg(hi) AS hi,avg(hit) AS first,
           min(visits)>0 AS matched, max(visits)=0 AS missing
      FROM by_input GROUP BY split,name
)
SELECT split,count(*),count(*) FILTER(WHERE matched),count(*) FILTER(WHERE missing),
       coalesce(sum(queries) FILTER(WHERE matched),0),coalesce(sum(attempts) FILTER(WHERE matched),0),
       avg(lo) FILTER(WHERE matched),avg(hi) FILTER(WHERE matched),avg(first) FILTER(WHERE matched)
FROM by_task GROUP BY split
"""


def _matches(value, ref):
    if value is None or ref is None:
        return ref is None and value is None
    f = Fraction(ref)
    return abs(value - Decimal(f.numerator) / f.denominator) < Decimal("1e-14")


def verify(db, path, root, matched=False, remaining=False):
    raw = _read(path, 1 << 20)
    _require(hashlib.sha256(raw).hexdigest() == study.SHA, "invalid archive")
    summary = _published(root, "bounds")
    extra = {name: _published(root, name) for name in ("blindfold", "paired")} if matched else {}
    if remaining:
        extra["remaining"] = _published(root, "remaining")
    methods = {"fixed": ("generalization", "ranks"), "adaptive": ("workshop", "hits")}
    methods.update({name: (name, "hits") for name in extra})
    db.execute("CREATE TEMP TABLE attempts(split text,name text,idx int,n int,c int) ON COMMIT DROP")
    db.execute(
        "CREATE TEMP TABLE predictions(split text,name text,idx int,method text,hit int) ON COMMIT DROP"
    )
    with db.cursor().copy("COPY pg_temp.attempts FROM STDIN") as pipe:
        for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True):
            s = {"Public Eval": "evaluation", "Public Train": "training"}[r["task_set"]]
            pipe.write_row((s, r["task_ID"], r["test_index"], r["submissions"], r["correct_submissions"]))
    with db.cursor().copy("COPY pg_temp.predictions FROM STDIN") as pipe:
        for method, (name, col) in methods.items():
            expected = extra[method]["trials_sha256"] if method in extra else summary[name + "_sha256"]
            data = _read(root / name / "trials.csv", 1 << 20).replace(b"\r\n", b"\n")
            _require(hashlib.sha256(data).hexdigest() == expected, "prediction table changed")
            for row in csv.DictReader(io.StringIO(data.decode("ascii")), strict=True):
                if row.get("cohort", "other") == "other":
                    for i, k in enumerate(row[col].split("|")):
                        pipe.write_row(
                            (
                                row.get("split", "evaluation"),
                                row["task"].removesuffix(".json"),
                                i,
                                method,
                                int(k == "1"),
                            )
                        )
    count = 0
    for sample in ("all_visits", "submitted"):
        for method in methods:
            rows = db.execute(SQL, (sample == "all_visits", method)).fetchall()
            splits = {"evaluation"} if method in extra else {"training", "evaluation"}
            _require({r[0] for r in rows} == splits, "missing split")
            for s, total, n, missing, inputs, attempts, lower, upper, first in rows:
                ref = extra[method][sample] if method in extra else summary[sample][method][s]
                _require(
                    (total, n, missing, total - n - missing, inputs, attempts)
                    == tuple(
                        ref[k] for k in ("eligible", "matched", "missing", "partial", "queries", "attempts")
                    ),
                    "count mismatch",
                )
                _require(
                    all(
                        _matches(value, ref[k])
                        for value, k in zip((lower, upper, first), ("lower", "upper", "first"), strict=True)
                    ),
                    "mean mismatch",
                )
                count += 1
    return count


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempts", type=Path, required=True)
    p.add_argument("--check", type=Path, required=True, help="root of reports")
    p.add_argument("--matched", action="store_true", help="also check both 24-task conditions")
    p.add_argument("--remaining", action="store_true", help="also check the complete 54-task remainder")
    args = p.parse_args()
    dsn = os.environ.get("NODERA_TEST_DATABASE_URL", "")
    if not dsn.strip():
        p.error("set NODERA_TEST_DATABASE_URL to a trusted test database")
    try:
        import psycopg
    except ImportError:
        p.error("psycopg is required")
    try:
        with psycopg.connect(dsn, connect_timeout=5) as db:
            n = verify(db, args.attempts, args.check, args.matched, args.remaining)
            db.rollback()
    except (OSError, ValueError, TypeError, KeyError, csv.Error, psycopg.Error):
        p.error("could not confirm PostgreSQL comparison")
    print(json.dumps(dict(verified_comparisons=n)))


if __name__ == "__main__":
    main()
