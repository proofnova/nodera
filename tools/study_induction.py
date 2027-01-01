"""Offline, preregistered comparison against the observed H-ARC evaluation submissions."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import induction

PROTOCOL = "7dad8df77a6d541f361df01dc25db2a0e12cf238"
SOLVER_SHA = "dce418726f01ecde88b663c97240bbf3c10cad013d1b1df1c00feefa507e06a6"
ARC_COMMIT = "399030444e0ab0cc8b4e199870fb20b863846f34"
ARC_MANIFEST_SHA = "134269cc5569e49fb8ee06a8c197714e90eb474b82e7db2bdf06cbd2ede80bd6"
HUMAN_SHA = "cb5518264110e555340a6540041f612c20f1007bd5edbef8317a676316b1e21b"
COVERAGE = dict(
    participants=946,
    complete_participants=704,
    incomplete_participants=242,
    observed_pairs=4101,
    complete_pairs=3520,
    incomplete_pairs=581,
    missing_pairs=629,
    attempts=7820,
    min_participants_per_task=5,
    max_participants_per_task=19,
)
COLUMNS = (
    "task",
    "participants",
    "human_first",
    "human_three",
    "machine_first",
    "machine_three",
    "proposals",
    "predictions_sha256",
)


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _read(path, limit):
    with path.open("rb") as fp:
        data = fp.read(limit + 1)
    _require(len(data) <= limit, "input exceeds expected size")
    return data


def _grid(grid):
    _require(
        type(grid) is list
        and 1 <= len(grid) <= 30
        and all(
            type(row) is list
            and 1 <= len(row) <= 30
            and len(row) == len(grid[0])
            and all(type(c) is int and 0 <= c <= 9 for c in row)
            for row in grid
        ),
        "invalid ARC grid",
    )
    return tuple(map(tuple, grid))


def _tasks(directory):
    paths = sorted(directory.glob("*.json"))
    _require(len(paths) == 400, "expected 400 evaluation files")
    raw = {}
    for path in paths:
        _require(re.fullmatch(r"[0-9a-f]{8}\.json", path.name), "invalid task filename")
        raw[path.name] = _read(path, 1 << 18)
    manifest = "".join(f"{_digest(data)}  {name}\n" for name, data in raw.items()).encode("ascii")
    _require(_digest(manifest) == ARC_MANIFEST_SHA, "ARC manifest SHA-256 mismatch")
    tasks = {name: json.loads(data) for name, data in raw.items()}
    _require(Counter(len(t["test"]) for t in tasks.values()) == {1: 381, 2: 19}, "ARC split changed")
    return tasks


def _predict(tasks):
    """Materialize every ordered guess before reading any target or participant response."""
    predictions = {}
    for name, task in tasks.items():
        demos = [(pair["input"], pair["output"]) for pair in task["train"]]
        answers = induction.predict(demos, task["test"][0]["input"])
        _require(type(answers) is list and len(answers) <= 3, "invalid prediction list")
        guesses = tuple(_grid(grid) for grid in answers)
        _require(len(set(guesses)) == len(guesses), "duplicate predictions")
        predictions[name] = guesses
    return predictions


def _submission(value):
    _require(re.fullmatch(r"\|(?:[0-9]+\|)+", value), "invalid H-ARC grid")
    rows = value[1:-1].split("|")
    _require(all(len(r) == len(rows[0]) for r in rows), "ragged H-ARC grid")
    return tuple(tuple(map(int, row)) for row in rows)


def _humans(raw, targets):
    """Group locally by person. Return only counters and aggregate sample metadata."""
    pairs, people = defaultdict(dict), {}
    discrepant_tasks, disagreements = set(), Counter()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
    for row in reader:
        if row["task_type"] == "training":
            continue
        name, person = row["task_name"], row["hashed_id"]
        _require(
            row["task_type"] == "evaluation"
            and name in targets
            and person
            and row["complete"] in ("true", "false")
            and row["solved"] in ("true", "false")
            and row["attempt_number"] in ("1", "2", "3")
            and row["task_number"] in ("1", "2", "3", "4", "5"),
            "invalid H-ARC attempt metadata",
        )
        complete, slots = people.setdefault(person, (row["complete"] == "true", {}))
        _require(complete == (row["complete"] == "true"), "inconsistent completion flag")
        slot = row["task_number"]
        _require(slots.setdefault(slot, name) == name, "task slot reused")
        attempts = pairs[person, name]
        attempt = int(row["attempt_number"])
        _require(attempt not in attempts, "duplicate H-ARC attempt")
        hit = _submission(row["test_output_grid"]) == targets[name]
        flag = row["solved"] == "true"
        if hit != flag:
            discrepant_tasks.add(name)
            disagreements["grid_only" if hit else "flag_only"] += 1
        attempts[attempt] = hit, flag

    for complete, slots in people.values():
        _require(
            complete == (len(slots) == 5) and len(set(slots.values())) == len(slots), "invalid task count"
        )
    observed, finished = defaultdict(Counter), defaultdict(Counter)
    for (person, name), attempts in pairs.items():
        _require(sorted(attempts) == list(range(1, len(attempts) + 1)), "missing H-ARC attempt")
        hits = dict(
            n=1,
            first=int(attempts[1][0]),
            three=int(any(hit for hit, _ in attempts.values())),
            flag_first=int(attempts[1][1]),
            flag_three=int(any(flag for _, flag in attempts.values())),
        )
        observed[name].update(hits)
        if people[person][0]:
            finished[name].update(hits)
    _require(set(observed) == set(finished) == set(targets), "missing task coverage")
    n_complete = sum(complete for complete, _ in people.values())
    counts = [c["n"] for c in observed.values()]
    # Audit the original labels separately. These do not enter the registered comparison.
    posthoc = dict(
        tasks_with_disagreements=len(discrepant_tasks),
        grid_only=disagreements["grid_only"],
        flag_only=disagreements["flag_only"],
    )
    for horizon in ("first", "three"):
        rates = [Fraction(c["flag_" + horizon], c["n"]) for c in observed.values()]
        posthoc[horizon] = dict(
            human_rate=float(sum(rates) / len(rates)), human_any_solved=sum(bool(r) for r in rates)
        )
    coverage = dict(
        participants=len(people),
        complete_participants=n_complete,
        incomplete_participants=len(people) - n_complete,
        observed_pairs=len(pairs),
        complete_pairs=5 * n_complete,
        incomplete_pairs=len(pairs) - 5 * n_complete,
        missing_pairs=5 * len(people) - len(pairs),
        attempts=sum(map(len, pairs.values())),
        min_participants_per_task=min(counts),
        max_participants_per_task=max(counts),
        solved_flag_disagreements=disagreements.total(),
        posthoc_flags=posthoc,
    )
    return observed, finished, coverage


def _comparison(rows, finished, horizon):
    count = len(rows)
    hits = sum(r["machine_" + horizon] for r in rows)
    human = sum(Fraction(r["human_" + horizon], r["participants"]) for r in rows) / count
    complete = sum(Fraction(c[horizon], c["n"]) for c in finished.values()) / count
    human_any = sum(r["human_" + horizon] > 0 for r in rows)
    gap = Fraction(hits, count) - human
    return dict(
        machine_solved=hits,
        machine_rate=hits / count,
        human_rate=float(human),
        human_rate_exact=str(human),
        human_complete_rate=float(complete),
        human_complete_rate_exact=str(complete),
        human_any_solved=human_any,
        human_any_rate=human_any / count,
        gap=float(gap),
        gap_exact=str(gap),
    )


def _score(predictions, targets, raw):
    observed, finished, coverage = _humans(raw, targets)
    rows = []
    for name, answer in targets.items():
        guesses, counts = predictions[name], observed[name]
        rows.append(
            dict(
                task=name,
                participants=counts["n"],
                human_first=counts["first"],
                human_three=counts["three"],
                machine_first=int(bool(guesses) and guesses[0] == answer),
                machine_three=int(answer in guesses),
                proposals=len(guesses),
                predictions_sha256=_digest(json.dumps(guesses, separators=(",", ":")).encode("ascii")),
            )
        )
    first = _comparison(rows, finished, "first")
    summary = dict(
        tasks=len(rows),
        **coverage,
        first=first,
        three=_comparison(rows, finished, "three"),
        criterion_met=Fraction(first["gap_exact"]) > 0,
    )
    return rows, summary


def generate(evaluation, human):
    solver = _read(Path(induction.__file__), 1 << 20).replace(b"\r\n", b"\n")
    _require(_digest(solver) == SOLVER_SHA, "frozen solver SHA-256 mismatch")
    tasks = _tasks(evaluation)
    raw = _read(human, 8_101_534)
    _require(_digest(raw) == HUMAN_SHA, "H-ARC file SHA-256 mismatch")
    predictions = _predict(tasks)
    targets = {name: _grid(task["test"][0]["output"]) for name, task in tasks.items()}
    rows, scores = _score(predictions, targets, raw)
    _require(all(scores[k] == v for k, v in COVERAGE.items()), "H-ARC coverage changed")
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    trials = stream.getvalue().encode("ascii")
    result = dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        protocol_url=f"https://github.com/proofnova/nodera/blob/{PROTOCOL}/docs/induction-protocol.md",
        solver_sha256=SOLVER_SHA,
        arc_commit=ARC_COMMIT,
        arc_manifest_sha256=ARC_MANIFEST_SHA,
        human_url="https://osf.io/download/9b4m6/",
        human_sha256=HUMAN_SHA,
        trials_sha256=_digest(trials),
        test_index=0,
        total_test_pairs=419,
        criterion="Strictly positive first-attempt gap against the observed human task mean.",
        interpretation="Rates are proportions. Gap is machine minus equally weighted human task means. "
        "The three-guess solver has no feedback. This public sample does not establish general superiority.",
        **scores,
    )
    return {
        "trials.csv": trials,
        "summary.json": (json.dumps(result, indent=2, allow_nan=False) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation", type=Path, required=True, help="ARC-AGI-1 data/evaluation directory")
    parser.add_argument("--human", type=Path, required=True, help="original H-ARC summary_data.csv")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new output directory")
    mode.add_argument("--check", type=Path, help="compare against a prior output directory")
    args = parser.parse_args(argv)
    try:
        files = generate(args.evaluation, args.human)
        if args.check:
            for name, data in files.items():
                _require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == data, f"{name} changed")
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, data in files.items():
                with (args.out / name).open("xb") as fp:
                    fp.write(data)
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
    print(
        json.dumps(
            {
                "mode": "verified" if args.check else "generated",
                "criterion_met": json.loads(files["summary.json"])["criterion_met"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
