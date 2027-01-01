"""Freeze all ConceptARC and earlier ARC predictions before grading either cohort."""

import argparse
import csv
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import concepts_audit as audit
from tools import study_generalization as base
from tools import study_induction, study_inheritance, study_synthesis, study_unseen
from tools.study_induction import _digest, _grid, _read, _require
from tools.study_partnership import _training
from tools.study_synthesis import ROOT

PINS = {
    "nodera/structural.py": "9e502b0cc04fb2e664ae2d325d7408169fc2a8cd5ba81752f1146d5462b83e13",
    "nodera/explore.py": "53dc2d47ef95ab001c6e6bfff129821711ae684c4711e76e84bea09fe16b437d",
    "nodera/motion.py": "20c1379be7e5991524081826a2ca07872c303b7c368c1aada3ca200e8fadca53",
}


def _sources():
    study_inheritance._sources()
    study_synthesis._check_sources()
    for path, digest in PINS.items():
        _require(
            _digest(_read(ROOT / path, 1 << 20).replace(b"\r\n", b"\n")) == digest, "concept solver changed"
        )


def _load(corpus):
    _require(corpus.is_dir() and not corpus.is_symlink(), "expected ConceptARC corpus directory")
    files = {}
    for path in sorted(corpus.rglob("*.json"), key=lambda p: p.relative_to(corpus).as_posix()):
        relative = path.relative_to(corpus)
        if "MinimalTasks" in relative.parts:
            continue
        _require(
            len(relative.parts) == 2 and not path.is_symlink() and not path.parent.is_symlink(),
            "unexpected corpus path",
        )
        files[relative.as_posix()] = _read(path, 1 << 19)
    audit.check_manifest({name: _digest(raw) for name, raw in files.items()})
    return [(name, _digest(raw), json.loads(raw)) for name, raw in files.items()]


def _cohorts(training, evaluation, arc2, corpus, prior):
    old = _training(training) | study_induction._tasks(evaluation)
    _require(len(old) == 800, "ARC-AGI-1 file overlap")
    groups = {s: study_unseen._load(arc2 / s, s) for s in study_unseen.EXPECTED}
    seen = {study_unseen._key(t) for t in old.values()}
    seen.update(study_unseen._key(t) for group in groups.values() for t in group.values())
    tasks = []
    for name, digest, task in _load(corpus):
        key = study_unseen._key(task)
        _require(key not in seen, "duplicate or previously seen concept prompt")
        seen.add(key)
        tasks.append(("concepts", name.split("/")[0], name, digest, task))
    for r in prior:
        split, name = r["split"], r["task"]
        tasks.append((split, r["group"], name, "-", groups[split][name]))
    return tasks


def _request(task):
    return ([(p["input"], p["output"]) for p in task["train"]], [q["input"] for q in task["test"]])


def _predict(request):
    from nodera import explore

    return explore.predict(*request)


def _score(entry, prediction):
    split, group, name, sha, task = entry
    inherited, choices = prediction
    earlier = inherited["proposals"]
    targets = [q["output"] for q in task["test"]]
    for old, new, target in zip(earlier, choices, targets, strict=True):
        _grid(target)
        _require(not old or old == new, "inherited proposals displaced")
        grids = [_grid(p["output"]) for p in new]
        _require(len(set(grids)) == len(grids) <= 3, "invalid answer list")
        for item in new:
            label = item["rule"]
            _require(
                isinstance(label, str) and label and label != "-" and not any(c in label for c in "|\r\n"),
                "invalid rule label",
            )
            _require(old or label.startswith(("structure/", "spatial/")), "invalid source")

    def counts(groups):
        return "|".join(str(len(group)) for group in groups)

    def ranks(groups):
        return "|".join(str(base.rank(group, target)) for group, target in zip(groups, targets, strict=True))

    def rules(groups):
        return "|".join(group[0]["rule"] if group else "-" for group in groups)

    return dict(
        split=split,
        group=group,
        task=name,
        file_sha256=sha,
        prompt_sha256=study_unseen._key(task),
        demos=len(task["train"]),
        inputs=len(targets),
        prior_counts=counts(earlier),
        counts=counts(choices),
        prior_ranks=ranks(earlier),
        ranks=ranks(choices),
        prior_rules=rules(earlier),
        first_rules=rules(choices),
        prior_predictions_sha256=base.digest(inherited),
        predictions_sha256=base.digest(choices),
    )


def generate(training, evaluation, arc2, corpus, programs_commit, jobs):
    _require(re.fullmatch("[0-9a-f]{40}", programs_commit), "expected full program commit")
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    _sources()
    prior = audit.prior_rows(ROOT / "reports")
    tasks = _cohorts(training, evaluation, arc2, corpus, prior)
    # Only the demonstrations and query inputs are serialized to worker processes.
    requests = [_request(task) for *_, task in tasks]
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        predictions = list(pool.map(_predict, requests))
    rows = [_score(entry, prediction) for entry, prediction in zip(tasks, predictions, strict=True)]
    return base.publish(
        rows,
        dict(
            protocol_commit=audit.PLAN,
            programs_commit=programs_commit,
            corpus_commit=audit.SOURCE,
            manifest_sha256=audit.MANIFEST,
            arc1_commit=study_induction.ARC_COMMIT,
            arc2_commit=study_unseen.SOURCE,
            prior_trials_sha256=audit.PRIOR,
            sources_sha256=PINS,
            **audit.summarize(rows, prior),
            scope="New public concepts and a separate replay of earlier tasks. No private holdout or human comparison.",
        ),
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("training", "evaluation", "arc2", "corpus"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--programs-commit", required=True)
    p.add_argument("--jobs", type=int, default=4)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    a = p.parse_args(argv)
    try:
        files = generate(a.training, a.evaluation, a.arc2, a.corpus, a.programs_commit, a.jobs)
        if a.out:
            a.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if a.check:
                _require(_read(a.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (a.out / name).open("xb") as f:
                    f.write(raw)
    except (OSError, ValueError, csv.Error) as e:
        p.error(str(e))
    summary = json.loads(files["summary.json"])
    print(
        json.dumps(
            dict(
                mode="verified" if a.check else "generated",
                criterion_met=summary["criterion_met"],
                transfer_met=summary["transfer_met"],
                total=summary["total"],
                repeated=summary["repeated"],
            )
        )
    )


if __name__ == "__main__":
    main()
