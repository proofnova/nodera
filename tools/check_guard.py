"""Replay the failed low-data test with sequential feedback and verify every prefix.

This is a retrospective engineering check. All 100 runs use the same data
and predictions as the adaptation study, quantized to eight decimal places.
"""

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import adaptation, adaptive, laws, safeguard
from nodera.academy import require
from tools import study_adaptation as study
from tools import study_measurements as prior


def recheck(raw):
    def source(name):
        return prior._source(raw / name, adaptation.SOURCES[name])

    donor = laws.best(list(prior.observations("trees", source("trees.csv"))))[0]
    groups = study.grouped(source("abalone.data"))
    counts = dict(better=0, tied=0, worse=0)
    prefixes = 0
    max_extra = Fraction()
    for _, _, train, test in study.splits(groups):
        choice = adaptive.choose(train, donor)
        local, scale = choice["local"], choice["local_scale"]
        rows = []
        for x, y in test:
            own = laws.predict(local, scale, x)
            other = laws.predict(donor, choice["peer_scale"], x) if choice["accepted"] else own
            rows.append([f"{v:.8f}" for v in (own, other, y)])
        # guard checks the cumulative bound after EACH row before releasing the next prediction.
        result = safeguard.guard(dict(history=rows, next=["0", "0"], budget="0.05"))
        prefixes += result["steps"]
        baseline = sum(abs(Fraction(a) - Fraction(y)) for a, _, y in rows)
        require(baseline == Fraction(result["local_error"]))
        extra = Fraction(result["guarded_error"]) - baseline
        require(extra <= Fraction(1, 20))
        max_extra = max(max_extra, extra)
        counts["better" if extra < 0 else "worse" if extra > 0 else "tied"] += 1
    require(prefixes == 83500 and sum(counts.values()) == 100)
    return dict(
        check="retrospective",
        per_run_budget="0.05",
        prefixes=prefixes,
        compared_with_local=counts,
        max_positive_excess_at_end=str(max_extra),
        all_prefixes_within_limit=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path, help="directory with abalone.data and trees.csv")
    print(json.dumps(recheck(parser.parse_args().raw), indent=2))
