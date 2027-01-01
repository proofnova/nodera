"""Replay strict-majority protection on both registered ARC splits, using local inputs only."""

import argparse
import csv
import io
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import council, partnership
from tools import study_induction as arc
from tools import study_partnership as baseline
from tools import study_synthesis as extension
from tools.study_induction import _digest, _grid, _read, _require

PROTOCOL = "f9a10c018f39e4ca9e991860a9c75e5bf76cb798"
COUNCIL_SHA = "7feb349ea6743c55722e6aa0e6ea458e0458899043ec3e4d84e08e324e5311ab"
TABLES = {
    "partnership": "54e9caac57e4929c3f4ef482a55339a8acd75b2a3014d00fb148ac69f88502d5",
    "synthesis": "a472c3b481d4b79b821189fa64e04714488ab176cdedb4d81feb795b0dbc3f15",
}
METHODS = ("original", "forced", "council")
SPLITS = ("training", "evaluation")
DUPLICATE = {"training": "40853293.json", "evaluation": "070dd51e.json"}
ROOT = Path(__file__).resolve().parents[1]


class Frozen(NamedTuple):
    base: tuple
    extended: tuple
    rule: str
    selected: council.Selection
    original: tuple
    forced: tuple


def _decide(prediction, answers):
    """Consume only candidate grids and ordered human responses. No task identity or target."""
    old, grids, rule = prediction
    base = grids if old else ()
    current = grids[0] if grids else None
    selected = council.choose(current, answers)

    def override(proposal):
        return (
            tuple(partnership.choose(proposal, a) for a in answers),
            partnership.choose(proposal, selected.plurality),
        )

    return Frozen(base, grids, rule, selected, override(base[0] if base else None), override(current))


def _score(target, answers, decision):
    chosen = decision.selected
    human = [a == target for a in answers]
    row = dict(
        participants=len(answers),
        plurality_votes=chosen.votes,
        human_hits=sum(human),
        plurality_hit=int(chosen.plurality == target),
        action=chosen.action,
    )
    for name, guesses in (("base", decision.base), ("extended", decision.extended)):
        row[name + "_answered"] = int(bool(guesses))
        row[name + "_hit"] = int(target in guesses[:1])
    for name, (personal, group) in zip(
        METHODS, (decision.original, decision.forced, (chosen.personal, chosen.group)), strict=True
    ):
        observed = [(before, answer == target) for before, answer in zip(human, personal, strict=True)]
        row[name + "_hits"] = sum(after for before, after in observed)
        row[name + "_corrections"] = sum(after > before for before, after in observed)
        row[name + "_losses"] = sum(after < before for before, after in observed)
        row[name + "_plurality_hit"] = int(group == target)
    return row


def _verify_prior(row, target, decision, old, new):
    """Check every shared per-task outcome after grading, never as an input to selection."""
    rename = dict(
        answered="base_answered",
        machine_hit="base_hit",
        partnership_hits="original_hits",
        corrections="original_corrections",
        regressions="original_losses",
        plurality_with_program_hit="original_plurality_hit",
    )
    _require(
        all(str(row[rename.get(key, key)]) == old[key] for key in baseline.COLUMNS),
        "original override replay changed",
    )
    _require(
        (row["split"], row["task"], decision.rule) == (new["split"], new["task"], new["rule"]),
        "extension task or rule changed",
    )
    for key, guesses in (("base", decision.base), ("extended", decision.extended)):
        _require(
            row[key + "_hit"] == int(new[key + "_first_input0"])
            and int(target in guesses) == int(new[key + "_three_input0"]),
            "first input replay changed",
        )
    if new["inputs"] == "1":
        _require(
            extension._hash_answers([decision.extended]) == new["predictions_sha256"],
            "ranked predictions changed",
        )


def _block(rows, *, decide=False):
    def total(field):
        return sum(r[field] for r in rows)

    def rate(field):
        return sum(Fraction(r[field], r["participants"]) for r in rows) / len(rows)

    human = rate("human_hits")
    block = dict(
        tasks=len(rows),
        pairs=total("participants"),
        human_hits=total("human_hits"),
        human_rate=float(human),
        human_rate_exact=str(human),
        plurality_solved=total("plurality_hit"),
        majority_tasks=sum(2 * r["plurality_votes"] > r["participants"] for r in rows),
    )
    for action in ("protected", "override", "abstained"):
        block[action + "_tasks"] = sum(r["action"] == action for r in rows)
    for key in ("base", "extended"):
        block[key + "_answered"] = total(key + "_answered")
        block[key + "_solved"] = total(key + "_hit")
    for name in METHODS:
        key = name + "_"
        score = rate(key + "hits")
        votes = [r[key + "plurality_hit"] - r["plurality_hit"] for r in rows]
        block[name] = dict(
            hits=total(key + "hits"),
            corrections=total(key + "corrections"),
            losses=total(key + "losses"),
            rate=float(score),
            rate_exact=str(score),
            gain=float(score - human),
            gain_exact=str(score - human),
            plurality_solved=total(key + "plurality_hit"),
            plurality_gain=sum(votes),
            plurality_corrections=votes.count(1),
            plurality_losses=votes.count(-1),
        )
    if decide:
        current, original = block["council"], block["original"]
        block.update(
            council.criteria(
                personal_gain=Fraction(current["gain_exact"]),
                personal_losses=current["losses"],
                original_losses=original["losses"],
                plurality_gain=current["plurality_gain"],
                plurality_losses=current["plurality_losses"],
                original_plurality_losses=original["plurality_losses"],
            )
        )
        block["criterion_met"] = block["personal_met"] and block["plurality_met"]
    return block


def _reference(name):
    raw = _read(ROOT / "reports" / name / "trials.csv", 1 << 20).replace(b"\r\n", b"\n")
    _require(_digest(raw) == TABLES[name], "prior trials table changed")
    return list(csv.DictReader(io.StringIO(raw.decode("ascii")), strict=True))


def _analyze(tasks, records, predictions):
    # Both splits and all three routes are locked before fetching any answer keys.
    entries = [(s, name) for s in SPLITS for name in tasks[s]]
    answers = [tuple(p.answer for p in records[s][name]) for s, name in entries]
    decisions = [_decide(ranked, people) for ranked, people in zip(predictions, answers, strict=True)]
    _require(
        tasks["training"][DUPLICATE["training"]] == tasks["evaluation"][DUPLICATE["evaluation"]],
        "registered duplicate mismatch",
    )
    results = {s: [] for s in SPLITS}
    disagreements = dict.fromkeys(SPLITS, 0)
    for (s, name), people, choice, old, new in zip(
        entries, answers, decisions, _reference("partnership"), _reference("synthesis"), strict=True
    ):
        target = _grid(tasks[s][name]["test"][0]["output"])
        row = dict(split=s, task=name, **_score(target, people, choice))
        _verify_prior(row, target, choice, old, new)
        disagreements[s] += sum((p.answer == target) != p.flag for p in records[s][name])
        results[s].append(row)
    return results, disagreements


def _summary(results, coverage, disagreements):
    report = {"sensitivity": {"excluded": DUPLICATE}}
    for split, rows in results.items():
        _require(len(rows) == 400, "incomplete task sample")
        distinct = [r for r in rows if r["task"] != DUPLICATE[split]]
        _require(len(distinct) == 399, "registered duplicate not found exactly once")
        report[split] = dict(
            **coverage[split],
            first_flag_disagreements=disagreements[split],
            overall=_block(rows, decide=True),
            without_duplicate=_block(distinct, decide=True),
            first_half=_block(rows[:200]),
            second_half=_block(rows[200:]),
        )
    for group, destination in (("overall", report), ("without_duplicate", report["sensitivity"])):
        for key in ("personal_met", "plurality_met", "criterion_met"):
            destination[key] = all(report[s][group][key] for s in SPLITS)
    return report


def generate(training, evaluation, human, jobs=4):
    _require(type(jobs) is int and 1 <= jobs <= 16, "expected 1..16 workers")
    extension._check_sources()
    for module, digest in ((council, COUNCIL_SHA), (partnership, baseline.POLICY_SHA)):
        data = _read(Path(module.__file__), 1 << 20).replace(b"\r\n", b"\n")
        _require(_digest(data) == digest, "frozen decision code changed")
    tasks = dict(training=baseline._training(training), evaluation=arc._tasks(evaluation))
    _require(tasks["training"].keys().isdisjoint(tasks["evaluation"]), "overlapping task names")
    raw = _read(human, 8_101_534)
    _require(_digest(raw) == arc.HUMAN_SHA, "unexpected attempts file")
    requests = [
        ([(p["input"], p["output"]) for p in task["train"]], task["test"][0]["input"])
        for split in SPLITS
        for task in tasks[split].values()
    ]
    with ProcessPoolExecutor(max_workers=jobs) as workers:
        predictions = list(workers.map(extension._predict, requests, chunksize=4))
    records, coverage = baseline._submissions(raw, tasks)
    results, disagreements = _analyze(tasks, records, predictions)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(results["training"][0]), lineterminator="\n")
    writer.writeheader()
    for split in SPLITS:
        writer.writerows(results[split])
    trials = stream.getvalue().encode("ascii")
    report = dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        arc_commit=arc.ARC_COMMIT,
        training_manifest_sha256=baseline.TRAIN_SHA,
        evaluation_manifest_sha256=arc.ARC_MANIFEST_SHA,
        human_sha256=arc.HUMAN_SHA,
        prior_tables_sha256=TABLES,
        sources_sha256={
            m.__name__: v
            for m, v in {**extension.HASHES, council: COUNCIL_SHA, partnership: baseline.POLICY_SHA}.items()
        },
        trials_sha256=_digest(trials),
        scope="Post hoc design on both previously scored splits. First input and first submission only. Rates weight tasks equally. Personal losses count person-task pairs, plurality losses count tasks. Original is the 0.11 override, forced is the 0.12 override. No live collaboration was measured.",
        **_summary(results, coverage, disagreements),
    )
    return {
        "summary.json": (json.dumps(report, indent=2, allow_nan=False) + "\n").encode(),
        "trials.csv": trials,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("training", "evaluation", "human"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(args.training, args.evaluation, args.human, args.jobs)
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
    report = json.loads(files["summary.json"])
    print(json.dumps({k: report[k] for k in ("criterion_met", "personal_met", "plurality_met")}))


if __name__ == "__main__":
    main()
