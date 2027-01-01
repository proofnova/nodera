"""Recheck five targeted repairs while guarding the 25 prior successes and counting transfer separately."""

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

from nodera import apprentice, revision
from tools import study_apprentice as first
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PLAN = "9c273b2e5f3dab328bcf8f542ddc68ffebaa5eb9"
PROGRAMS = "4976cfa61a412753bc1eef500b240219fb7cd631"
PINS = {
    "tools/study_apprentice.py": "48f8b602acd853ab848c36eabdb0ae429650b8b659d0eafffda5410fb03f9dcf",
    "nodera/revision.py": "a700b8e350381f870dd33abd995878eedea5f048590ebffd85be4862c32ab4d3",
    "nodera/revised_rules.py": "612110d0b32b54b3103985d2b44348dd934b45daaea7f2510dd27095cb70e22d",
}
PRIOR = "391c78ec2f6a37e5783ed2fbbdd80a8cf1628618e9ac09b3fe2f5b4609782f05"
PACKET = "026fdd73eb32772bf0eab488d24ea275a05d73427a51c189598096ea65b595f6"


def packet(groups, rows):
    texts = apprentice.lessons()
    cases = {}
    for row in sorted(rows, key=lambda r: r["lesson"]):
        if row["lesson"] and row["taught"] == "0":
            task = groups[row["split"]][row["task"]]
            key = row["lesson"]
            cases[key] = dict(
                **texts[key],
                failure=row["assigned_status"],
                train=task["train"],
                queries=[q["input"] for q in task["test"]],
            )
    _require(list(cases) == ["06", "07", "18", "21", "30"], "changed cohort")
    return (json.dumps(cases, separators=(",", ":")) + "\n").encode("ascii")


def _predict(request):
    return revision.predict(*request)


def _score(row, record, task):
    split, name = row["split"], row["task"]
    original = {k: v for k, v in record.items() if k in apprentice.RULES}
    targets = [tuple(map(tuple, p["output"])) for p in task["test"]]
    earlier = first._score(split, name, row["lesson"], original, targets)
    _require({k: str(v) for k, v in earlier.items()} == row, "earlier predictions changed")
    result = first._score(split, name, "", record, targets)
    cohort = "retained" if earlier["first"] else ("missed" if row["lesson"] else "other")
    return dict(
        split=split,
        task=name,
        lesson=row["lesson"],
        cohort=cohort,
        previous=earlier["first"],
        **{
            key: result[key]
            for key in (
                "inputs",
                "covered",
                "first",
                "three",
                "errors",
                "invalid",
                "abstentions",
                "first_rules",
                "ranks",
                "predictions_sha256",
            )
        },
    )


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    for name, sha in PINS.items():
        _require(
            _digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == sha, "revision source changed"
        )
    groups = first.src.sources(training, evaluation, arc2)
    first._verify(groups)
    raw = _read(ROOT / "reports/apprentice/trials.csv", 1 << 20).replace(b"\r\n", b"\n")
    _require(_digest(raw) == PRIOR, "teaching result changed")
    earlier = list(csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True))
    _require(_digest(packet(groups, earlier)) == PACKET, "revision packet changed")
    _require(sorted(revision.revised_rules.RULES) == ["06", "07", "18", "21", "30"], "revision set changed")
    tasks = [groups[r["split"]][r["task"]] for r in earlier]
    requests = [
        ([(p["input"], p["output"]) for p in t["train"]], [q["input"] for q in t["test"]]) for t in tasks
    ]
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        records = list(pool.map(_predict, requests, chunksize=3))
    rows = [_score(r, record, t) for r, record, t in zip(earlier, records, tasks, strict=True)]
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    table = buf.getvalue().encode("ascii")
    blocks = {k: first._block([r for r in rows if r["cohort"] == k]) for k in ("missed", "retained")}
    others = {
        s: first._block([r for r in rows if r["cohort"] == "other" and r["split"] == s]) for s in groups
    }
    _require([blocks[k]["tasks"] for k in ("missed", "retained")] == [5, 25], "unexpected prior results")
    summary = dict(
        protocol_commit=PLAN,
        programs_commit=PROGRAMS,
        prior_trials_sha256=PRIOR,
        packet_sha256=PACKET,
        sources_sha256=PINS,
        trials_sha256=_digest(table),
        criterion_met=blocks["missed"]["first"] >= 3 and blocks["retained"]["first"] == 25,
        transfer_met=all(v["first"] >= 1 for v in others.values()),
        **blocks,
        other=others,
        gained=[r["task"] for r in rows if r["first"] > r["previous"]],
        lost=[r["task"] for r in rows if r["first"] < r["previous"]],
        scope="A second pass exposed demonstrations, failure categories and test inputs for five misses, without their targets. The original registered first-pass score is unchanged.",
    )
    return {"summary.json": (json.dumps(summary, indent=2) + "\n").encode(), "trials.csv": table}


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
                transfer_met=data["transfer_met"],
            )
        )
    )


if __name__ == "__main__":
    main()
