"""Reproduce the registered repairs and full-task transfer counts without human response files."""

import argparse
import csv
import io
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import induction, pattern_rules, synthesis, tile_rules
from tools import study_induction as arc
from tools.study_induction import _digest, _grid, _read, _require
from tools.study_partnership import TRAIN_SHA, _training

ROOT = Path(__file__).resolve().parents[1]
PLAN = "26e352f729fde974e7c7ea9fd1a66bfd13f1d0b8"
PRIOR = "5cf8780563e552f6807ab0bf76ec6595ec2fbbc524ef1c066bdbace4d0de80eb"
HASHES = {
    induction: arc.SOLVER_SHA,
    tile_rules: "deba0530c794e9760df869c2e7ba61b18b2d56c578e66583abf422c7dbabf280",
    pattern_rules: "0e1a696b770081ed7028454ce5b6d62e2ac3fb7c48241245c4d3f08e20b559c8",
    synthesis: "ef668f99220dc88ab0e52b84f7188ed43ea39de34be52e1417f35a91a67b753c",
}
REPAIRS = ("310f3251.json", "79fb03f4.json", "8719f442.json", "a8610ef7.json")
TARGETED = ("tiled_shadow", "border_motifs", "detour_", "overlap_")


def _check_sources():
    for module, digest in HASHES.items():
        raw = Path(module.__file__).read_bytes().replace(b"\r\n", b"\n")
        _require(_digest(raw) == digest, f"frozen source changed: {module.__name__}")
    raw = _read(ROOT / "reports/induction/trials.csv", 1 << 20).replace(b"\r\n", b"\n")
    _require(_digest(raw) == PRIOR, "prior table changed")
    table = {r["task"]: r for r in csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True)}
    missed = tuple(k for k, v in table.items() if v["human_three"] == v["machine_three"] == "0")
    _require(missed == REPAIRS, "recovery set changed")
    return table


def _predict(args):
    base, extended = synthesis.compare(*args)
    _require(not base or base == extended, "original predictions displaced")
    grids = tuple(_grid(item["output"]) for item in extended)
    _require(len(set(grids)) == len(grids) <= 3, "invalid prediction list")
    return bool(base), grids, extended[0]["rule"] if extended else ""


def _hash_answers(answers):
    return _digest(json.dumps(answers, separators=(",", ":")).encode("ascii"))


def _score(split, name, predictions, targets, prior):
    base = [answers if old else () for old, answers, _ in predictions]
    extended = [answers for _, answers, _ in predictions]
    if split == "evaluation":
        _require(_hash_answers(base[0]) == prior[name]["predictions_sha256"], "original replay mismatch")
    row = dict(split=split, task=name, inputs=len(targets), rule=predictions[0][2])
    for key, guesses in (("base", base), ("extended", extended)):
        row[key + "_proposed"] = sum(bool(g) for g in guesses)
        row[key + "_coverage"] = int(all(guesses))
        for label, top in (("first", 1), ("three", 3)):
            hits = [target in g[:top] for g, target in zip(guesses, targets, strict=True)]
            row[f"{key}_{label}"] = int(all(hits))
            row[f"{key}_{label}_input0"] = int(hits[0])
    row["predictions_sha256"] = _hash_answers(extended)
    return row


def _block(rows):
    stats = dict(tasks=len(rows))
    for key in rows[0]:
        if type(rows[0][key]) is int:
            stats[key] = sum(r[key] for r in rows)
    gains = Counter(r["rule"] for r in rows if r["extended_first"] and not r["base_first"])
    stats["added_by_rule"] = dict(sorted(gains.items()))
    stats["added_targeted"] = sum(n for rule, n in gains.items() if rule.startswith(TARGETED))
    stats["losses"] = sum(r["base_first"] and not r["extended_first"] for r in rows)
    return stats


def _report(training, evaluation, prior):
    first, second = _block(training[:200]), _block(training[200:])
    recovery = [
        dict(
            task=r["task"],
            participants=int(prior[r["task"]]["participants"]),
            first=r["extended_first_input0"],
            three=r["extended_three_input0"],
            rule=r["rule"],
        )
        for r in evaluation
        if r["task"] in REPAIRS
    ]
    _require(tuple(r["task"] for r in recovery) == REPAIRS, "missing repair")
    oracle = sum(bool(r["extended_three_input0"] or int(prior[r["task"]]["human_three"])) for r in evaluation)
    return dict(
        protocol_commit=PLAN,
        criterion_met=all(r["first"] for r in recovery),
        transfer_met=all(b["extended_first"] > b["base_first"] and not b["losses"] for b in (first, second)),
        recovery=recovery,
        training=dict(first_half=first, second_half=second, overall=_block(training)),
        evaluation=dict(
            overall=_block(evaluation),
            other=_block([r for r in evaluation if r["task"] not in REPAIRS]),
            oracle_three_input0=oracle,
        ),
        arc_commit=arc.ARC_COMMIT,
        training_manifest_sha256=TRAIN_SHA,
        evaluation_manifest_sha256=arc.ARC_MANIFEST_SHA,
        prior_trials_sha256=PRIOR,
        sources_sha256={mod.__name__: sha for mod, sha in HASHES.items()},
        scope="First and three require exact matches on all inputs, except fields ending in input0 and recovery. Coverage counts tasks with every input answered. Proposed counts answered inputs. Oracle selects with the key after grading. Four repairs were informed by known failures.",
    )


def generate(training, evaluation, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    prior = _check_sources()
    tasks = dict(training=_training(training), evaluation=arc._tasks(evaluation))
    _require(
        tasks["evaluation"].keys() == prior.keys() and prior.keys().isdisjoint(tasks["training"]),
        "unexpected split membership",
    )
    requests = [
        ([(p["input"], p["output"]) for p in task["train"]], test["input"])
        for group in tasks.values()
        for task in group.values()
        for test in task["test"]
    ]
    # No identifiers, other queries or target labels in requests. Finish the entire batch before grading.
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        predictions = list(pool.map(_predict, requests, chunksize=4))
    cursor = 0
    rows = {"training": [], "evaluation": []}
    for split, group in tasks.items():
        for name, task in group.items():
            targets = [_grid(t["output"]) for t in task["test"]]
            end = cursor + len(targets)
            rows[split].append(_score(split, name, predictions[cursor:end], targets, prior))
            cursor = end
    _require(cursor == len(predictions) == 835, "unexpected input count")
    result = _report(rows["training"], rows["evaluation"], prior)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows["training"][0]), lineterminator="\n")
    writer.writeheader()
    for group in rows.values():
        writer.writerows(group)
    trials = stream.getvalue().encode("ascii")
    result["trials_sha256"] = _digest(trials)
    return {
        "trials.csv": trials,
        "summary.json": (json.dumps(result, indent=2, allow_nan=False) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("training", "evaluation"):
        parser.add_argument("--" + flag, required=True, type=Path)
    parser.add_argument("--jobs", default=4, type=int)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path)
    mode.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(args.training, args.evaluation, args.jobs)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, data in files.items():
            if args.check:
                _require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == data, f"{name} changed")
            else:
                with (args.out / name).open("xb") as fp:
                    fp.write(data)
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
    result = json.loads(files["summary.json"])
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                criterion_met=result["criterion_met"],
                transfer_met=result["transfer_met"],
            )
        )
    )


if __name__ == "__main__":
    main()
