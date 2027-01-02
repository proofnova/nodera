"""Check the archived score column and give every unexplained zero full credit as a stress test."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import reasoning
from nodera.academy import require
from nodera.comparison import _published


def sensitivity(rows, baseline):
    """All scores are recomputed from Q1–Q25 without using demographic fields."""
    require(len(rows) == 400 and all(len(row) == 25 for row in rows))
    require(all(x in {"0", "1", "2", "3", "4", "5", "6", "7", "10"} for row in rows for x in row))
    result = {}
    for block, (a, b) in reasoning.BLOCKS.items():
        rendered = [row[a:b] for row in rows]
        raw = sorted(row.count("10") for row in rendered)
        require([raw.count(k) for k in range(b - a + 1)] == baseline["histograms"][block])
        optimistic = sorted(row.count("10") + row.count("0") for row in rendered)
        record = dict(
            zeros=sum(optimistic) - sum(raw),
            human_mean=sum(optimistic) / 400,
            p95=optimistic[379],
            maximum=optimistic[-1],
        )
        for method in reasoning.METHODS:
            threshold = baseline["groups"][block][method]["correct"]
            record[method] = dict(
                rows_below=sum(v < threshold for v in optimistic),
                rows_tied=optimistic.count(threshold),
                rows_above=sum(v > threshold for v in optimistic),
            )
        result[block] = record
    return dict(post_hoc=True, all_zero_codes_given_credit=result)


def check(archive, root):
    raw = archive.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == reasoning.SOURCE, "wrong IQ1 version")
    with ZipFile(io.BytesIO(raw)) as z:
        records = list(csv.DictReader(io.StringIO(z.read("IQ1/data.csv").decode("utf-8-sig")), strict=True))
    rows = [[row[f"Q{i}"] for i in range(1, 26)] for row in records]
    require(all(r.count("10") == int(source["score"]) for r, source in zip(rows, records, strict=True)))
    reasoning.verify(root)
    baseline = _published(root, "reasoning")
    for i, item in enumerate(baseline["items"]):
        answers = [r[i] for r in rows]
        require(answers.count("10") == item["human_correct"] and answers.count("0") == item["missing"])
    return sensitivity(rows, baseline)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    args = parser.parse_args()
    print(json.dumps(check(args.archive, args.reports), indent=2))
