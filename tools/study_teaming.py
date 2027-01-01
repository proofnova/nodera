"""Recompute assignment-weighted decisions from the published CHI 2021 experiments."""

import argparse
import csv
import io
import json
import random
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.study_induction import _digest, _read, _require

PLAN = "51f2d6d4e48a1ff82716ecb8801e7f80ff01c4ca"
SOURCE = "6cebab4ffd2b332ebec5e27e7632e7bf1c36ba5f"
FILES = {
    "filter": ("0cc48875d451e095db8307e7b2cf616d5ad2277e200c8d2579e07db174c1f9f0", 66040, 1621),
    "prefilter": ("1074a05e0a4f113a1f8b8bfe8a887f455ad57dec5a4838fbe5357c85e3e84af6", 68810, 1689),
}
SIZES = {"amzbook": 50, "beer": 50, "lsat": 20}


def _parse(text):
    assignments = defaultdict(lambda: defaultdict(dict))
    questions = defaultdict(dict)
    identities = {}
    for r in csv.DictReader(io.StringIO(text, newline=""), strict=True):
        task, arm, person, key = (r[k] for k in ("task", "condition", "assignmentId", "questionId"))
        _require(task in SIZES and person and arm and key, "missing condition")
        _require(identities.setdefault(person, (task, arm)) == (task, arm), "mixed assignment")
        target, model, choice = (r[k] for k in ("y", "pred", "choice"))
        labels = ("A", "B", "C", "D") if task == "lsat" else ("0", "1")
        _require(all(x in labels for x in (target, model, choice)), "unexpected label")
        _require(questions[task].setdefault(key, (target, model)) == (target, model), "inconsistent item")
        record = assignments[task][arm].setdefault(person, defaultdict(list))
        record[key].append(int(choice == target))
    return assignments, questions


def _condition(records, questions, exclude=False):
    scores = []
    rescued = lost = 0
    rows = repeats = 0
    for answers in records.values():
        mult = {len(x) for x in answers.values()}
        _require(answers.keys() == questions.keys() and mult in ({1}, {2}), "missing or repeated item")
        if mult == {2}:
            repeats += 1
            if exclude:
                continue
        total = 0
        for key, choices in answers.items():
            target, model = questions[key]
            hit = Fraction(sum(choices), len(choices))
            rows += len(choices)
            total += hit
            if target == model:
                lost += 1 - hit
            else:
                rescued += hit
        scores.append(total / len(questions))
    _require(bool(scores), "empty condition")
    n = len(scores) * len(questions)
    mean = sum(scores) / len(scores)
    stats = dict(
        assignments=len(scores),
        rows=rows,
        items=len(questions),
        repeated_ids=0 if exclude else repeats,
        correct=str(mean * n),
        rate_exact=str(mean),
        rate=float(mean),
        on_model_errors=str(Fraction(rescued, n)),
        missed_model_hits=str(Fraction(lost, n)),
    )
    return stats, scores


def _interval(a, b, model, index):
    # Use integer totals on a common scale for each group. Do not treat items as independent people.
    rng = random.Random(14000 + index)

    def prepare(values):
        import math

        scale = math.lcm(*(x.denominator for x in values))
        return [int(scale * v) for v in values], scale * len(values)

    def draw(vals, denom):
        return Fraction(sum(vals[rng.randrange(len(vals))] for _ in vals), denom)

    first, second = prepare(a), prepare(b)
    gains, advantages = [], []
    for _ in range(4000):
        human = draw(*first)
        team = draw(*second)
        gains.append(team - human)
        advantages.append(team - model)

    def bounds(series):
        series.sort()
        return [float(series[i]) for i in (99, 3899)]

    return dict(over_human=bounds(gains), over_model=bounds(advantages))


def _family(arms, questions, exclude, index):
    scores = {}
    stats = {}
    for name in sorted(arms):
        stats[name], scores[name] = _condition(arms[name], questions, exclude)
    model = Fraction(sum(a == b for a, b in questions.values()), len(questions))
    human = Fraction(stats["Human"]["rate_exact"])
    team = Fraction(stats["Conf."]["rate_exact"])
    for entry in stats.values():
        _require(
            Fraction(entry["rate_exact"]) - model
            == Fraction(entry["on_model_errors"]) - Fraction(entry["missed_model_hits"]),
            "decomposition failed",
        )
    result = dict(
        items=len(questions),
        model=float(model),
        model_exact=str(model),
        human=float(human),
        team=float(team),
        over_human=float(team - human),
        over_model=float(team - model),
        beats_human=team > human,
        beats_both=team > max(human, model),
        conditions=stats,
    )
    if index is not None:
        result["intervals"] = _interval(scores["Human"], scores["Conf."], model, index)
    return result


def _analyze(assignments, questions, exclude, primary):
    families = {}
    for i, (task, size) in enumerate(SIZES.items()):
        _require(
            len(questions[task]) == size and {"Human", "Conf."} <= assignments[task].keys(), "incomplete task"
        )
        result = _family(assignments[task], questions[task], exclude, i if primary else None)
        families[task] = result
    stats = [entry for f in families.values() for entry in f["conditions"].values()]
    return dict(
        families=families,
        rows=sum(s["rows"] for s in stats),
        assignments=sum(s["assignments"] for s in stats),
        repeated_ids=sum(s["repeated_ids"] for s in stats),
        criterion_met=all(f["beats_both"] for f in families.values()),
        human_met=all(f["beats_human"] for f in families.values()),
    )


def generate(folder):
    reports = {}
    for label, (sha, n, people) in FILES.items():
        raw = _read(folder / f"decision-result-{label}.csv", 16 << 20)
        _require(_digest(raw) == sha, "archive hash changed")
        data, questions = _parse(raw.decode("utf-8-sig"))
        block = _analyze(data, questions, False, label == "filter")
        _require(
            (block["rows"], block["assignments"], block["repeated_ids"]) == (n, people, 4),
            "sample size changed",
        )
        reports[label] = block
        if label == "filter":
            reports["without_repeats"] = _analyze(data, questions, True, False)
    rows = [
        dict(sample=sample, task=task, condition=arm, **values)
        for sample, report in reports.items()
        for task, group in report["families"].items()
        for arm, values in group["conditions"].items()
    ]
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    table = buf.getvalue().encode()
    result = dict(
        protocol_commit=PLAN,
        source_commit=SOURCE,
        source_sha256={k: v[0] for k, v in FILES.items()},
        criterion_met=reports["filter"]["criterion_met"],
        human_met=reports["filter"]["human_met"],
        trials_sha256=_digest(table),
        **reports,
        scope="Published decisions by different groups. No NODERA pilot observations. Intervals condition on the original item sets.",
    )
    return {"trials.csv": table, "summary.json": (json.dumps(result, indent=2) + "\n").encode()}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = p.parse_args(argv)
    try:
        files = generate(args.data)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                _require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (args.out / name).open("xb") as fp:
                    fp.write(raw)
    except (OSError, ValueError, KeyError, csv.Error) as err:
        p.error(str(err))
    report = json.loads(files["summary.json"])
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                criterion_met=report["criterion_met"],
                human_met=report["human_met"],
            )
        )
    )


if __name__ == "__main__":
    main()
