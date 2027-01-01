"""Command line interface to supervised NODERA experiments."""

import argparse
import json
import os
import signal
import sqlite3
import uuid
from pathlib import Path
from threading import Event

from . import batch as partitions
from . import civilization, commons, frontier, research_cli, scenario, sharing
from .batch import CONDITIONS
from .core import Config
from .experiments import experiment, resume_batch, status
from .runner import execute, supervise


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
    run.add_argument("--epsilon", type=float, default=0.1)
    test = commands.add_parser("t18", help="run the fixed 131-turn integration scenario")
    batch = commands.add_parser("experiment", help="compare three paired conditions")
    batch.add_argument("--seeds", type=int, default=20)
    batch.add_argument("--jobs", type=int, default=1)
    batch.add_argument("--turns", type=int, default=500)
    batch.add_argument("--shard", type=int, default=0)
    batch.add_argument("--shards", type=int, default=1)
    common = commands.add_parser(
        "commons", help="let AI villages build a shared rainwater system under a human charter"
    )
    common.add_argument("--seed", type=int, default=42)
    common.add_argument("--villages", type=int, default=6, help="communities in the basin (3..12)")
    common.add_argument("--generations", type=int, default=12, help="number of generations (1..128)")
    common.add_argument(
        "--trials", type=int, default=24, help="design trials per village and generation (1..128)"
    )
    common.add_argument(
        "--drought-at", type=int, default=6, help="first of two dry generations, 0 to disable"
    )
    common.add_argument("--protect", action="store_true", help="add a fifth policy that shares only overflow")
    common.add_argument("--charter", type=Path, help="human-approved JSON rules")
    origins = common.add_mutually_exclusive_group()
    origins.add_argument(
        "--from-ledger", type=Path, help="replay a research invention ledger and use its certified tools"
    )
    origins.add_argument(
        "--from-frontier", type=Path, help="replay an invention report and inherit its public recipes"
    )
    grow = commands.add_parser("resume-commons", help="resume the basin or extend under a new charter")
    grow.add_argument("directory", type=Path)
    grow.add_argument("--extend", type=int, default=0, metavar="N")
    grow.add_argument("--charter", type=Path, help="change rules only for a new extension")
    replay = commands.add_parser("verify-commons", help="verify the public history of a basin offline")
    replay.add_argument("directory", type=Path)
    replay.add_argument(
        "--require-protection",
        action="store_true",
        help="require and summarize a verified overflow trajectory",
    )
    council = commands.add_parser(
        "council", help="compare a proposed charter on a verified history without changing it"
    )
    council.add_argument("directory", type=Path)
    council.add_argument(
        "--charter", type=Path, help="compare these human rules, or omit for a reserve proposal"
    )
    council.add_argument("--json", action="store_true")
    council.add_argument("--lang", choices=("ko", "en"), default="ko")
    front = commands.add_parser(
        "frontier", help="compare invention across connected, independent and reset societies"
    )
    front.add_argument("--seed", type=int, default=42)
    front.add_argument("--generations", type=int, default=12)
    front.add_argument("--societies", type=int, default=4, help="societies per arm (1..32)")
    front.add_argument(
        "--budget", type=int, default=96, help="candidate trials per society per generation (1..4096)"
    )
    front.add_argument(
        "--from-civilization", type=Path, help="weave the final eight S11 works into the training canvas"
    )
    evolve = commands.add_parser("resume-frontier", help="recover a frontier or add generations")
    evolve.add_argument("directory", type=Path)
    evolve.add_argument("--extend", type=int, default=0, metavar="N")
    verify = commands.add_parser("verify-frontier", help="replay and compare a public frontier.json offline")
    verify.add_argument("directory", type=Path)
    civ = commands.add_parser("civilization", help="let generations inherit peer-tested knowledge and works")
    civ.add_argument("--seed", type=int, default=42, help="founding seed, incremented for each generation")
    civ.add_argument("--generations", type=int, default=4)
    civ.add_argument("--turns", type=int, default=96, help="maximum turns per generation")
    civ.add_argument("--shift-at", type=int, metavar="G", help="reverse both dialects from generation G")
    civ.add_argument("--no-control", action="store_true", help="skip matched memory-free worlds")
    continuation = commands.add_parser(
        "resume-civilization", help="continue a paused lineage or add generations"
    )
    continuation.add_argument("directory", type=Path)
    continuation.add_argument(
        "--extend", type=int, default=0, metavar="N", help="append N generations to a completed lineage"
    )
    for command in (run, batch, civ):
        command.add_argument(
            "--agents",
            type=int,
            default=8,
            help="initial population per world (8..1024)"
            if command is civ
            else "initial population per world (1..1024)",
        )
        command.add_argument("--seconds", type=float, default=600, help="wall time limit per world")
        command.add_argument("--memory-mib", type=int, default=1024, help="memory limit per worker in MiB")
    civ.set_defaults(agents=12)
    progress = commands.add_parser("status", help="show saved experiment progress")
    progress.add_argument("directory", type=Path)
    progress.add_argument("--json", action="store_true")
    restart = commands.add_parser("resume-batch", help="continue an interrupted or paused experiment")
    restart.add_argument("directory", type=Path)
    restart.add_argument("--jobs", type=int, default=1)
    merge = commands.add_parser("merge", help="check and join completed experiment partitions")
    merge.add_argument("parts", nargs="+", type=Path)
    merge.add_argument("--out", type=Path, required=True)
    merge.add_argument("--seeds", type=int, default=20)
    commands.add_parser("init-db", help="initialize the PostgreSQL schema with NODERA_DATABASE_URL")
    for command in (run, test, batch, civ, front, common):
        command.add_argument(
            "--store",
            choices=("postgres", "sqlite"),
            default="postgres" if os.getenv("NODERA_DATABASE_URL") else "sqlite",
        )
        command.add_argument("--out", type=Path, help="new run or comparison directory")
    resume = commands.add_parser("resume", help="recover an interrupted world from its latest commit")
    resume.add_argument("directory", type=Path)
    maintenance = commands.add_parser(
        "inspect-route", help="plan a closed route through all 24 verified collector sites"
    )
    maintenance.add_argument("directory", type=Path)
    maintenance.add_argument("--village", type=int, required=True)
    maintenance.add_argument("--generation", type=int)
    maintenance.add_argument(
        "--refine", action="store_true", help="share the best route across 24 search candidates"
    )
    research_cli.arguments(commands)
    sharing.arguments(commands)
    for key in (
        "run",
        "t18",
        "experiment",
        "civilization",
        "frontier",
        "merge",
        "resume",
        "resume-batch",
        "resume-civilization",
        "resume-frontier",
        "commons",
        "resume-commons",
    ):
        commands.choices[key].add_argument(
            "--share-config", type=Path, help="TOML settings for the completed report"
        )
    args = parser.parse_args()
    if args.command == "research":
        return research_cli.main(args, parser)
    if args.command == "inspect-route":
        from .inspection import inspection

        try:
            result = inspection(args.directory, args.village, args.generation)
            if args.refine:
                from . import refinement

                original = result["route"]
                refined = refinement.plan(original[0], original[1:-1])
                if refined["baseline"] != result["length"]:
                    raise ValueError("inconsistent starting route")
                result.update(refined)
            print(json.dumps(result))
            return 0
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if args.command in sharing.COMMANDS:
        try:
            return sharing.main(args)
        except KeyboardInterrupt:
            return 130
        except (ValueError, RuntimeError) as exc:
            parser.error(str(exc))
        except (OSError, sqlite3.Error):
            parser.error("inbox I/O failed. Check the directory, database or port.")
    if args.command == "status":
        try:
            reader = status
            if (args.directory / commons.MANIFEST).exists():
                reader = commons.status
            elif (args.directory / frontier.MANIFEST).exists():
                reader = frontier.status
            elif (args.directory / civilization.MANIFEST).exists():
                reader = civilization.status
            info = reader(args.directory)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        if args.json:
            print(json.dumps(info, indent=2))
        else:
            unit = "generations" if info.get("protocol") in (frontier.PROTOCOL, commons.PROTOCOL) else "runs"
            print(f"{info['status']} • {info['completed']}/{info['total']} {unit} • {info['backend']}")
            if "failed_run" in info:
                print(f"failed run • {info['failed_run']}")
        return 0
    if args.command in ("council", "verify-commons"):
        from . import deliberation

        try:
            report = commons.verify(args.directory)
            if args.command == "verify-commons":
                if args.require_protection:
                    from .protection import summary

                    print(json.dumps(summary(report), ensure_ascii=False))
                else:
                    count = "five" if "protection" in report["config"] else "four"
                    print(f"Verified {report['generations']} generations and all {count} water balances")
            else:
                decision = deliberation.evaluate(report, args.charter)
                print(
                    json.dumps(decision, ensure_ascii=False)
                    if args.json
                    else deliberation.describe(decision, args.lang)
                )
            return 0
        except KeyboardInterrupt:
            return 130
        except (ValueError, OSError, RuntimeError) as exc:
            parser.error(str(exc))
    if args.command == "init-db":
        from .postgres import initialize

        try:
            initialize()
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print("PostgreSQL • nodera schema ready")
        return 0
    if args.command == "merge":
        try:
            partitions.merge(args.parts, args.out, args.seeds)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(args.out / "report.md")
        return sharing.completed(args.out, args.share_config)
    cancel = Event()
    previous = {sig: signal.signal(sig, lambda *_: cancel.set()) for sig in (signal.SIGINT, signal.SIGTERM)}

    def completed():
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        if cancel.is_set():
            return 130
        return sharing.completed(directory, args.share_config)

    directory = (
        args.directory
        if args.command
        in (
            "resume",
            "resume-batch",
            "resume-civilization",
            "resume-frontier",
            "verify-frontier",
            "resume-commons",
        )
        else args.out or Path("runs") / f"{args.command}-{uuid.uuid4().hex}"
    )
    print(f"NODERA  {directory}", flush=True)
    try:
        if args.command in ("commons", "resume-commons"):
            if args.command == "commons":
                info = commons.start(
                    directory,
                    seed=args.seed,
                    villages=args.villages,
                    generations=args.generations,
                    trials=args.trials,
                    drought_at=args.drought_at,
                    charter=args.charter,
                    from_frontier=args.from_frontier,
                    protect=args.protect,
                    from_ledger=args.from_ledger,
                    backend=args.store,
                    cancel=cancel,
                )
            else:
                info = commons.resume(directory, extend=args.extend, charter=args.charter, cancel=cancel)
            if info["status"] == "paused":
                print(
                    f"paused • {info['completed']}/{info['total']} generations • resume-commons {directory}"
                )
                return 130
            print(directory / commons.VIEW)
            return completed()
        if args.command == "verify-frontier":
            result = frontier.verify(directory, cancel)
            print(f"Verified {result['generations']} generations and {len(result['tools'])} shared tools")
            return 0
        if args.command in ("frontier", "resume-frontier"):
            if args.command == "frontier":
                info = frontier.start(
                    directory,
                    seed=args.seed,
                    generations=args.generations,
                    societies=args.societies,
                    budget=args.budget,
                    from_civilization=args.from_civilization,
                    backend=args.store,
                    cancel=cancel,
                )
            else:
                info = frontier.resume(directory, extend=args.extend, cancel=cancel)
            if info["status"] == "paused":
                print(
                    f"paused • {info['completed']}/{info['total']} generations • resume-frontier {directory}"
                )
                return 130
            print(directory / frontier.VIEW)
            return completed()
        if args.command in ("civilization", "resume-civilization"):
            if args.command == "civilization":
                info = civilization.start(
                    directory,
                    seed=args.seed,
                    generations=args.generations,
                    agents=args.agents,
                    turns=args.turns,
                    backend=args.store,
                    seconds=args.seconds,
                    memory_mib=args.memory_mib,
                    paired=not args.no_control,
                    shift_at=args.shift_at,
                    cancel=cancel,
                )
            else:
                info = civilization.resume(directory, extend=args.extend, cancel=cancel)
            if info["status"] == "paused":
                print(f"paused • {info['completed']}/{info['total']} runs • resume-civilization {directory}")
                return 130
            print(f"{info['generations']} generations • {directory / 'chronicle.md'}")
            return completed()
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
                agents=args.agents,
                seconds=args.seconds,
                memory_mib=args.memory_mib,
            )
        elif args.command == "resume-batch":
            summaries = resume_batch(directory, args.jobs, cancel)
        if args.command in ("experiment", "resume-batch"):
            if summaries.info["status"] == "paused":
                print(f"paused • {len(summaries)}/{summaries.info['total']} runs • resume-batch {directory}")
                return 130
            print(f"{len(summaries)} runs • {directory / 'report.md'}")
            return completed()
        if args.command == "resume":
            summary = supervise(directory, cancel)
        else:
            config = (
                scenario.configuration()
                if args.command == "t18"
                else Config(
                    seed=args.seed,
                    agents=args.agents,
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
    except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(
        f"{summary['reason']} • {summary['last_turn']} turns • "
        f"{summary['spent']} spent • {summary['remaining']} remaining"
    )
    if summary["reason"] not in ("turn_limit", "budget_exhausted"):
        return 1
    return completed()


if __name__ == "__main__":
    raise SystemExit(main())
