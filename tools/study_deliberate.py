"""Compare review with fallback on two complete external corpora, then recheck ConceptARC."""

import argparse
import csv
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import academy
from nodera import deliberate_audit as audit
from nodera.academy import require
from tools import study_concepts as previous
from tools import study_generalization as base
from tools import study_induction, study_synthesis, study_unseen
from tools.study_induction import _digest, _grid, _read
from tools.study_partnership import _training
from tools.study_synthesis import ROOT

PINS = {
    "nodera/deliberate.py": "a0d67c0b1a6cfe014cfd896112ca3e71f74e9a7b78497189c6b993941e6bd00a",
    "nodera/strips.py": "4ee53066ca9ef14946ddd589677e1c7d324bf1926d55a47418e9975c1a33f691",
}


def _sources():
    previous._sources()
    for path, digest in PINS.items():
        source = ROOT / path
        require(source.is_file() and not source.is_symlink())
        require(_digest(_read(source, 1 << 20).replace(b"\r\n", b"\n")) == digest, "review solver changed")


def _grid_or_line(value):
    if type(value) is list and len(value) == 1:
        line = value[0]
        require(type(line) is list and 1 <= len(line) <= 128)
        require(all(type(c) is int and 0 <= c <= 9 for c in line))
        return (tuple(line),)
    return _grid(value)


def _prompt(task):
    # Match study_unseen's canonicalization while allowing the additional long rows.
    demos = sorted((_grid_or_line(p["input"]), _grid_or_line(p["output"])) for p in task["train"])
    queries = sorted(_grid_or_line(q["input"]) for q in task["test"])
    return study_synthesis._hash_answers([demos, queries])


def _classify(task, split):
    require(type(task) is dict and set(task) in ({"train", "test"}, {"train", "test", "uuid"}))
    train, test = task["train"], task["test"]
    require(type(train) is list and type(test) is list and len(test) == 1)
    require(len(train) == 3 if split == "linear" else 2 <= len(train) <= 8)
    require(all(type(pair) is dict and set(pair) == {"input", "output"} for pair in train + test))
    demos, queries = previous._request(task)
    visible = [g for pair in demos for g in pair] + queries
    for grid in visible:
        _grid_or_line(grid)
        if split == "linear":
            require(len(grid) == 1)
        else:
            require(len(grid) == len(grid[0]) == 5)
    return "long" if any(len(g[0]) > 30 for g in visible) else split


def _load(folder, split):
    require(folder.is_dir() and not folder.is_symlink(), "expected a dataset directory")
    count, depth = (901, 2) if split == "linear" else (149, 1)
    files = {}
    for path in sorted(folder.rglob("*.json"), key=lambda p: p.relative_to(folder).as_posix()):
        relative = path.relative_to(folder)
        require(
            len(relative.parts) == depth
            and path.is_file()
            and not path.is_symlink()
            and not path.parent.is_symlink()
        )
        files[relative.as_posix()] = _read(path, 1 << 19)
    require(len(files) == count, "missing benchmark file")
    manifest = "".join(f"{_digest(raw)}  {name}\n" for name, raw in files.items())
    require(_digest(manifest.encode("utf-8")) == audit.MANIFESTS[split], "changed source manifest")
    for raw in files.values():
        task = academy.loads(raw)
        yield _classify(task, split), _digest(raw), task


def _old_prompts(training, evaluation, arc2):
    old = _training(training) | study_induction._tasks(evaluation)
    require(len(old) == 800, "unexpected ARC-AGI-1 coverage")
    seen = {study_unseen._key(task) for task in old.values()}
    for split in study_unseen.EXPECTED:
        seen.update(study_unseen._key(task) for task in study_unseen._load(arc2 / split, split).values())
    return seen


def _cohorts(training, evaluation, arc2, corpus, linear, mini):
    seen = _old_prompts(training, evaluation, arc2)
    entries = []
    for split, folder in (("linear", linear), ("mini", mini)):
        entries.extend(_load(folder, split))
    entries.extend(("concepts", sha, task) for _, sha, task in previous._load(corpus))
    require(Counter(s for s, _, _ in entries) == {"linear": 615, "long": 286, "mini": 149, "concepts": 160})
    for _, _, task in entries:
        key = _prompt(task)
        require(key not in seen, "previously seen or duplicated prompt")
        seen.add(key)
    return entries


def _predict(request):
    from nodera import deliberate, explore

    # Reproduce all old ranked ConceptARC guesses independently of the first-answer comparison.
    choices = explore.predict(*request)[1] if len(request[1]) == 3 else None
    return deliberate.predict(*request), choices


def _status(value, target):
    if value is None:
        return "abstain", "-"
    try:
        grid = _grid_or_line(value)
    except ValueError:
        return "invalid", base.digest(["invalid", value])
    return ("hit" if grid == target else "miss"), base.digest(grid)


def _score(index, entry, prediction):
    split, sha, task = entry
    answers, choices = prediction
    targets = [_grid_or_line(q["output"]) for q in task["test"]]
    require(type(answers) is list and len(answers) == len(targets))
    require(all(type(p) is dict and set(p) == set(audit.MODES) for p in answers))
    ranks = candidates = "-"
    if split == "concepts":
        require(choices is not None and len(choices) == len(answers) == 3)
        for item, group in zip(answers, choices, strict=True):
            require(
                base.digest(item["previous"]) == base.digest(group[0]["output"] if group else None),
                "changed previous answer",
            )
        ranks = "|".join(
            str(base.rank(group, q["output"])) for group, q in zip(choices, task["test"], strict=True)
        )
        candidates = base.digest(choices)
    else:
        require(choices is None and len(answers) == 1)
    row = dict(
        split=split,
        task=str(index),
        file_sha256=sha,
        prompt_sha256=_prompt(task),
        demos=str(len(task["train"])),
        inputs=str(len(targets)),
        previous_ranks=ranks,
        previous_candidates_sha256=candidates,
    )
    hashes = {}
    for method in audit.MODES:
        if split == "long" and method != "review":
            require(answers[0][method] is None, "baseline not defined for long rows")
            states, digests = ("na",), ("-",)
        else:
            states, digests = zip(
                *(_status(p[method], t) for p, t in zip(answers, targets, strict=True)), strict=True
            )
        row[method] = "|".join(states)
        hashes[method + "_sha256"] = "|".join(digests)
    return row | hashes


def generate(training, evaluation, arc2, corpus, linear, mini, programs_commit, jobs):
    require(1 <= jobs <= 16, "expected 1..16 workers")
    metadata = audit.metadata(programs_commit, PINS)
    _sources()
    entries = _cohorts(training, evaluation, arc2, corpus, linear, mini)
    requests = [previous._request(task) for _, _, task in entries]
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        predictions = list(pool.map(_predict, requests))
    # Only after every worker has closed do targets and earlier scores enter the comparison.
    rows = [
        _score(i, task, prediction)
        for i, (task, prediction) in enumerate(zip(entries, predictions, strict=True), 1)
    ]
    return base.publish(rows, metadata | audit.summarize(rows, audit.prior_rows(ROOT / "reports")))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    paths = ("training", "evaluation", "arc2", "corpus", "linear", "mini")
    for name in paths:
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--programs-commit", required=True)
    parser.add_argument("--jobs", type=int, default=4)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(*(getattr(args, k) for k in paths), args.programs_commit, args.jobs)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (args.out / name).open("xb") as f:
                    f.write(raw)
    except (OSError, ValueError, csv.Error) as e:
        parser.error(str(e))
    summary = json.loads(files["summary.json"])
    print(
        json.dumps(
            {k: summary[k] for k in ("criterion_met", "repeat_met", "linear", "mini", "long", "concepts")}
        )
    )


if __name__ == "__main__":
    main()
