"""Reproduce the old scores and score the reviewed programs on their full assigned cases."""

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import reconsider, reconsider_a, reconsider_b, reconsider_c
from nodera.induction import _grid
from tools import reconsider_packets as src
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PROGRAMS = "FROZEN_COMMIT"
PINS = "FROZEN_FILES"
PACKETS = {
    "a": "b33ded1063279b9c6a8dafff8b9d2398a6c7f78f1b52147855d2fa40c4c396ad",
    "b": "e6df075fb73810c58ac0cb54c02d7822d42d244354c817066af23f5824d980bb",
    "c": "96d19c6c5e1b7ef8304d66d51d775ba71b14978270e64332ffc309b802e3e46a",
}
AUTHORS = dict(a=reconsider_a, b=reconsider_b, c=reconsider_c)


def _predict(request):
    old = src.first._predict(request)
    _, label, train, queries = request
    if label not in src.ASSIGN:
        return old, old
    rule = AUTHORS[src.ASSIGN[label]].RULES[label]
    for i, p in enumerate(train):
        status, grid = src.first._apply(rule, p["input"])
        if grid != _grid(p["output"]):
            return old, dict(gate="wrong" if grid is not None else status, failed=i, answers=[])
    return old, dict(gate="fit", failed=None, answers=[src.first._apply(rule, q) for q in queries])


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    for name, digest in (src.first.PINS | PINS).items():
        _require(_digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == digest, "source changed")
    packets = src.first.packets
    tasks = packets.src.cohort(training, evaluation, arc2)[2]["evaluation"]
    earlier = packets.src.table("remaining", src.PRIOR)
    original = packets.packets(tasks)
    _require({k: _digest(v) for k, v in original.items()} == src.first.PACKETS, "old packet changed")
    fresh = src.packets(original, earlier)
    _require({k: _digest(v) for k, v in fresh.items()} == PACKETS, "review packet changed")
    for author, raw in fresh.items():
        _require(json.loads(raw).keys() == AUTHORS[author].RULES.keys(), "incorrect assignment")
    requests = [
        (a, k, v["train"], v["queries"]) for a, raw in original.items() for k, v in json.loads(raw).items()
    ]
    requests.sort(key=lambda r: r[1])
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        predictions = list(pool.map(_predict, requests))
    rows = []
    for (author, label, _, _), (old, new), expected in zip(requests, predictions, earlier, strict=True):
        name = expected["task"]
        prior = src.first.blind._score(author, label, name, old, tasks[name])
        _require({k: str(v) for k, v in prior.items()} == expected, "prior result changed")
        rows.append(src.first.blind._score(author, label, name, new, tasks[name]))
    return src.first.blind.base.publish(
        rows,
        dict(
            protocol_commit=reconsider.PLAN,
            programs_commit=PROGRAMS,
            review_authors=src.ASSIGN,
            sources_sha256=PINS,
            packets_sha256=PACKETS,
            prior_trials_sha256=src.PRIOR,
            **reconsider.summarize(rows, earlier),
            scope="Second pass after per-input correctness feedback. Author column preserves original assignments. No human comparison.",
        ),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("training", "evaluation", "arc2"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(args.training, args.evaluation, args.arc2, args.jobs)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                _require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (args.out / name).open("xb") as fp:
                    fp.write(raw)
    except (OSError, ValueError, csv.Error) as e:
        parser.error(str(e))
    data = json.loads(files["summary.json"])
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                criterion_met=data["criterion_met"],
            )
        )
    )


if __name__ == "__main__":
    main()
