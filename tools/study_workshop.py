"""Evaluate the randomly assigned programs, keeping task-specific work separate from fixed inference."""

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import apprentice, workshop_a, workshop_b, workshop_c
from nodera.induction import _grid
from tools import study_generalization as fixed
from tools import workshop_packets as src
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PROGRAMS = "40e4e0798a647bd0e479590b6462c4ebe7744124"
PINS = {
    "tools/study_generalization.py": "1798073bce4c8d86cc5dc5766288b37058b3e7407c98bdd828ea6cd7c1a5020c",
    "nodera/workshop_a.py": "a4b84e4d3548ad4934c8bf55108b964ec74e3f9f558b6a427a22691a8fa47ccd",
    "nodera/workshop_b.py": "215fc3894fc746be1d158886d7893316066d608c3277bc77e120ea0a2e0252ea",
    "nodera/workshop_c.py": "b89dd4b8456f76fe13617a6f0e73a6dfdc711e77399798d7b2382c8700b51a8e",
}
FIXED = "e53e9424ab4de2570db4d76e883936c462399c76a1fc32adb09acce822907480"
PACKETS = {
    "a": "9a9ec4ca34233ca0156296dd9bd9b20ac6b397fd0138f37b4f0ea7f638c52e48",
    "b": "7a2c970dbbd0abfe61070212ff2f610a7899e18078ccff3e5eb3a9f18800ced5",
    "c": "b4d21eb6f8d3a7cb4b821ca6bd962d246c4a4516b1dcec28707a15bfff1d41b3",
}
AUTHORS = dict(a=workshop_a, b=workshop_b, c=workshop_c)


def _predict(request):
    author, label, puzzle = request
    rule = AUTHORS[author].RULES[label]
    for i, example in enumerate(puzzle["train"]):
        status, grid = apprentice._apply(rule, _grid(example["input"]))
        if grid != _grid(example["output"]):
            return dict(gate="wrong" if grid is not None else status, failed=i, answers=[])
    return dict(
        gate="fit", failed=None, answers=[apprentice._apply(rule, _grid(g)) for g in puzzle["queries"]]
    )


def _score(label, k, row, prediction, task):
    targets = [_grid(q["output"]) for q in task["test"]]
    hits = [int(result == target) for (_, result), target in zip(prediction["answers"], targets)]
    fit = prediction["gate"] == "fit"
    if not fit:
        hits = [0] * len(targets)
    _require(len(hits) == len(targets) == int(row["inputs"]), "wrong query count")
    solved = int(all(hits))
    status = src.prior.first._result(prediction, targets)
    baseline = int(row["first"])
    return dict(
        split=row["split"],
        task=row["task"],
        label=label,
        author=k,
        inputs=len(targets),
        fit=int(fit),
        covered=int(fit and all(g is not None for _, g in prediction["answers"])),
        status=status,
        first=solved,
        fixed=baseline,
        won=int(solved > baseline),
        lost=int(solved < baseline),
        tied=int(solved == baseline),
        hits="|".join(map(str, hits)),
        responses="|".join(v for v, _ in prediction["answers"]) if fit else "-",
        predictions_sha256=fixed.digest(prediction),
    )


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    fixed.verify_sources()
    for name, sha in PINS.items():
        _require(
            _digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == sha, "workshop source changed"
        )
    previous, _, groups = src.cohort(training, evaluation, arc2)
    baseline = {r["task"]: r for r in src.table("generalization", FIXED)}
    packets = src.packets(previous, groups)
    _require({k: _digest(raw) for k, raw in packets.items()} == PACKETS, "packet changed")
    requests = []
    for k, raw in packets.items():
        data = json.loads(raw)
        _require(data.keys() == AUTHORS[k].RULES.keys(), "missing program")
        requests.extend((k, label, puzzle) for label, puzzle in data.items())
    requests.sort(key=lambda item: item[1])
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        predictions = list(pool.map(_predict, requests))
    names = src.assignment(previous)
    rows = []
    for (k, label, _), prediction in zip(requests, predictions, strict=True):
        name = names[label]
        row = baseline[name]
        rows.append(_score(label, k, row, prediction, groups[row["split"]][name]))
    blocks = {s: src.prior.first._block([r for r in rows if r["split"] == s]) for s in groups}
    _require(len(rows) == 18 and all(b["tasks"] == 9 for b in blocks.values()), "broken draw")
    meta = dict(
        protocol_commit=src.PLAN,
        programs_commit=PROGRAMS,
        sources_sha256=PINS,
        packets_sha256=PACKETS,
        prior_trials_sha256=FIXED,
        criterion_met=all(b["first"] >= 3 for b in blocks.values()),
        **blocks,
        authors={k: src.prior.first._block([r for r in rows if r["author"] == k]) for k in AUTHORS},
        scope="18 preselected public tasks with demonstrations and unlabeled test inputs exposed to AI authors. New code per task. No inference about unsampled tasks or human superiority.",
    )
    return fixed.publish(rows, meta)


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
