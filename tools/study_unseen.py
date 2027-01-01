"""Check precommitted grid rules on both ARC-AGI-2 splits, excluding earlier prompts and names."""

import argparse
import csv
import io
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import study_induction as arc
from tools import study_synthesis as solver
from tools.study_induction import _digest, _grid, _read, _require
from tools.study_partnership import _training

PLAN = "f9a10c018f39e4ca9e991860a9c75e5bf76cb798"
SOURCE = "f3283f727488ad98fe575ea6a5ac981e4a188e49"
MANIFESTS = {
    "training": "6dad1b32f6789d13ee8c8dc48feb1cb72fb8f4309ccb522ac33d071b58eb37b3",
    "evaluation": "2bc87fb06f02d8524bf8fec43ba1b419895b01820fdd2d3e3e156982d9d9d8ad",
}
EXPECTED = {"training": (1000, 233, 274), "evaluation": (120, 114, 161)}


def _load(folder, split):
    files = sorted(folder.glob("*.json"))
    _require(len(files) == EXPECTED[split][0], "unexpected number of ARC-AGI-2 tasks")
    raw = {}
    for file in files:
        _require(re.fullmatch(r"[0-9a-f]{8}\.json", file.name) and not file.is_symlink(), "invalid task file")
        raw[file.name] = _read(file, 1 << 19)
    manifest = "".join(f"{_digest(data)}  {name}\n" for name, data in raw.items()).encode("ascii")
    _require(_digest(manifest) == MANIFESTS[split], "ARC-AGI-2 manifest mismatch")
    return {name: json.loads(data) for name, data in raw.items()}


def _key(task):
    """Test outputs play no role. Keep multiplicities and ignore ordering on both sides."""
    demos = sorted((_grid(p["input"]), _grid(p["output"])) for p in task["train"])
    queries = sorted(_grid(q["input"]) for q in task["test"])
    return solver._hash_answers([demos, queries])


def _eligible(old, groups):
    old_keys = set(map(_key, old.values()))
    names, keys = set(), set()
    selected, overlap = {}, {}
    for split, group in groups.items():
        selected[split] = {}
        same_name = same_prompt = 0
        for name, task in group.items():
            key = _key(task)
            same_name += name in old
            same_prompt += key in old_keys
            if name in old or key in old_keys:
                continue
            _require(name not in names and key not in keys, "duplicate eligible task")
            names.add(name)
            keys.add(key)
            selected[split][name] = task
        overlap[split] = dict(
            original=len(group),
            same_name=same_name,
            same_prompt=same_prompt,
            excluded=len(group) - len(selected[split]),
        )
    return selected, overlap


def _row(split, name, predictions, targets):
    _require(bool(targets) and len(predictions) == len(targets), "wrong prediction count")
    answers = [grids for _, grids, _ in predictions]
    row = dict(split=split, task=name, inputs=len(targets))
    for method in ("base", "extended"):
        grids = [p if base or method == "extended" else () for base, p, _ in predictions]
        row[method + "_coverage"] = int(all(grids))
        for k, n in (("first", 1), ("three", 3)):
            row[method + "_" + k] = int(all(t in g[:n] for g, t in zip(grids, targets, strict=True)))
    added = [rule for old, _, rule in predictions if not old]
    gain = row["extended_first"] - row["base_first"]
    row["targeted_gain"] = int(
        gain > 0 and bool(added) and all(rule.startswith(solver.TARGETED) for rule in added)
    )
    row["other_gain"] = gain - row["targeted_gain"]
    row["rules"] = "|".join(rule or "-" for _, _, rule in predictions)
    row["predictions_sha256"] = solver._hash_answers(answers)
    return row


def _block(rows):
    totals = {key: sum(r[key] for r in rows) for key, v in rows[0].items() if type(v) is int}
    losses = sum(r["base_first"] > r["extended_first"] for r in rows)
    return dict(
        tasks=len(rows), **totals, losses=losses, criterion_met=totals["targeted_gain"] >= 1 and losses == 0
    )


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    solver._check_sources()
    old = _training(training) | arc._tasks(evaluation)
    _require(len(old) == 800, "changed ARC-AGI-1 task identifiers")
    new = {s: _load(arc2 / s, s) for s in EXPECTED}
    selected, overlap = _eligible(old, new)
    batch = []
    for split, group in selected.items():
        n = sum(len(t["test"]) for t in group.values())
        _require((len(new[split]), len(group), n) == EXPECTED[split], "changed overlap or eligible count")
        for task in group.values():
            demos = [(p["input"], p["output"]) for p in task["train"]]
            batch.extend((demos, t["input"]) for t in task["test"])
    # Complete all inputs for both splits before any comparison with target grids.
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        predictions = list(pool.map(solver._predict, batch, chunksize=3))
    cursor = 0
    rows = []
    blocks = {}
    for split, group in selected.items():
        start = len(rows)
        for name, task in group.items():
            targets = [_grid(t["output"]) for t in task["test"]]
            end = cursor + len(targets)
            rows.append(_row(split, name, predictions[cursor:end], targets))
            cursor = end
        blocks[split] = _block(rows[start:])
    _require(cursor == len(predictions) == 435, "unexpected prediction count")
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    trials = out.getvalue().encode("ascii")
    summary = dict(
        protocol_commit=PLAN,
        criterion_met=all(b["criterion_met"] for b in blocks.values()),
        arc2_commit=SOURCE,
        arc1_commit=arc.ARC_COMMIT,
        manifests_sha256=MANIFESTS,
        sources_sha256={mod.__name__: sha for mod, sha in solver.HASHES.items()},
        overlap=overlap,
        **blocks,
        trials_sha256=_digest(trials),
        scope="Public ARC-AGI-2 after excluding prior names or prompts. A task needs all inputs correct. No human or private leaderboard comparison.",
    )
    return {"trials.csv": trials, "summary.json": (json.dumps(summary, indent=2) + "\n").encode()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("training", "evaluation", "arc2"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(args.training, args.evaluation, args.arc2, args.jobs)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, data in files.items():
            if args.check:
                _require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == data, f"{name} changed")
            else:
                with (args.out / name).open("xb") as fp:
                    fp.write(data)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "mode": "verified" if args.check else "generated",
                "criterion_met": json.loads(files["summary.json"])["criterion_met"],
            }
        )
    )


if __name__ == "__main__":
    main()
