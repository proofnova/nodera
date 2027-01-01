"""Paired experiments on reusable programs, with one durable commit per generation."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from . import civilization, culture, loom, observatory, runner
from .batch import _read
from .frontier_store import PROTOCOL, Journal

MANIFEST = "frontier-run.json"
REPORT = "frontier.json"
VIEW = "observatory.html"
LIMITS = {"societies": 32, "generations": 256, "budget": 4096}


def _validate(config, generations):
    if not isinstance(config, dict) or set(config) != {"seed", "societies", "budget", "tapestry"}:
        raise ValueError("invalid frontier configuration")
    if type(config["seed"]) is not int or not -(2**53) < config["seed"] < 2**53:
        raise ValueError("seed must be an integer representable in the observatory")
    for key, maximum in LIMITS.items():
        value = generations if key == "generations" else config[key]
        if type(value) is not int or not 1 <= value <= maximum:
            raise ValueError(f"{key} must be an integer between 1 and {maximum}")
    canvas = config["tapestry"]
    if canvas is not None and (
        not isinstance(canvas, str) or len(canvas) != loom.CELLS or set(canvas) - set("0123")
    ):
        raise ValueError("invalid source tapestry")


def _art(directory):
    """Use only the last cohort's eight certified public S11 works, in catalogue order."""
    folder = Path(directory)
    with runner.exclusive(folder):
        info = civilization._validate(_read(folder / civilization.MANIFEST))
        if info["status"] != "completed":
            raise ValueError("finish the source civilization before using its works")
        number = info["generations"]
        path = folder / f"g{number:04}-inherit-{info['lineage_id']}"
        if path.is_symlink() or any(
            (path / f).is_symlink() for f in ("world.sqlite", "postgres.json", "generation.json")
        ):
            raise ValueError("refusing linked source")
        from .engine import Engine

        with runner.exclusive(path), Engine.resume(path) as engine:
            state = engine.state.get("civilization", {})
            if (
                engine.run_id != path.name
                or state.get("lineage_id") != info["lineage_id"]
                or state.get("generation") != number
                or state.get("condition") != "inherit"
            ):
                raise ValueError("mismatched source civilization")
            record = civilization.public_record(engine)
            if civilization._digest(_read(path / civilization.GENERATION)) != civilization._digest(record):
                raise ValueError("source artwork does not match checkpoint")
            works = record["heritage"]["works"]
    if len(works) != culture.CAPACITY:
        raise ValueError("the last generation must leave eight public works")
    return "".join(str(symbol) for work in works for symbol in work["symbols"])


def _load(directory):
    if (directory / MANIFEST).is_symlink():
        raise ValueError("refusing linked frontier plan")
    info = _read(directory / MANIFEST)
    try:
        _validate(info["config"], info["total"])
        if (
            info["protocol"] != PROTOCOL
            or info["backend"] not in ("sqlite", "postgres")
            or type(info["completed"]) is not int
            or not 0 <= info["completed"] <= info["total"]
            or info["status"] not in ("running", "paused", "completed", "failed")
            or info["status"] == "completed"
            and info["completed"] != info["total"]
        ):
            raise ValueError("invalid frontier plan")
    except KeyError as exc:
        raise ValueError("incomplete frontier plan") from exc
    return info


def status(directory):
    directory = Path(directory)
    info = _load(directory)
    if info["status"] == "running":
        try:
            with runner.exclusive(directory):
                info = _load(directory)
                if info["status"] == "running":
                    info["status"] = "interrupted"
        except runner.BusyError:
            pass
    return info


def _report(config, state, history, examiner, display):
    tools = state["shared"]
    library, _ = loom.replay(tools, examiner)
    if history[-1]["shared"]["solved"] != len(tools):
        raise ValueError("catalogue and score disagree")
    return dict(
        schema_version=1,
        **config,
        generations=len(history),
        total=len(examiner.answers),
        input=display,
        primitives=[
            dict(id=f"p{i}", name=name, order=list(order), output=loom.apply(order, display))
            for i, (name, order) in enumerate(loom.brushes(config["tapestry"]), 1)
        ],
        timeline=history,
        tools=[
            dict(t, order=list(library[t["id"]]), output=loom.apply(library[t["id"]], display)) for t in tools
        ],
    )


def simulate(config, generations, cancel=None):
    """Recompute without a checkpoint, filesystem or model provider."""
    _validate(config, generations)
    workshop, examiner, display = loom.world(config["seed"], config["tapestry"])
    state, history = {}, []
    for n in range(1, generations + 1):
        if cancel and cancel.is_set():
            raise InterruptedError("verification interrupted")
        state, row = loom.advance(workshop, examiner, config, n, state)
        history.append(row)
    return _report(config, state, history, examiner, display)


def verify(path, cancel=None):
    """Reproduce a public report from its settings. Never trust or run supplied code."""
    path = Path(path)
    if path.is_dir():
        path = path / REPORT
    if path.stat().st_size > 2**20:
        raise ValueError("frontier report too large")
    report = _read(path)
    try:
        config = {key: report[key] for key in ("seed", "societies", "budget", "tapestry")}
        result = simulate(config, report["generations"], cancel)
    except KeyError as exc:
        raise ValueError("incomplete frontier report") from exc
    if civilization._digest(result) != civilization._digest(report):
        raise ValueError("frontier does not reproduce from the supplied settings")
    return result


def _publish(directory, result):
    with TemporaryDirectory(dir=directory, prefix=".export-") as temp:
        tmp = Path(temp)
        (tmp / REPORT).write_text(
            json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        (tmp / VIEW).write_text(observatory.render(result), encoding="utf-8")
        for name in (VIEW, REPORT):
            (tmp / name).replace(directory / name)


class _Pause(Exception):
    pass


def _run(directory, journal, info, cancel):
    def check():
        if cancel.is_set():
            raise _Pause

    config = journal.config
    info.update(status="running", completed=journal.generation)
    runner._save(directory, MANIFEST, info)
    try:
        workshop, examiner, display = loom.world(config["seed"], config["tapestry"])
        state = journal.state
        for n in range(journal.generation + 1, info["total"] + 1):
            check()
            state, row = loom.advance(workshop, examiner, config, n, state, check)
            check()
            journal.append(n, state, row)
            info["completed"] = n
            runner._save(directory, MANIFEST, info)
            scores = " · ".join(f"{arm} {row[arm]['solved']}" for arm in loom.ARMS)
            print(f"G{n} / {info['total']}  {scores}", flush=True)
        result = _report(config, state, list(journal.rows()), examiner, display)
        _publish(directory, result)
        info["status"] = "completed"
    except _Pause:
        info["status"] = "paused"
    except BaseException:
        info["status"] = "failed"
        raise
    finally:
        info["completed"] = journal.generation
        runner._save(directory, MANIFEST, info)
    return info


def start(
    directory,
    *,
    seed=42,
    generations=12,
    societies=4,
    budget=96,
    backend="sqlite",
    from_civilization=None,
    cancel=None,
):
    directory = Path(directory)
    config = dict(seed=seed, societies=societies, budget=budget, tapestry=None)
    _validate(config, generations)
    if backend not in ("sqlite", "postgres"):
        raise ValueError("invalid backend")
    if from_civilization is not None:
        config["tapestry"] = _art(from_civilization)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    with runner.exclusive(directory), Journal(directory, config=config, backend=backend) as journal:
        info = dict(
            protocol=PROTOCOL, config=config, run_id=journal.run_id, backend=backend, total=generations
        )
        return _run(directory, journal, info, cancel or Event())


def resume(directory, *, extend=0, cancel=None):
    directory = Path(directory)
    if type(extend) is not int or extend < 0:
        raise ValueError("extend must be a nonnegative integer")
    with runner.exclusive(directory):
        info = _load(directory)
        with Journal(directory) as journal:
            if (
                journal.config != info["config"]
                or journal.run_id != info.get("run_id")
                or journal.backend != info["backend"]
                or not info["completed"] <= journal.generation <= min(info["completed"] + 1, info["total"])
            ):
                raise ValueError("frontier journal and plan disagree")
            if info["status"] == "completed":
                if extend:
                    info["total"] += extend
                    _validate(journal.config, info["total"])
                elif all((directory / name).is_file() for name in (VIEW, REPORT)):
                    raise ValueError("frontier complete. Use --extend N to add generations")
            elif extend:
                raise ValueError("finish the current frontier before extending it")
            return _run(directory, journal, info, cancel or Event())
