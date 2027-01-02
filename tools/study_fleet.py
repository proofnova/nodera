"""Verify the hosted batches, rerun the original renderer, or compare a fresh set of role logs."""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import academy, fleet, fleet_audit
from nodera.academy import require
from nodera.comparison import _read


def compare_logs(directory, reference):
    """Read nine locally captured stdout files. No trust in device counts or their clocks."""
    require(directory.is_dir() and not directory.is_symlink(), "expected a direct log directory")
    total = 0
    for role in range(-1, fleet.HOSTS):
        path = directory / f"role-{role}.log"
        require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 1_048_576)
        with path.open(encoding="utf8") as stream:
            records = [academy.loads(line.split(fleet.LABEL, 1)[1]) for line in stream if fleet.LABEL in line]
        for row, (repeat, shard) in zip(records, fleet.schedule(role), strict=True):
            require(all(type(row[k]) is int for k in ("role", "repeat", "shard")))
            require(
                (row["role"], row["repeat"], row["shard"]) == (role, repeat, shard), "unexpected assignment"
            )
            baseline = reference[shard]
            require(all(type(row[k]) is type(v) and row[k] == v for k, v in baseline.items()), "wrong result")
            total += 1
    return total


def replay(sustained, jobs):
    worker = partial(fleet.solve, reference=True, sustained=sustained)
    if jobs == 1:
        return list(map(worker, range(fleet.HOSTS)))
    with ProcessPoolExecutor(jobs) as executor:
        return list(executor.map(worker, range(fleet.HOSTS)))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", required=True, type=Path, help="published reports/fleet or reports/sustained")
    p.add_argument(
        "--replay", action="store_true", help="render all distinct worlds with the reference solver"
    )
    p.add_argument("--jobs", default=1, type=int, choices=range(1, fleet.HOSTS + 1))
    p.add_argument("--logs", type=Path, help="additional role--1.log and role-0.log through role-7.log")
    args = p.parse_args(argv)
    try:
        require(args.replay or args.jobs == 1, "--jobs requires --replay")
        name = args.check.name
        result = fleet_audit.verify(args.check.parent, name)
        reference = academy.loads(_read(args.check / "reference.json", result["sha256"]["reference"]))
        if args.replay:
            actual = replay(name == "sustained", args.jobs)
            require(actual == reference, "recomputed catalogue mismatch")
        extra = compare_logs(args.logs, reference) if args.logs else None
    except (ValueError, KeyError, TypeError, OSError) as exc:
        p.error(str(exc))
    print(
        json.dumps(
            dict(
                published=result,
                reference_replayed=args.replay,
                fresh_receipts_matched=extra,
                scope="Timing and overlap refer only to the published hosted run. Local logs check content only.",
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
