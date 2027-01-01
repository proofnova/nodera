"""Check a development repair separately from performance on the remaining public tasks."""

import argparse
import csv
import io
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import expansion_rules, reduction_rules, repertoire, scene_rules
from tools import study_unseen as external
from tools.study_induction import _digest, _grid, _read, _require
from tools.study_synthesis import ROOT, _check_sources, _hash_answers

PLAN = "fcb3cc31c59f06b1def660f4fe9b0f83ef65a153"
PRIOR = "5db1464654e2bf75f6d2fc307ecf346f8c649c9a4156acb9bd4a71b9f5965e42"
SOURCES = {
    scene_rules: "aa43747c12f00d70ba41e7dd896f5212ef5480456dbead9195f722d56c9b23f0",
    reduction_rules: "9065f88d8ae8a50da022b13a049fd0d3e84de18bbe933fa0371f70dd3db2f718",
    expansion_rules: "e25ecc46dbef158ff08a5330916e9e34cf844080c0b3466030cc53d56f6967bb",
    repertoire: "5ed6927ba3d9c131a90acc5c1a476f4a8d25b11eed5495d2af27691c82599a72",
}
DEVELOPMENT = set(
    """833966f4 87ab05b8 b5bb5719 5ad8a7c0 b7256dcd e3fe1151 9968a131
28a6681f d35bdbdc dbff022c dd6b8c4b a6953f00 8abad3cf 6d1d5c90 79cce52d 25c199f5 337b420f 5ecac7f7
20270e3b b0039139 291dc1e1 e8686506 8618d23e cf5fd0ad 973e499e 8fff9e47 3cd86f4f e3f79277 33067df9
eee78d87 78332cb0 f931b4a8 269e22fb""".split()
)


def _prior():
    _check_sources()
    for mod, digest in SOURCES.items():
        raw = Path(mod.__file__).read_bytes().replace(b"\r\n", b"\n")
        _require(_digest(raw) == digest, "changed follow-up source")
    raw = _read(ROOT / "reports/unseen/trials.csv", 1 << 20).replace(b"\r\n", b"\n")
    _require(_digest(raw) == PRIOR, "changed external comparison")
    return {r["task"]: r for r in csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True)}


def _pick(group, count):
    def shape(grid):
        return len(grid), len(grid[0])

    def area(grid):
        return len(grid) * len(grid[0])

    classes = [[], [], []]
    for name, t in group.items():
        pairs = t["train"]
        same = all(shape(p["input"]) == shape(p["output"]) for p in pairs)
        smaller = all(area(p["input"]) > area(p["output"]) for p in pairs)
        index = 0 if same else 1 if smaller else 2
        classes[index].append((sum(area(p["input"]) for p in pairs) // len(pairs), name))
    return {name[:-5] for g in classes for _, name in sorted(g)[:count]}


def _predict(request):
    previous, items = repertoire.compare(*request)
    _require(not previous or previous == items, "original proposal displaced")
    grids = tuple(_grid(p["output"]) for p in items)
    _require(len(set(grids)) == len(grids) <= 3, "invalid candidate list")
    return bool(previous), grids, items[0]["rule"] if items else ""


def _score(previous, predictions, targets):
    split, name = previous["split"], previous["task"]
    old = [grids if before else () for before, grids, _ in predictions]
    _require(_hash_answers(old) == previous["predictions_sha256"], "prior transcript changed")
    row = external._row(split, name, predictions, targets)
    for k in ("coverage", "first", "three"):
        _require(row["base_" + k] == int(previous["extended_" + k]), "prior score mismatch")
    row.pop("targeted_gain")
    row.pop("other_gain")
    row["cohort"] = "inspected" if name[:-5] in DEVELOPMENT else "remaining"
    return row


def _block(rows):
    stats = {k: sum(r[k] for r in rows) for k, v in rows[0].items() if type(v) is int}
    losses = sum(r["base_first"] > r["extended_first"] for r in rows)
    return dict(
        tasks=len(rows),
        **stats,
        losses=losses,
        improved=stats["extended_first"] > stats["base_first"] and losses == 0,
    )


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    prior = _prior()
    old = external._training(training) | external.arc._tasks(evaluation)
    groups, _ = external._eligible(old, {s: external._load(arc2 / s, s) for s in external.EXPECTED})
    selected = _pick(groups["training"], 7) | _pick(groups["evaluation"], 4)
    _require(selected == DEVELOPMENT, "inspected sample changed")
    tasks = {n: t for group in groups.values() for n, t in group.items()}
    _require(list(tasks) == list(prior), "eligible tasks changed")
    batch = [
        ([(p["input"], p["output"]) for p in t["train"]], q["input"])
        for t in tasks.values()
        for q in t["test"]
    ]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        predictions = list(pool.map(_predict, batch, chunksize=3))
    rows = []
    offset = 0
    for name, task in tasks.items():
        targets = [_grid(q["output"]) for q in task["test"]]
        end = offset + len(targets)
        rows.append(_score(prior[name], predictions[offset:end], targets))
        offset = end
    _require(offset == len(predictions) == 435, "missing query")
    blocks = {}
    for split in groups:
        group = [r for r in rows if r["split"] == split]
        blocks[split] = dict(
            overall=_block(group),
            **{c: _block([r for r in group if r["cohort"] == c]) for c in ("inspected", "remaining")},
        )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    trials = stream.getvalue().encode("ascii")
    summary = dict(
        protocol_commit=PLAN,
        prior_trials_sha256=PRIOR,
        arc2_commit=external.SOURCE,
        sources_sha256={m.__name__: s for m, s in SOURCES.items()},
        trials_sha256=_digest(trials),
        criterion_met=all(b["inspected"]["improved"] for b in blocks.values()),
        transfer_met=all(b["remaining"]["improved"] for b in blocks.values()),
        **blocks,
        scope="Inspected tasks informed new rules. The remaining tasks also had known prior outcomes. Separate all-input comparisons on public data.",
    )
    return {"summary.json": (json.dumps(summary, indent=2) + "\n").encode(), "trials.csv": trials}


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
