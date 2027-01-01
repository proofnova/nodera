"""Replay a frozen first-answer rule on a primary and a separate exploratory ARC split."""

import argparse
import csv
import io
import json
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import induction, partnership
from tools import study_induction as archive

PROTOCOL = "8dfc61408e07eea3e369ff9ee0b94877c034304d"
POLICY_SHA = "38004ceb75b7cdff19c957cf7c1730b16e70917fcab9a87bbef61ef7499244a6"
TRAIN_SHA = "a8753effe78e38dc833535c1c6baee8dd5008613de5757d51804046aa246a143"
# people, completers, attempts, observed pairs, complete pairs, scheduled slots
EXPECTED = {
    "training": (783, 689, 7916, 4736, 4350, 5120),
    "evaluation": (946, 704, 7820, 4101, 3520, 4730),
}
COLUMNS = (
    "split",
    "task",
    "participants",
    "human_hits",
    "answered",
    "machine_hit",
    "partnership_hits",
    "corrections",
    "regressions",
    "plurality_hit",
    "plurality_with_program_hit",
)


class Response(NamedTuple):
    person: str
    answer: tuple
    complete: bool
    flag: bool


class Pair(NamedTuple):
    task: str
    person: str
    complete: bool
    human: int
    machine: int
    partnership: int


def _training(path):
    files = sorted(path.glob("*.json"))
    archive._require(len(files) == 400, "expected 400 training tasks")
    raw = {}
    for file in files:
        archive._require(re.fullmatch(r"[0-9a-f]{8}\.json", file.name), "invalid task filename")
        raw[file.name] = archive._read(file, 1 << 18)
    manifest = "".join(f"{archive._digest(data)}  {name}\n" for name, data in raw.items()).encode("ascii")
    archive._require(archive._digest(manifest) == TRAIN_SHA, "training manifest SHA-256 mismatch")
    tasks = {name: json.loads(data) for name, data in raw.items()}
    archive._require(Counter(len(t["test"]) for t in tasks.values()) == {1: 386, 2: 12, 3: 2}, "wrong split")
    return tasks


def _submissions(raw, tasks):
    """Use participant and task identities, never session order, to identify an observed pair."""
    responses = {s: defaultdict(list) for s in tasks}
    people = {s: {} for s in tasks}
    attempts = defaultdict(set)
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True):
        split, task, person = row["task_type"], row["task_name"], row["hashed_id"]
        archive._require(
            split in tasks
            and task in tasks[split]
            and person
            and row["complete"] in ("true", "false")
            and row["solved"] in ("true", "false")
            and row["attempt_number"] in ("1", "2", "3"),
            "invalid attempt metadata",
        )
        complete = row["complete"] == "true"
        archive._require(people[split].setdefault(person, complete) == complete, "completion flag changed")
        number = int(row["attempt_number"])
        seen = attempts[split, person, task]
        archive._require(number not in seen, "duplicate attempt")
        seen.add(number)
        if number == 1:
            response = Response(
                person, archive._submission(row["test_output_grid"]), complete, row["solved"] == "true"
            )
            responses[split][task].append(response)
    archive._require(people["training"].keys().isdisjoint(people["evaluation"]), "overlapping participants")
    archive._require(
        all(sorted(a) == list(range(1, len(a) + 1)) for a in attempts.values()), "missing attempt"
    )
    coverage = {}
    for split, group in responses.items():
        archive._require(set(group) == set(tasks[split]), "missing human task")
        n, c, a, p, cp, slots = EXPECTED[split]
        counts = (
            len(people[split]),
            sum(people[split].values()),
            sum(len(seq) for (s, _, _), seq in attempts.items() if s == split),
            sum(len(records) for records in group.values()),
            sum(r.complete for records in group.values() for r in records),
        )
        archive._require(counts == (n, c, a, p, cp), "inconsistent sample coverage")
        coverage[split] = dict(
            attempts=a,
            participants=n,
            complete_participants=c,
            incomplete_participants=n - c,
            observed_pairs=p,
            complete_pairs=cp,
            incomplete_pairs=p - cp,
            scheduled_slots=slots,
            missing_slots=slots - p,
        )
    return responses, coverage


def _plurality(responses):
    votes = Counter(r.answer for r in responses)
    return min(votes, key=lambda grid: (-votes[grid], grid))


def _decide(predictions, responses):
    """Do not provide this stage with targets. Freeze both individual and group decisions."""
    decisions = {}
    for name, ranked in predictions.items():
        proposal = ranked[0] if ranked else None
        plurality = _plurality(responses[name])
        chosen = [partnership.choose(proposal, r.answer) for r in responses[name]]
        decisions[name] = proposal, chosen, plurality, partnership.choose(proposal, plurality)
    return decisions


def _score(split, targets, responses, decisions):
    rows, pairs, discrepancies = [], [], 0
    for name, target in targets.items():
        machine, chosen, plurality, combined = decisions[name]
        machine_hit = int(machine == target)
        current = []
        for record, choice in zip(responses[name], chosen, strict=True):
            hit = int(record.answer == target)
            discrepancies += hit != record.flag
            current.append(
                Pair(name, record.person, record.complete, hit, machine_hit, int(choice == target))
            )
        pairs.extend(current)
        rows.append(
            dict(
                split=split,
                task=name,
                participants=len(current),
                human_hits=sum(x.human for x in current),
                answered=int(machine is not None),
                machine_hit=machine_hit,
                partnership_hits=sum(x.partnership for x in current),
                corrections=sum(x.partnership > x.human for x in current),
                regressions=sum(x.partnership < x.human for x in current),
                plurality_hit=int(plurality == target),
                plurality_with_program_hit=int(combined == target),
            )
        )
    return rows, pairs, discrepancies


def _rates(pairs, *, person=False, exact=False):
    groups = defaultdict(list)
    for pair in pairs:
        groups[pair.person if person else pair.task].append(pair)
    report = dict(
        tasks=len({p.task for p in pairs}), participants=len({p.person for p in pairs}), pairs=len(pairs)
    )
    rates = {}
    for method in ("human", "machine", "partnership"):
        if not groups:
            report[method + "_rate"] = None
            continue
        rate = sum(Fraction(sum(getattr(p, method) for p in g), len(g)) for g in groups.values()) / len(
            groups
        )
        report[method + "_rate"] = float(rate)
        rates[method] = rate
        if exact:
            report[method + "_rate_exact"] = str(rate)
    gain = rates["partnership"] - rates["human"] if groups else None
    report["gain"] = float(gain) if groups else None
    if exact:
        report["gain_exact"] = str(gain)
    return report


def _strong(pairs):
    # Each pair is evaluated using only its participant's other tasks in the entire split.
    counts = Counter(p.person for p in pairs)
    hits = Counter(p.person for p in pairs if p.human)
    return {
        (p.person, p.task)
        for p in pairs
        if counts[p.person] >= 4 and 4 * (hits[p.person] - p.human) >= 3 * (counts[p.person] - 1)
    }


def _block(rows, all_pairs, strong):
    coverage = {r["task"]: r["answered"] for r in rows}
    pairs = [p for p in all_pairs if p.task in coverage]
    result = _rates(pairs, exact=True)
    answered = sum(coverage.values())
    machine_hits = sum(r["machine_hit"] for r in rows)
    result.update(
        answered=answered,
        abstained=len(rows) - answered,
        machine_solved=machine_hits,
        machine_misses=len(rows) - machine_hits,
        wrong_proposals=answered - machine_hits,
        human_misses=sum(1 - p.human for p in pairs),
        partnership_misses=sum(1 - p.partnership for p in pairs),
    )
    for key in ("corrections", "regressions"):
        result[key] = sum(r[key] for r in rows)
        result[key + "_rate"] = float(sum(Fraction(r[key], r["participants"]) for r in rows) / len(rows))
    votes = [(r["plurality_hit"], r["plurality_with_program_hit"]) for r in rows]
    plain, combined = sum(a for a, b in votes), sum(b for a, b in votes)
    result["plurality"] = dict(
        human_solved=plain,
        partnership_solved=combined,
        human_rate=plain / len(rows),
        partnership_rate=combined / len(rows),
        gain=(combined - plain) / len(rows),
        corrections=sum(b > a for a, b in votes),
        regressions=sum(b < a for a, b in votes),
    )
    result["covered_tasks"] = _rates([p for p in pairs if coverage[p.task]])
    result["abstained_tasks"] = _rates([p for p in pairs if not coverage[p.task]])
    result["equal_person"] = _rates(pairs, person=True)
    result["completers"] = _rates([p for p in pairs if p.complete])
    result["strong_others"] = _rates([p for p in pairs if (p.person, p.task) in strong])
    return result


def _passed(block):
    return Fraction(block["gain_exact"]) >= Fraction(1, 100) and Fraction(
        block["partnership_rate_exact"]
    ) > Fraction(block["machine_rate_exact"])


def _analyze(tasks, raw):
    archive._require(set(tasks["training"]).isdisjoint(tasks["evaluation"]), "overlapping tasks")
    ranked = {split: archive._predict(group) for split, group in tasks.items()}
    records, coverage = _submissions(raw, tasks)
    decisions = {s: _decide(ranked[s], records[s]) for s in tasks}
    trials, report = [], {}
    for split, group in tasks.items():
        targets = {k: archive._grid(t["test"][0]["output"]) for k, t in group.items()}
        rows, pairs, discrepancies = _score(split, targets, records[split], decisions[split])
        trials.extend(rows)
        strong = _strong(pairs)
        section = dict(
            **coverage[split], first_flag_disagreements=discrepancies, overall=_block(rows, pairs, strong)
        )
        if split == "training":
            for key, half in (("first_half", rows[:200]), ("second_half", rows[200:])):
                block = _block(half, pairs, strong)
                block["criterion_met"] = _passed(block)
                section[key] = block
        report[split] = section
    report["criterion_met"] = all(
        report["training"][half]["criterion_met"] for half in ("first_half", "second_half")
    )
    return trials, report


def generate(training, evaluation, human):
    for module, digest in ((induction, archive.SOLVER_SHA), (partnership, POLICY_SHA)):
        raw = archive._read(Path(module.__file__), 1 << 20).replace(b"\r\n", b"\n")
        archive._require(archive._digest(raw) == digest, "frozen implementation SHA-256 mismatch")
    raw = archive._read(human, 8_101_534)
    archive._require(archive._digest(raw) == archive.HUMAN_SHA, "attempt file SHA-256 mismatch")
    tasks = dict(training=_training(training), evaluation=archive._tasks(evaluation))
    rows, report = _analyze(tasks, raw)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    trials = stream.getvalue().encode("ascii")
    summary = dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        protocol_url=f"https://github.com/proofnova/nodera/blob/{PROTOCOL}/docs/partnership-protocol.md",
        solver_sha256=archive.SOLVER_SHA,
        choice_sha256=POLICY_SHA,
        arc_commit=archive.ARC_COMMIT,
        training_manifest_sha256=TRAIN_SHA,
        evaluation_manifest_sha256=archive.ARC_MANIFEST_SHA,
        human_sha256=archive.HUMAN_SHA,
        trials_sha256=archive._digest(trials),
        shared_task_names=0,
        shared_participant_ids=0,
        primary="Training first answers, test[0]. In both halves, gain over human >= 0.01 and partnership > machine.",
        scope="Evaluation is exploratory. Rates are equal-task proportions except equal_person. Corrections and regressions are pair counts except under plurality, where they count tasks.",
        **report,
    )
    return {
        "trials.csv": trials,
        "summary.json": (json.dumps(summary, indent=2, allow_nan=False) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("training", "evaluation", "human"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new output directory")
    mode.add_argument("--check", type=Path, help="verify a previous report")
    args = parser.parse_args(argv)
    try:
        files = generate(args.training, args.evaluation, args.human)
        if args.check:
            for name, data in files.items():
                archive._require(
                    archive._read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == data,
                    f"{name} changed",
                )
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, data in files.items():
                with (args.out / name).open("xb") as f:
                    f.write(data)
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                criterion_met=json.loads(files["summary.json"])["criterion_met"],
            )
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
