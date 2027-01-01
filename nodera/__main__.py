"""Command line interface to supervised NODERA experiments."""

import argparse
import os
import signal
import uuid
from pathlib import Path
from threading import Event

from . import batch as partitions
from . import scenario
from .core import Config
from .runner import CONDITIONS, execute, experiment, supervise


def main():
    parser = argparse.ArgumentParser(
        prog="python -m nodera", description="NODERA • A civilization of intelligence"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="start a new isolated world")
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--turns", type=int, default=500)
    run.add_argument("--condition", choices=CONDITIONS, default="base")
    run.add_argument("--policy", choices=("adaptive", "idle"), default="adaptive")
    run.add_argument("--disable", action="append", default=[], metavar="Sxx")
    run.add_argument("--seconds", type=float, default=600)
    run.add_argument("--memory-mib", type=int, default=1024)
    run.add_argument("--epsilon", type=float, default=0.1)
    test = commands.add_parser("t18", help="run the fixed 131-turn integration scenario")
    batch = commands.add_parser("experiment", help="compare three paired conditions")
    batch.add_argument("--seeds", type=int, default=20)
    batch.add_argument("--jobs", type=int, default=1)
    batch.add_argument("--turns", type=int, default=500)
    batch.add_argument("--shard", type=int, default=0)
    batch.add_argument("--shards", type=int, default=1)
    merge = commands.add_parser("merge", help="check and join completed experiment partitions")
    merge.add_argument("parts", nargs="+", type=Path)
    merge.add_argument("--out", type=Path, required=True)
    merge.add_argument("--seeds", type=int, default=20)
    commands.add_parser("init-db", help="initialize the PostgreSQL schema with NODERA_DATABASE_URL")
    for command in (run, test, batch):
        command.add_argument(
            "--store",
            choices=("postgres", "sqlite"),
            default="postgres" if os.getenv("NODERA_DATABASE_URL") else "sqlite",
        )
        command.add_argument("--out", type=Path, help="new run or comparison directory")
    resume = commands.add_parser("resume", help="recover an interrupted world from its latest commit")
    resume.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "init-db":
        from .postgres import initialize

        initialize()
        print("PostgreSQL • nodera schema ready")
        return 0
    if args.command == "merge":
        try:
            partitions.merge(args.parts, args.out, args.seeds)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(args.out / "report.md")
        return 0
    cancel = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: cancel.set())
    directory = (
        args.directory
        if args.command == "resume"
        else args.out or Path("runs") / f"{args.command}-{uuid.uuid4().hex}"
    )
    print(f"NODERA  {directory}", flush=True)
    try:
        if args.command == "experiment":
            summaries = experiment(
                directory,
                args.seeds,
                args.jobs,
                args.turns,
                cancel,
                backend=args.store,
                shard=args.shard,
                shards=args.shards,
            )
            print(f"{len(summaries)} runs • {directory / 'report.md'}")
            return int(
                cancel.is_set()
                or any(s["reason"] not in ("turn_limit", "budget_exhausted") for s in summaries)
            )
        if args.command == "resume":
            summary = supervise(directory, cancel)
        else:
            config = (
                scenario.configuration()
                if args.command == "t18"
                else Config(
                    seed=args.seed,
                    turns=args.turns,
                    policy=args.policy,
                    condition=args.condition,
                    disabled=tuple(args.disable),
                    epsilon=args.epsilon,
                    seconds=args.seconds,
                    memory_mib=args.memory_mib,
                )
            )
            summary = execute(config, directory, cancel, backend=args.store)
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        parser.error(str(exc))
    print(
        f"{summary['reason']} • {summary['last_turn']} turns • "
        f"{summary['spent']} spent • {summary['remaining']} remaining"
    )
    return int(summary["reason"] not in ("turn_limit", "budget_exhausted"))


if __name__ == "__main__":
    raise SystemExit(main())
