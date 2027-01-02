"""Explicit commands for public sources, local study plans and reproducible experiments."""

import argparse
import csv
import http.client
import json
from pathlib import Path

from . import academy, ledger, research


def arguments(commands):
    parser = commands.add_parser(
        "research", help="explore disciplines, register tests and measure discovery speed"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    for key, help_text in [
        (
            "adapt",
            "compare peer and local rules on noisy measurements and withhold poorly validated predictions",
        ),
        ("size", "adjust a shared power law for overall size and shape, then validate separately"),
        ("sprint", "run four communities with incremental sharing or verify a saved catalogue"),
        ("guard", "bound cumulative extra absolute error when considering a peer prediction"),
        ("discover", "learn and validate a quantitative rule or test a lesson from another dataset"),
        ("checkpoint", "cross-check a private pilot roster with two exact analyses at 64 sessions"),
        ("enrollment", "manage an offline consent and participation roster"),
        ("live", "export the offline review pilot, check the page or summarize local sessions"),
        ("council", "protect a strict human majority on an unlabeled grid"),
        ("lessons", "read the 30 plain-language AI lessons offline"),
        ("fields", "infer a text or typed field transformation from examples"),
        ("induce", "propose transformations for an unlabeled grid from example pairs"),
        ("audit", "recount the registered first-answer partnership and transfer tests"),
        ("compare", "verify the three published comparisons with archived human answers"),
        ("findings", "read the published outcomes, limits and open questions offline"),
        ("search", "find sources by title, topic or method"),
        ("connect", "find methods in other disciplines with matching tags"),
        ("atlas", "export an offline library and notebook editor"),
        ("import", "add bibliographic records from a local CSL-JSON array with DOIs"),
        ("crossref", "send an explicit bibliographic query to Crossref for DOI metadata"),
        ("review", "check a two-source notebook, without endorsing its hypothesis"),
        ("register", "freeze the notebook, metric and required pair count"),
        ("record", "append observations with new pair IDs to a new file"),
        ("verify", "recompute the plan ID, comparisons and replication status offline"),
        ("invent", "build a reusable invention library with the set of tried pairs"),
        ("ledger", "evaluate the two registered coordination cohorts"),
        ("confirm", "repeat the frozen relay study on the separate 1,024-seed holdout"),
        ("relay", "test rapid knowledge sharing against the original and ledger on two task families"),
        ("speed", "run or reproduce both registered invention cohorts"),
    ]:
        cmd = actions.add_parser(key, help=help_text)
        if key in ("search", "connect", "atlas", "review", "register"):
            cmd.add_argument("--library", type=Path, help="additional reference array")
        if key in ("atlas", "crossref", "import", "register", "record"):
            cmd.add_argument("--out", type=Path, required=True)
        if key == "search":
            cmd.add_argument("query", nargs="?", default="")
            cmd.add_argument("--field", choices=academy.FIELDS)
        if key == "connect":
            cmd.add_argument("id")
        if key in ("crossref", "import"):
            if key == "crossref":
                cmd.add_argument("query")
                cmd.add_argument("--limit", type=int, default=10)
            else:
                cmd.add_argument("file", type=Path)
            cmd.add_argument("--field", choices=academy.FIELDS, required=True)
            cmd.add_argument("--topic", required=True)
            cmd.add_argument("--tag", action="append", required=True, help="repeat for multiple tags")
        if key in ("review", "register"):
            cmd.add_argument("notebook", type=Path)
        if key == "register":
            cmd.add_argument("--metric", required=True)
            cmd.add_argument("--goal", choices=("higher", "lower"), required=True)
            cmd.add_argument("--pairs", type=int, required=True)
            cmd.add_argument(
                "--comparisons", type=int, default=1, help="family size for a 0.05 Bonferroni correction"
            )
        if key in ("record", "verify"):
            cmd.add_argument("plan", type=Path)
        if key == "record":
            cmd.add_argument("csv", type=Path)
        if key == "sprint":
            cmd.add_argument("--family", choices=("layered", "mixed"))
            cmd.add_argument(
                "--batched",
                action="store_true",
                help="run four local worker processes and exchange discoveries once per generation",
            )
            cmd.add_argument("--seed", type=int)
            mode = cmd.add_mutually_exclusive_group()
            mode.add_argument("--out", type=Path)
            mode.add_argument("--check", type=Path)
        if key == "guard":
            cmd.add_argument("data", type=Path, help="JSON containing budget, history and next")
        if key == "size":
            cmd.add_argument("data", type=Path, help="train, validation and queries with two measurements")
            cmd.add_argument("--lesson", type=Path, required=True, help="two positive exponents from a donor")
        if key in ("discover", "adapt"):
            cmd.add_argument("data", type=Path, help="JSON containing train, validation and queries")
            cmd.add_argument("--lesson", type=Path, help="a proposed JSON rule to validate first")
            cmd.add_argument("--export", type=Path, help="write only validated exponents to a new file")
        if key in ("adapt", "size"):
            cmd.add_argument(
                "--max-error", type=float, required=True, help="maximum validation log error in (0,1]"
            )
        if key == "discover":
            cmd.add_argument("--tolerance", type=float, default=1e-6, help="maximum absolute log error")
        if key == "checkpoint":
            cmd.add_argument("directory", type=Path, metavar="DIR")
        if key == "enrollment":
            from . import enrollment

            enrollment.add_arguments(cmd)
        if key == "live":
            mode = cmd.add_mutually_exclusive_group(required=True)
            mode.add_argument("--out", type=Path, help="write a new standalone pilot page")
            mode.add_argument("--check", type=Path, help="check an exported pilot page")
            mode.add_argument(
                "--design", action="store_true", help="compute design sensitivity without responses"
            )
            mode.add_argument("--sessions", type=Path, help="directory of local anonymous session files")
        if key in ("induce", "council", "fields"):
            cmd.add_argument("puzzle", type=Path, help="JSON containing train pairs and a query")
        if key == "council":
            cmd.add_argument("--answers", type=Path, required=True, help="JSON array of human first grids")
        if key == "induce":
            mode = cmd.add_mutually_exclusive_group()
            mode.add_argument(
                "--structure", action="store_true", help="try structural rules after abstention"
            )
            mode.add_argument(
                "--review", action="store_true", help="compare alternative methods and show their votes"
            )
            mode.add_argument(
                "--inherit",
                action="store_true",
                help="reuse other agents' rules when all demonstrations agree",
            )
            mode.add_argument(
                "--learn",
                action="store_true",
                help="fit panel, motif, object and cell rules when classroom rules abstain",
            )
            mode.add_argument("--apprentice", action="store_true", help="use the 30 taught rules")
            mode.add_argument(
                "--revised", action="store_true", help="try the five revisions before the 30 taught rules"
            )
            mode.add_argument("--repertoire", action="store_true", help="also try external follow-up rules")
            mode.add_argument("--extended", action="store_true", help="try spatial rules on abstention")
            mode.add_argument(
                "--human-answer", type=Path, help="replay the original selector with a local grid"
            )
        if key == "audit":
            audit = cmd.add_mutually_exclusive_group()
            audit.add_argument(
                "--benchmarks",
                action="store_true",
                help="compare each method with the mean, 95th percentile and best recorded human score",
            )
            audit.add_argument(
                "--progress",
                action="store_true",
                help="verify the study index and recount the latest follow-up decisions",
            )
            audit.add_argument(
                "--learning",
                action="store_true",
                help="recount five studies of rule learning and matched human attempts",
            )
            audit.add_argument(
                "--teaching", action="store_true", help="check teaching, repairs and external human decisions"
            )
            audit.add_argument(
                "--followups", action="store_true", help="check the four later independent decisions"
            )
        if key in ("compare", "audit"):
            cmd.add_argument("--check", type=Path, required=True, help="root of the published reports")
        if key == "invent":
            cmd.add_argument("--seed", type=int, default=42)
            cmd.add_argument("--out", type=Path, required=True)
        if key in ("speed", "ledger", "relay", "confirm"):
            cmd.add_argument("--jobs", type=int, default=4)
            outputs = cmd.add_mutually_exclusive_group(required=True)
            outputs.add_argument("--out", type=Path)
            outputs.add_argument("--check", type=Path)


def execute(args):
    key = args.action
    if key == "checkpoint":
        from . import checkpoint

        return checkpoint.check(args.directory)
    if key == "enrollment":
        from . import enrollment

        return enrollment.run(args)
    if key == "size":
        from . import size_model

        return size_model.run(args)
    if key == "sprint":
        from . import sprint

        return sprint.run(args)
    if key == "guard":
        from . import safeguard

        return safeguard.run(args)
    if key == "adapt":
        from . import adaptive

        return adaptive.run(args)
    if key == "discover":
        from . import laws

        return laws.run(args)
    if key == "live" and args.design:
        from . import live_design

        return live_design.analyze()
    if key == "lessons":
        from .apprentice import lessons

        return lessons()
    if key == "live":
        from . import live

        return live.run(args)
    if key in ("induce", "council", "fields"):
        from . import induction

        task = academy.read(args.puzzle)
        academy.require(
            type(task) is dict and task.keys() == {"train", "query"}, "expected train and query only"
        )
        train = task["train"]
        limit = 20 if key == "fields" else 10
        academy.require(
            type(train) is list
            and 1 <= len(train) <= limit
            and all(type(p) is dict and p.keys() == {"input", "output"} for p in train),
            f"expected 1..{limit} demonstration pairs",
        )
        demos = [(p["input"], p["output"]) for p in train]
        if key == "fields":
            from . import text_rules

            elementary, result = text_rules.compare(demos, task["query"])
            return dict(
                status="proposed" if result else "abstained",
                elementary=elementary,
                proposal=result,
                graded=False,
            )
        if key == "council":
            from . import council, synthesis

            answers = academy.read(args.answers)
            academy.require(type(answers) is list and 2 <= len(answers) <= 1000, "expected 2..1000 votes")
            votes = [induction._grid(g) for g in answers]
            items = synthesis.proposals(demos, task["query"])
            selection = council.choose(items[0]["output"] if items else None, votes)
            return dict(
                action=selection.action,
                voters=len(votes),
                plurality_votes=selection.votes,
                group=selection.group,
                keep_individual_answers=selection.action != "override",
                graded=False,
            )
        if args.review:
            from . import deliberate

            return deliberate.review(demos, task["query"])
        if args.structure:
            from . import explore

            items = explore.proposals(demos, task["query"])
        elif args.inherit:
            from . import inheritance

            items = inheritance.proposals(demos, task["query"])
        elif args.learn:
            from . import generalization

            items = generalization.proposals(demos, task["query"])
        elif args.apprentice:
            from . import apprentice

            items = apprentice.proposals(demos, task["query"])
        elif args.revised:
            from . import revision

            items = revision.proposals(demos, task["query"])
        elif args.repertoire:
            from . import repertoire

            items = repertoire.proposals(demos, task["query"])
        elif args.extended:
            from . import synthesis

            items = synthesis.proposals(demos, task["query"])
        else:
            items = induction.proposals(demos, task["query"])
        if args.human_answer is not None:
            from .partnership import choose

            human = academy.read(args.human_answer)
            induction._grid(human)
            machine = items[0]["output"] if items else None
            return dict(
                selected="program" if items else "human",
                output=choose(machine, human),
                rule=items[0]["rule"] if items else None,
                graded=False,
            )
        return dict(status="proposed" if items else "abstained", proposals=items)
    if key == "audit":
        if args.benchmarks:
            from . import benchmark_audit

            return benchmark_audit.verify(args.check)
        if args.progress:
            from . import study_progress

            return study_progress.verify(args.check)
        if args.learning:
            from . import learning_audit

            return learning_audit.verify(args.check)
        if args.teaching:
            from . import teaching_audit

            return teaching_audit.verify(args.check)
        if args.followups:
            from .progress import verify_all

            return verify_all(args.check)
        from .joint import verify

        return verify(args.check)
    if key == "compare":
        from .comparison import verify

        return verify(args.check)
    if key == "confirm":
        from . import confirmation

        return confirmation.run(args.jobs, args.out, args.check)
    if key == "relay":
        from . import relay

        return relay.run(args.jobs, args.out, args.check)
    if key == "findings":
        return academy.findings()
    if key == "invent":
        data = ledger.simulate(args.seed, export=True)
        academy.save(args.out, data)
        return dict(tested=len(data["attempts"]), tools=len(data["tools"]))
    if key in ("speed", "ledger"):
        data = research.learning(args.jobs) if key == "speed" else ledger.study(args.jobs)
        if args.check:
            academy.require(
                research.digest(data) == research.digest(academy.read(args.check)),
                "study differs from a fresh simulation",
            )
        else:
            academy.save(args.out, data)
        return dict(
            criterion_met=data["criterion_met"],
            cohorts=[{k: v for k, v in c.items() if k != "observations"} for c in data["cohorts"]],
        )
    if key == "verify":
        return research.status(academy.read(args.plan))
    if key == "record":
        data = research.record_evidence(academy.read(args.plan), args.csv)
        academy.save(args.out, data)
        return research.status(data)
    if key in ("crossref", "import"):
        items = academy.crossref(args.query, args.limit) if key == "crossref" else academy.read(args.file)
        sources = academy.import_doi(items, args.field, args.topic, args.tag)
        academy.validate(academy.catalog() + sources)
        academy.save(args.out, sources)
        return dict(records=len(sources), status="metadata_only")
    sources = academy.catalog(args.library)
    if key == "search":
        return academy.search(sources, args.query, args.field)
    if key == "connect":
        return academy.connect(sources, args.id)
    if key == "atlas":
        html = academy.render(sources)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as out:
            out.write(html)
        return dict(records=len(sources), fields=len({s["field"] for s in sources}))
    proposal = academy.review(academy.read(args.notebook), sources)
    if key == "review":
        return proposal
    plan = research.register(proposal, args.metric, args.goal, args.pairs, args.comparisons)
    academy.save(args.out, plan)
    return research.status(plan)


def main(args, parser: argparse.ArgumentParser):
    try:
        print(json.dumps(execute(args), ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except KeyboardInterrupt:
        return 130
    except (ValueError, OSError, csv.Error, http.client.HTTPException) as exc:
        parser.error(str(exc))
