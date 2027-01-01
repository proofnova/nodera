"""Reproduce the same 24 cases with the test inputs now visible to new authors."""

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import apprentice, paired, paired_a, paired_b, paired_c
from nodera.induction import _grid
from tools import study_blindfold as blind
from tools import workshop_packets as src
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PLAN = "51cd2e85d24506cb3ab6c61ec0902e77ce3e0efe"
PROGRAMS = "8b774f9c493ab4de9d841b90478bba9f5fa32c66"
PINS = {
    "nodera/paired.py": "646c48f5924ec1ab2ee51101c3dd663c13eed36186754fc1a49b193f33f9493f",
    "nodera/paired_a.py": "7c22d56d82347dec567671d9ca41bdbe4964673692192e7f6732dfbef22c3036",
    "nodera/paired_b.py": "b1cc615ad8dc62a25b7149349829512ac6ef8ce15a490bd07145d6496f516231",
    "nodera/paired_c.py": "13910dcc8ceaadb2615d7eb1613b733959e468c4807430c1df61b9b373fd841d",
    "tools/study_blindfold.py": "739ebce460a49579648911c31ad839499578571983ea62f93183817021fadd1f",
}
PRIOR = "538222fade0519ae7215f59d2d738df673af93e7c59fbfea28ed6b6bdf9eff0d"
PACKETS = {
    "a": "e6b791df97b71aa4a6c1c1b41a819bc177ce51b7d3544729aa82ab3ce17a6fa4",
    "b": "51f4f481c8001eb98b6c2b04ec497e5e89ab3ad54f1ea9d05e5e2f60381509d4",
    "c": "c3958cd5cbfc3dc5c08c1f1052c7e2a258776c090281234664bdb1012e02ccc2",
}
AUTHORS = dict(a=paired_a, b=paired_b, c=paired_c)


def packets(names, tasks):
    demos = blind.src.packets(names, tasks)
    _require({k: _digest(raw) for k, raw in demos.items()} == blind.PACKETS, "demo packet mismatch")
    data = {}
    for k, raw in demos.items():
        group = {
            label: dict(train=pairs, queries=[p["input"] for p in tasks[names[label]]["test"]])
            for label, pairs in json.loads(raw).items()
        }
        data[k] = (json.dumps(group, separators=(",", ":")) + "\n").encode("ascii")
    return data


def _predict(request):
    k, label, demos, queries = request
    rule = AUTHORS[k].RULES[label]
    for i, pair in enumerate(demos):
        status, prediction = apprentice._apply(rule, _grid(pair["input"]))
        if prediction != _grid(pair["output"]):
            return dict(gate="wrong" if prediction is not None else status, failed=i, answers=[])
    return dict(gate="fit", failed=None, answers=[apprentice._apply(rule, _grid(q)) for q in queries])


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    for name, sha in (PINS | blind.PINS).items():
        _require(_digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == sha, "paired source changed")
    _, _, groups = src.cohort(training, evaluation, arc2)
    tasks = groups["evaluation"]
    bounds = src.table("bounds", blind.src.BOUNDS)
    earlier = src.table("blindfold", PRIOR)
    names = blind.src.draw(bounds)
    prepared = packets(names, tasks)
    _require({k: _digest(raw) for k, raw in prepared.items()} == PACKETS, "changed packet")
    requests = []
    for k, raw in prepared.items():
        cases = json.loads(raw)
        _require(cases.keys() == AUTHORS[k].RULES.keys(), "missing rule")
        requests.extend((k, label, t["train"], t["queries"]) for label, t in cases.items())
    requests.sort(key=lambda item: item[1])
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        predictions = list(pool.map(_predict, requests))
        previous = list(pool.map(blind._predict, requests))
    rows = []
    for (k, label, _, _), p, old, before in zip(requests, predictions, previous, earlier, strict=True):
        n = names[label]
        prior = blind._score(k, label, n, old, tasks[n])
        _require({key: str(v) for key, v in prior.items()} == before, "earlier answers changed")
        rows.append(blind._score(k, label, n, p, tasks[n]))
    summary = paired.summarize(rows, earlier, bounds)
    return blind.base.publish(
        rows,
        dict(
            protocol_commit=PLAN,
            programs_commit=PROGRAMS,
            sources_sha256=PINS,
            packets_sha256=PACKETS,
            prior_trials_sha256=PRIOR,
            bounds_sha256=blind.src.BOUNDS,
            **summary,
            scope="Same 24 public tasks assigned to new authors who saw queries without answers. Different resources. Descriptive paired comparison, no causal claim.",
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
