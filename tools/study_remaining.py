"""Generate predictions for the entire remainder before opening its answer key for grading."""

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import apprentice, remaining, remaining_a, remaining_b, remaining_c
from nodera.induction import _grid
from tools import remaining_packets as packets
from tools import study_blindfold as blind
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PROGRAMS = "FROZEN_COMMIT"
PINS = "FROZEN_FILES"
PACKETS = {
    "a": "a64126718d39c014669f420f5fa41223effafa49f9c98f5d8631d8b96c7413f1",
    "b": "a9b6976e1ee19322adee0156f63bd978418c3b0a16b93e935a0be21f73c6820b",
    "c": "6d44382950130d366374116c490981d121348f5db4412e0e0949e47a3e463d38",
}
AUTHORS = dict(a=remaining_a, b=remaining_b, c=remaining_c)


def _apply(rule, grid):
    try:
        return apprentice._apply(rule, _grid(grid))
    except Exception:
        # An unexpected rule failure must not remove its question from the denominator.
        return "error", None


def _predict(request):
    author, label, demos, queries = request
    fn = AUTHORS[author].RULES[label]
    for i, pair in enumerate(demos):
        status, out = _apply(fn, pair["input"])
        if out != _grid(pair["output"]):
            return dict(gate="wrong" if out is not None else status, failed=i, answers=[])
    return dict(gate="fit", failed=None, answers=[_apply(fn, q) for q in queries])


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    for name, digest in PINS.items():
        _require(_digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == digest, "source changed")
    tasks = packets.src.cohort(training, evaluation, arc2)[2]["evaluation"]
    prior = packets.src.table("inheritance", remaining.PRIOR)
    archive = packets.src.table("bounds", remaining.ARCHIVE)
    mapping = packets.names()
    data = packets.packets(tasks)
    _require({k: _digest(v) for k, v in data.items()} == PACKETS, "packet changed")
    requests = []
    for author, raw in data.items():
        part = json.loads(raw)
        _require(part.keys() == AUTHORS[author].RULES.keys(), "wrong assignment")
        requests.extend((author, k, v["train"], v["queries"]) for k, v in part.items())
    requests.sort(key=lambda row: row[1])
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        predictions = list(pool.map(_predict, requests))
    rows = [
        blind._score(author, k, mapping[k], prediction, tasks[mapping[k]])
        for (author, k, _, _), prediction in zip(requests, predictions, strict=True)
    ]
    return blind.base.publish(
        rows,
        dict(
            protocol_commit=remaining.PLAN,
            programs_commit=PROGRAMS,
            sources_sha256=PINS,
            packets_sha256=PACKETS,
            prior_trials_sha256=remaining.PRIOR,
            bounds_sha256=remaining.ARCHIVE,
            **remaining.summarize(rows, prior, archive),
            scope="Per-task AI programs on the 54 remaining public tasks. Different resources and unknown prior exposure. No general intelligence claim.",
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
