"""Run the frozen solver on fresh synthetic examples within four registered rule families."""

import argparse
import csv
import io
import json
import signal
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import novel_grids as generator
from tools import study_induction as arc
from tools import study_synthesis as solver

PROTOCOL = "f9a10c018f39e4ca9e991860a9c75e5bf76cb798"
GENERATOR_SHA = "37370d05d58084bbc35753ab02395e7adb8ea0639d5c255498e380cfdb261daf"
TIME_LIMIT = 30
RULES = {"shadow": "tiled_shadow", "border": "border_motifs", "overlap": "overlap_", "detour": "detour_"}
STATUSES = ("first", "later", "wrong", "abstain", "timeout", "error")


def _hash(value):
    return arc._digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii"))


def _sources():
    for module, expected in [(generator, GENERATOR_SHA), *solver.HASHES.items()]:
        data = arc._read(Path(module.__file__), 1 << 20).replace(b"\r\n", b"\n")
        arc._require(arc._digest(data) == expected, "registered implementation SHA-256 mismatch")
    arc._require(tuple(RULES) == generator.FAMILIES, "different family order")


def _deadline(*_):
    raise TimeoutError


def _predict(request):
    """Apply a wall-clock limit within the worker. Never send untrusted error text to a report."""
    alarm = hasattr(signal, "setitimer")
    if alarm:
        previous = signal.signal(signal.SIGALRM, _deadline)
    start = time.monotonic()
    try:
        if alarm:
            signal.setitimer(signal.ITIMER_REAL, TIME_LIMIT)
        base, guesses, rule = solver._predict(request)
        if time.monotonic() - start >= TIME_LIMIT:
            raise TimeoutError
        if bool(guesses) != bool(rule) or not isinstance(rule, str) or (base and not guesses):
            raise ValueError("invalid proposal metadata")
        return "", base, guesses, rule
    except TimeoutError:
        return "timeout", False, (), ""
    except Exception:
        return "error", False, (), ""
    finally:
        if alarm:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)


def _requests(task):
    examples, tests = task["train"], task["test"]
    arc._require(len(examples) == 3 and len(tests) == 2, "unexpected example count")
    shapes = set()
    for pair in examples + tests:
        grid = arc._grid(pair["input"])
        shapes.add((len(grid), len(grid[0])))
    arc._require(len(shapes) == 5, "reused input shape")
    demos = [(pair["input"], pair["output"]) for pair in examples]
    for _, target in demos:
        arc._grid(target)
    return [(demos, query["input"]) for query in tests]


def _matches(family, rule):
    expected = RULES[family]
    return rule.startswith(expected) if expected.endswith("_") else rule == expected


def _row(family, number, task, answers):
    row = dict(family=family, number=number, case_sha256=_hash(task), predictions_sha256=_hash(answers))
    base_first, base_three, first, three, targeted = [], [], [], [], []
    for index, (query, answer) in enumerate(zip(task["test"], answers, strict=True), 1):
        failure, base, guesses, rule = answer
        target = arc._grid(query["output"])
        rank = guesses.index(target) + 1 if target in guesses else 0
        if failure:
            status = failure
        elif not guesses:
            status = "abstain"
        elif rank == 1:
            status = "first"
        else:
            status = "later" if rank else "wrong"
        base_first.append(base and rank == 1)
        base_three.append(base and rank > 0)
        first.append(rank == 1)
        three.append(rank > 0)
        targeted.append(not base and rank == 1 and _matches(family, rule))
        row.update(
            {
                f"status_{index}": status,
                f"rank_{index}": rank,
                f"rule_{index}": rule,
                f"base_{index}": int(base),
            }
        )
    row.update(
        base_first=int(all(base_first)),
        base_three=int(all(base_three)),
        extended_first=int(all(first)),
        extended_three=int(all(three)),
        rule_gain=int(all(first) and not all(base_first) and any(targeted)),
        both_target=int(all(targeted)),
    )
    return row


def _family(rows):
    arc._require([r["number"] for r in rows] == list(range(1, 101)), "incomplete family")
    statuses = Counter(r[f"status_{i}"] for r in rows for i in (1, 2))
    arc._require(statuses.keys() <= set(STATUSES), "invalid outcome")
    totals = {
        k: sum(r[k] for r in rows)
        for k in ("base_first", "base_three", "extended_first", "extended_three", "rule_gain", "both_target")
    }
    return dict(
        tasks=len(rows),
        inputs=2 * len(rows),
        **totals,
        first_misses=len(rows) - totals["extended_first"],
        query_outcomes={k: statuses[k] for k in STATUSES},
        criterion_met=totals["extended_first"] >= 90,
    )


def _report(rows):
    arc._require(len(rows) == 400, "wrong number of cases")
    families = {family: _family([r for r in rows if r["family"] == family]) for family in generator.FAMILIES}
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    trials = stream.getvalue().encode("ascii")
    summary = dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        protocol_url=f"https://github.com/proofnova/nodera/blob/{PROTOCOL}/docs/novel-protocol.md",
        seed_hex=PROTOCOL[:16],
        generator_sha256=GENERATOR_SHA,
        solver_commit=solver.PLAN,
        sources_sha256={m.__name__: s for m, s in solver.HASHES.items()},
        trials_sha256=arc._digest(trials),
        timeout_seconds_per_query=TIME_LIMIT,
        tasks=len(rows),
        inputs=2 * len(rows),
        distinct_task_digests=len({r["case_sha256"] for r in rows}),
        criterion="Both queries correct on the first prediction in at least 90 of 100 tasks in each family.",
        criterion_met=all(b["criterion_met"] for b in families.values()),
        families=families,
        scope="Synthetic transfer within specified constructions. No human or open-ended intelligence comparison.",
    )
    return {
        "trials.csv": trials,
        "summary.json": (json.dumps(summary, indent=2, allow_nan=False) + "\n").encode(),
    }


def generate(jobs=4):
    arc._require(type(jobs) is int and 1 <= jobs <= 16, "expected 1..16 workers")
    _sources()
    seed = int(PROTOCOL[:16], 16)
    cases = [
        (family, n, generator.make_task(family, n, seed))
        for family in generator.FAMILIES
        for n in range(1, 101)
    ]
    requests = (request for _, _, task in cases for request in _requests(task))
    # The solver receives no family, index, label, other query or timing report.
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        answers = list(pool.map(_predict, requests, chunksize=2))
    arc._require(len(answers) == 2 * len(cases), "incomplete prediction batch")
    rows = [_row(family, n, task, answers[i * 2 : i * 2 + 2]) for i, (family, n, task) in enumerate(cases)]
    return _report(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new output directory")
    mode.add_argument("--check", type=Path, help="compare against both published files")
    args = parser.parse_args(argv)
    try:
        files = generate(args.jobs)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                arc._require(
                    arc._read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed"
                )
            else:
                with (args.out / name).open("xb") as fp:
                    fp.write(raw)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    result = json.loads(files["summary.json"])
    print(
        json.dumps(
            dict(mode="verified" if args.check else "generated", criterion_met=result["criterion_met"])
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
