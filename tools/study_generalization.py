"""Replay the fixed learners across 314 tasks. Grade only after all predictions are materialized."""

import argparse
import csv
import io
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import generalization as solver
from tools import workshop_packets as src
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PROGRAMS = "3dc35887de51579ad5369fc10be0d8d5aea92dfc"
PINS = {
    "nodera/cell_learner.py": "d12a664331b0e7a59deaf5e83d9e98f05a6ac828fb70a7bae6800e910d403366",
    "nodera/object_learner.py": "0d77488a438b0e24b2dcdd0c3e4350f2b97bf63b7afc36478b133d3c2e130a94",
    "nodera/motif_learner.py": "c6171b9561a3dae2cca40c947f91ae62c28bf1b584ce3d401ce3c765eb748749",
    "nodera/panel_learner.py": "c83b21f114e7ba2f73d82c0712d18b58e454b404eff85e4dbdac4087da3ed7b9",
    "nodera/generalization.py": "01c0778166a11af69669fa31e8a06be4d89b71370845629a838e06e032cbcb2d",
    "tools/workshop_packets.py": "63650849eeffb563dd034023ae023c98b0ab6388067bc34bf3259a492bb15af5",
    "tools/study_revision.py": "be604f83b380adf20724df08a0e7530774dca62a1418921f9348c9abca62b5c5",
}


def verify_sources():
    for path, sha in PINS.items():
        _require(_digest(_read(ROOT / path, 1 << 20).replace(b"\r\n", b"\n")) == sha, "fixed learner changed")


def _predict(request):
    return solver.predict(*request)


def digest(result):
    return _digest(json.dumps(result, sort_keys=True, separators=(",", ":")).encode("ascii"))


def rank(items, target):
    return next((i for i, entry in enumerate(items, 1) if entry["output"] == target), 0)


def _score(row, earlier, task, prediction):
    record, results = prediction
    replay = src.prior._score(earlier, record, task)
    _require({k: str(v) for k, v in replay.items()} == row, "prior predictions changed")
    queries = task["test"]
    targets = [q["output"] for q in queries]
    choices = [r["proposals"] for r in results]
    ranks = [rank(options, t) for options, t in zip(choices, targets, strict=True)]
    valid = [int(bool(options)) for options in choices]
    old = row["cohort"] != "other"
    _require(int(row["first"]) == int(old), "unexpected previous result")
    first_rules = "|".join(opts[0]["rule"] if opts else "-" for opts in choices)
    details = {}
    for name in solver.LEARNERS:
        groups = [r["experts"].get(name, []) for r in results]
        hits = [rank(options, t) for options, t in zip(groups, targets, strict=True)]
        details.update(
            {
                name + "_covered": int(all(groups)),
                name + "_first": int(all(v == 1 for v in hits)),
                name + "_three": int(all(hits)),
                name + "_errors": sum(name in r["errors"] for r in results),
            }
        )
    return dict(
        split=row["split"],
        task=row["task"],
        cohort="classroom" if old else "other",
        inputs=len(queries),
        previous_first=int(row["first"]),
        previous_three=int(row["three"]),
        answered=sum(valid),
        covered=int(all(valid)),
        first=int(all(v == 1 for v in ranks)),
        three=int(all(ranks)),
        errors=sum(len(r["errors"]) for r in results),
        consensus=sum(bool(options) and len(options[0]["voters"]) > 1 for options in choices),
        **details,
        first_rules=first_rules,
        ranks="|".join(map(str, ranks)),
        predictions_sha256=digest(results),
    )


def publish(rows, meta):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = stream.getvalue().encode("ascii")
    return {
        "summary.json": (json.dumps(dict(**meta, trials_sha256=_digest(raw)), indent=2) + "\n").encode(),
        "trials.csv": raw,
    }


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    verify_sources()
    previous, earlier, groups = src.cohort(training, evaluation, arc2)
    tasks = [groups[r["split"]][r["task"]] for r in previous]
    requests = [
        ([(p["input"], p["output"]) for p in t["train"]], [q["input"] for q in t["test"]]) for t in tasks
    ]
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        predictions = list(pool.map(_predict, requests, chunksize=1))
    rows = [_score(*entry) for entry in zip(previous, earlier, tasks, predictions, strict=True)]
    _require(len(rows) == 314 and sum(r["inputs"] for r in rows) == 387, "missing task or query")
    classroom = src.prior.first._block([r for r in rows if r["cohort"] == "classroom"])
    other = {
        s: src.prior.first._block([r for r in rows if r["split"] == s and r["cohort"] == "other"])
        for s in groups
    }
    _require([other[s]["tasks"] for s in ("training", "evaluation")] == [197, 87], "unexpected split sizes")
    meta = dict(
        protocol_commit=src.PLAN,
        programs_commit=PROGRAMS,
        sources_sha256=PINS,
        prior_trials_sha256=src.TRIALS,
        arc2_commit=src.prior.first.src.earlier.external.SOURCE,
        criterion_met=classroom["first"] == 30 and all(v["first"] >= 1 for v in other.values()),
        classroom=classroom,
        other=other,
        gained=[r["task"] for r in rows if r["first"] > r["previous_first"]],
        lost=[r["task"] for r in rows if r["first"] < r["previous_first"]],
        scope="Frozen code trained only on the examples of each task at inference. Public tasks, known prior failures. Every query is required. No comparison with humans.",
    )
    return publish(rows, meta)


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
