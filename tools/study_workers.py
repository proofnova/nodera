"""Measure four local renderers, or verify published outcomes against both execution paths."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from time import perf_counter_ns

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import frontierclock, ledger, relay, worker_pool
from nodera import workers as audit
from nodera.academy import require
from nodera.comparison import _read
from tools import study_elapsed, study_frontierclock

WARMUP = (("layered", 110001), ("mixed", 130001))
OUTCOMES = ("cumulative", "batch_sizes", "catalogue_sha256", "reached", "wait", "proposals")


def check_sources():
    study_frontierclock.check_sources()
    _read(Path(worker_pool.__file__), audit.POOL_SHA256)


def trial(workers, family, seed, arm, *, run=worker_pool.run, score=frontierclock.score):
    start = perf_counter_ns()
    ws, judge = relay.world(family, seed)
    books, counts, sizes, sent, received = run(workers, ws, judge, seed, arm)
    ns = perf_counter_ns() - start
    digest = hashlib.sha256(json.dumps(books, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(
        elapsed_ns=ns,
        **score(arm, ns, counts, sizes),
        cumulative="|".join(map(str, counts)),
        batch_sizes="|".join(map(str, sizes)),
        catalogue_sha256=digest,
        requests=(len(sizes) - 1) * len(workers) if workers else 0,
        request_bytes=sent,
        reply_bytes=received,
    )


def compare(rows, workers=None, *, trial=trial, reference_trial=study_frontierclock.trial):
    """Repetitions agree by parse(). Independently check each unique seed and arm."""
    for row in rows:
        if row["pair"] != 1:
            continue
        args = (row["family"], row["seed"], row["arm"])
        reference = reference_trial(*args, reference=True)
        require(all(reference[k] == row[k] for k in OUTCOMES), "reference outcome mismatch")
        if workers:
            fresh = trial(workers, *args)
            require(all(fresh[k] == row[k] for k in OUTCOMES + audit.TRAFFIC), "worker replay mismatch")


def measure(
    *, audit=audit, trial=trial, reference_trial=study_frontierclock.trial, check_sources=check_sources
):
    check_sources()
    host = dict(study_elapsed.environment(), workers=ledger.CITIES, coordinators=1)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=audit.COLUMNS, lineterminator="\n")
    writer.writeheader()
    with worker_pool.pool() as workers:
        for family, seed in WARMUP:
            for arm in audit.ARMS:
                trial(workers, family, seed, arm)
        for i, item in enumerate(audit.schedule(), 1):
            family, seed, pair, position, arm = item
            result = trial(workers, family, seed, arm)
            writer.writerow(
                dict(run=i, family=family, seed=seed, pair=pair, position=position, arm=arm, **result)
            )
    text = buffer.getvalue()
    compare(audit.parse(text), trial=trial, reference_trial=reference_trial)
    return text, audit.report(text, host)


def replay(
    root,
    *,
    study="workers",
    audit=audit,
    trial=trial,
    reference_trial=study_frontierclock.trial,
    check_sources=check_sources,
):
    check_sources()
    report = audit.verify(root)
    text = _read(root / study / "trials.csv", report["trials_sha256"])
    with worker_pool.pool() as workers:
        compare(audit.parse(text), workers, trial=trial, reference_trial=reference_trial)
    return report


def main(argv=None, *, study="workers", measure=measure, replay=replay):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new directory for a fresh run")
    mode.add_argument("--check", type=Path, help=f"published reports/{study} directory")
    args = parser.parse_args(argv)
    try:
        if args.check:
            require(args.check.name == study, f"pass the published {study} directory")
            summary = replay(args.check.parent)
        else:
            require(not args.out.exists() and not args.out.is_symlink(), "choose a new output directory")
            text, summary = measure()
            args.out.mkdir(parents=True, exist_ok=False)
            (args.out / "trials.csv").write_bytes(text.encode())
            (args.out / "summary.json").write_bytes(
                (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode()
            )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
