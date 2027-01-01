"""Independently check teaming point estimates in a temporary PostgreSQL table."""

import argparse
import csv
import hashlib
import io
import json
import os
from fractions import Fraction
from pathlib import Path

HASHES = {
    "filter": "0cc48875d451e095db8307e7b2cf616d5ad2277e200c8d2579e07db174c1f9f0",
    "prefilter": "1074a05e0a4f113a1f8b8bfe8a887f455ad57dec5a4838fbe5357c85e3e84af6",
}

# Each assignment answers every item once or twice. Sum exact half-points
# before dividing, so repeating decimals never enter the comparison.
TOTALS = """
    WITH scores AS (
        SELECT task, arm, seq, item, avg(hit) AS h, avg(model) AS m, count(*) AS n
        FROM pg_temp.decisions GROUP BY task, arm, seq, item
    )
    SELECT task, arm, count(DISTINCT seq), count(DISTINCT item), sum(n),
           count(DISTINCT seq) FILTER (WHERE n = 2), count(*),
           sum(h), sum(m), sum(h * (1 - m)), sum((1 - h) * m)
    FROM scores WHERE n <= %s GROUP BY task, arm
"""


def _load(db, raw):
    db.execute("TRUNCATE pg_temp.decisions")
    ids = {}
    with db.cursor() as cur, cur.copy("COPY pg_temp.decisions FROM STDIN") as pipe:
        for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True):
            seq = ids.setdefault(r["assignmentId"], len(ids))
            pipe.write_row(
                (
                    r["task"],
                    r["condition"],
                    seq,
                    r["questionId"],
                    int(r["choice"] == r["y"]),
                    int(r["pred"] == r["y"]),
                )
            )


def _match(record, **expected):
    if any(record[key] != value for key, value in expected.items()):
        raise ValueError("aggregate mismatch")


def _verify(db, sample, block):
    families = block["families"]
    groups = {(task, arm) for task, f in families.items() for arm in f["conditions"]}
    totals = db.execute(TOTALS, (1 if sample == "without_repeats" else 2,)).fetchall()
    if {(row[0], row[1]) for row in totals} != groups:
        raise ValueError("group mismatch")
    rates = {}
    for task, arm, ids, items, rows, repeats, n, hits, predictions, won, lost in totals:
        mean, model = Fraction(hits) / n, Fraction(predictions) / n
        rates[task, arm] = mean
        _match(families[task], items=items, model=float(model), model_exact=str(model))
        _match(
            families[task]["conditions"][arm],
            assignments=ids,
            items=items,
            rows=rows,
            repeated_ids=repeats,
            correct=str(Fraction(hits)),
            rate=float(mean),
            rate_exact=str(mean),
            on_model_errors=str(Fraction(won) / n),
            missed_model_hits=str(Fraction(lost) / n),
        )
    for task, family in families.items():
        human, team = rates[task, "Human"], rates[task, "Conf."]
        model = Fraction(family["model_exact"])
        _match(
            family,
            human=float(human),
            team=float(team),
            over_human=float(team - human),
            over_model=float(team - model),
            beats_human=team > human,
            beats_both=team > max(human, model),
        )
    _match(
        block,
        assignments=sum(row[2] for row in totals),
        rows=sum(row[4] for row in totals),
        repeated_ids=sum(row[5] for row in totals),
        human_met=all(f["beats_human"] for f in families.values()),
        criterion_met=all(f["beats_both"] for f in families.values()),
    )
    return len(totals)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--check", type=Path, required=True)
    args = p.parse_args(argv)
    url = os.environ.get("NODERA_TEST_DATABASE_URL", "").strip()
    if not url:
        p.error("set NODERA_TEST_DATABASE_URL to a test database")
    try:
        import psycopg
    except ImportError:
        p.error("install the postgres extra to run this check")
    try:
        report = json.loads((args.check / "summary.json").read_bytes())
        trials = (args.check / "trials.csv").read_bytes().replace(b"\r\n", b"\n")
        _match(report, source_sha256=HASHES, trials_sha256=hashlib.sha256(trials).hexdigest())
        _match(report, **{key: report["filter"][key] for key in ("criterion_met", "human_met")})
        inputs = {}
        for label, digest in HASHES.items():
            with (args.data / f"decision-result-{label}.csv").open("rb") as fp:
                raw = fp.read((16 << 20) + 1)
            if hashlib.sha256(raw).hexdigest() != digest:
                p.error(f"{label} input SHA-256 mismatch")
            inputs[label] = raw
        verified = {}
        with psycopg.connect(url) as db:
            db.execute(
                "CREATE TEMP TABLE decisions (task text, arm text, seq integer, item text, "
                "hit integer, model integer) ON COMMIT DROP"
            )
            for label, raw in inputs.items():
                _load(db, raw)
                for sample in (label, "without_repeats") if label == "filter" else (label,):
                    verified[sample] = _verify(db, sample, report[sample])
            db.rollback()
    except psycopg.Error:
        p.error("PostgreSQL connection or query failed")
    except (OSError, ValueError, TypeError, KeyError, csv.Error):
        p.error("invalid input or teaming report mismatch")
    print(json.dumps({"verified_groups": verified}))


if __name__ == "__main__":
    main()
