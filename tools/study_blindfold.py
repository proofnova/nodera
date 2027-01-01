"""Score programs written from demonstrations alone on a disjoint matched sample."""

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import apprentice, blindfold, blindfold_a, blindfold_b, blindfold_c
from nodera.induction import _grid
from tools import blindfold_packets as src
from tools import study_generalization as base
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PROGRAMS = "01b7795f047a8d092a9ab0cd027dbf5f6e63d1c1"
PINS = {
    "nodera/blindfold.py": "14bdf68cb94f6576161a8865bec1d60ded9dfb3f510e5cf99675e813c989090d",
    "nodera/blindfold_a.py": "c6ce0856f5594839980e4651f74bb9218eedbafb59f85f920f34d6db93dfca35",
    "nodera/blindfold_b.py": "7fc299294ddf6b18449db158a33af8a60c2dbfbe70f0fc05af4f14ba7a28daa3",
    "nodera/blindfold_c.py": "23a7a49f2d407992cd41ee03263baa673336ca65b9f2caa73f8c6283ab89b6cb",
    "nodera/attempt_bounds.py": "13fd80450e64feb45b5edd23b95ee642dad3e742fe2bb1bda179a6fb117a2673",
    "tools/blindfold_packets.py": "62352711b32215ef200bded4fce26c233c9146568a5b18a5987d807e3f2767b5",
    "tools/study_generalization.py": "1798073bce4c8d86cc5dc5766288b37058b3e7407c98bdd828ea6cd7c1a5020c",
}
PACKETS = {
    "a": "34ee581ef701dfa25e80acfbcff6b69694efc1ed0212d75764bbdb26bcff1bd7",
    "b": "ab3eeb00892088814331aa23dc54704abab5b6f040e17662ebe43607933f97b2",
    "c": "18742727bfb972c70e399762691fa4e89edaeb3e33ed12fa1e231889b16523cf",
}
AUTHORS = dict(a=blindfold_a, b=blindfold_b, c=blindfold_c)


def _predict(request):
    author, label, demos, queries = request
    rule = AUTHORS[author].RULES[label]
    for i, pair in enumerate(demos):
        status, prediction = apprentice._apply(rule, _grid(pair["input"]))
        if prediction != _grid(pair["output"]):
            return dict(gate="wrong" if prediction is not None else status, failed=i, answers=[])
    return dict(gate="fit", failed=None, answers=[apprentice._apply(rule, _grid(q)) for q in queries])


def _score(k, label, name, record, task):
    targets = [_grid(p["output"]) for p in task["test"]]
    fit = record["gate"] == "fit"
    answers = record["answers"]
    hits = (
        [int(g == target) for (_, g), target in zip(answers, targets, strict=True)]
        if fit
        else [0] * len(targets)
    )
    status = src.src.prior.first._result(record, targets)
    return dict(
        task=name,
        label=label,
        author=k,
        inputs=len(targets),
        fit=int(fit),
        covered=int(fit and all(g is not None for _, g in answers)),
        status=status,
        first=int(all(hits)),
        hits="|".join(map(str, hits)),
        responses="|".join(v for v, _ in answers) if fit else "-",
        predictions_sha256=base.digest(record),
    )


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    for name, sha in PINS.items():
        _require(
            _digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == sha, "blindfold source changed"
        )
    _, _, groups = src.src.cohort(training, evaluation, arc2)
    tasks = groups["evaluation"]
    bounds = src.src.table("bounds", src.BOUNDS)
    names = src.draw(bounds)
    packets = src.packets(names, tasks)
    _require({k: _digest(raw) for k, raw in packets.items()} == PACKETS, "packet changed")
    requests = []
    for k, raw in packets.items():
        examples = json.loads(raw)
        _require(examples.keys() == AUTHORS[k].RULES.keys(), "missing program")
        requests.extend(
            (k, label, demos, [q["input"] for q in tasks[names[label]]["test"]])
            for label, demos in examples.items()
        )
    requests.sort(key=lambda item: item[1])
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        predictions = list(pool.map(_predict, requests))
    rows = [
        _score(k, label, names[label], prediction, tasks[names[label]])
        for (k, label, _, _), prediction in zip(requests, predictions, strict=True)
    ]
    summary = blindfold.summarize(rows, bounds)
    meta = dict(
        protocol_commit=src.PLAN,
        programs_commit=PROGRAMS,
        sources_sha256=PINS,
        packets_sha256=PACKETS,
        bounds_sha256=src.BOUNDS,
        **summary,
        scope="Disjoint public evaluation subset with complete human attempt coverage. Authors received demonstrations only. Per-task programs, not a fixed solver. Counts reflect other people's archival attempts.",
    )
    return base.publish(rows, meta)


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
