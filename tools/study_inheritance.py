"""Replay transferable programs on the public cohort or independent synthetic examples."""

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import apprentice, inheritance, paired_b
from nodera import inheritance_audit as audit
from tools import study_generalization as base
from tools import study_paired, study_workshop
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PLAN = "7d0cdea845e0fdcfc478b440f417c124fe08f57f"
PROGRAMS = "3bd732b1784202e4367ce37a0f1b7a97c961c7ee"
PINS = {
    "nodera/inheritance.py": "1643a18d34eb8a3adb0f9646080a234169676cdc65c199f9d54ccf7f8c32c805",
    "nodera/inheritance_audit.py": "2a9dd5791975fd78597846f14b9473b5ff197df3479e882a1910e26d53e14fdc",
    "nodera/apprentice.py": "b060ae2d31b3d7a9d6935a2a8c665b62d41ca8a75f6cd258e75d942a68e65eea",
    "nodera/revision.py": "a700b8e350381f870dd33abd995878eedea5f048590ebffd85be4862c32ab4d3",
    "nodera/induction.py": "dce418726f01ecde88b663c97240bbf3c10cad013d1b1df1c00feefa507e06a6",
    "tools/study_workshop.py": "df33162655bc5edd90f20c59bc592a6b53e3e94e944266a7e5e4741a17b71af9",
    "tools/study_paired.py": "71e427ddca9d20498a160848e7f4e56e1643e793e9115b066b4e6dc50da053c7",
}
SKILLS_PLAN = "ec5d8bc848e92ba2e75a63405c36ce49f7ab6877"
GENERATOR = "c1fbdc30acf4c4c0d29699efba1c9713af6c4fe2"
GENERATOR_SHA = "3fe0074ead3d03a93b62985c2a64aca9e6135e1efa21f0e569ad1caf7ee942ed"


def _predict(request):
    return inheritance.predict(*request)


def _results(requests, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        return list(pool.map(_predict, requests))


def _scores(task, result):
    (_, base_predictions), record = result

    def ranks(groups):
        return "|".join(str(base.rank(g, t)) for g, t in zip(groups, task, strict=True))

    groups = record["proposals"]
    status = record["attempts"]
    return dict(
        inputs=len(task),
        prior_ranks=ranks([v["proposals"] for v in base_predictions]),
        ranks=ranks(groups),
        first_rules="|".join(g[0]["rule"] if g else "-" for g in groups),
        errors=status.get("error", 0) + status.get("query_error", 0),
        invalid=status.get("invalid", 0) + status.get("query_invalid", 0),
        predictions_sha256=base.digest(record),
    )


def _sources():
    base.verify_sources()
    for name, sha in (PINS | study_workshop.PINS | study_paired.PINS | base.src.prior.PINS).items():
        _require(
            _digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == sha, "inherited source changed"
        )


def generate(training, evaluation, arc2, jobs):
    _sources()
    prior = audit.populations(ROOT / "reports")
    revision, earlier, groups = base.src.cohort(training, evaluation, arc2)
    tasks = [groups[r["split"]][r["task"]] for r in prior]
    requests = [
        ([(p["input"], p["output"]) for p in t["train"]], [q["input"] for q in t["test"]]) for t in tasks
    ]
    predictions = _results(requests, jobs)
    rows = []
    for item, rev, first, task, result in zip(prior, revision, earlier, tasks, predictions, strict=True):
        baseline = base._score(rev, first, task, result[0])
        _require(
            {k: str(v) for k, v in baseline.items()} == {k: v for k, v in item.items() if k != "group"},
            "baseline changed",
        )
        rows.append(
            dict(
                split=item["split"],
                task=item["task"],
                group=item["group"],
                **_scores([q["output"] for q in task["test"]], result),
            )
        )
    return base.publish(
        rows,
        dict(
            protocol_commit=PLAN,
            programs_commit=PROGRAMS,
            sources_sha256=PINS,
            previous=audit.PRIOR,
            **audit.inherited(rows, prior),
            scope="Known authoring tasks and disclosed repair. Separate held-apart transfer on public tasks. No human comparison.",
        ),
    )


def synthetic(jobs):
    from tools.skill_cases import cases

    _sources()
    _require(
        _digest(_read(ROOT / "tools/skill_cases.py", 1 << 20).replace(b"\r\n", b"\n")) == GENERATOR_SHA,
        "generator changed",
    )
    tasks = list(cases(GENERATOR))
    requests = [(train, [q for q, _ in test]) for _, _, train, test in tasks]
    predictions = _results(requests, jobs)
    original = [
        [apprentice._apply(paired_b.RULES["05"], q)[1] for q in queries] for _, queries in requests[:32]
    ]
    rows = []
    for i, ((name, index, train, test), result) in enumerate(zip(tasks, predictions, strict=True)):
        _require(len(train) == 3 and len(test) == 2, "wrong task shape")
        targets = [a for _, a in test]
        hits = (
            "-"
            if name != "hinges"
            else "|".join(
                str(int(g == tuple(map(tuple, t)))) for g, t in zip(original[i], targets, strict=True)
            )
        )
        rows.append(
            dict(
                family=name,
                index=index,
                inputs_sha256="|".join(base.digest(q) for q, _ in [*train, *test]),
                original_hits=hits,
                **_scores(targets, result),
            )
        )
    return base.publish(
        rows,
        dict(
            protocol_commit=SKILLS_PLAN,
            programs_commit=PROGRAMS,
            generator_commit=GENERATOR,
            generator_sha256=GENERATOR_SHA,
            **audit.fresh(rows),
            scope="Previously specified geometric families with independent generation. No people or new task families.",
        ),
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--synthetic", action="store_true")
    for name in ("training", "evaluation", "arc2"):
        p.add_argument("--" + name, type=Path)
    p.add_argument("--jobs", type=int, default=4)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = p.parse_args(argv)
    paths = (args.training, args.evaluation, args.arc2)
    if (args.synthetic and any(paths)) or (not args.synthetic and not all(paths)):
        p.error("supply three public input paths or select --synthetic")
    try:
        files = synthetic(args.jobs) if args.synthetic else generate(*paths, args.jobs)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                _require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (args.out / name).open("xb") as f:
                    f.write(raw)
    except (OSError, ValueError, csv.Error) as e:
        p.error(str(e))
    data = json.loads(files["summary.json"])
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                criterion_met=data["criterion_met"],
                total=data["total"],
            )
        )
    )


if __name__ == "__main__":
    main()
