"""Coordinate a commons experiment. Only complete generations enter the journal."""

import re
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from . import basin, civilization, observatory, runner
from .batch import _read
from .frontier_store import COMMONS_PROTOCOL as PROTOCOL
from .frontier_store import Journal
from .store import encode

MANIFEST = "commons-run.json"
REPORT = "commons.json"
VIEW = "council.html"
_MAX_BYTES = 16 * 1024 * 1024


def render(report):
    """Insert inert JSON last, after hashing the exact bundled CSS and JavaScript."""
    template = files("nodera").joinpath("commons.html").read_text(encoding="utf-8")
    for tag in ("style", "script"):
        template = template.replace(f"__{tag.upper()}_HASH__", observatory._digest(template, tag))
    escapes = {ord(c): f"\\u{ord(c):04x}" for c in "<>&\u2028\u2029"}
    return template.replace("__PUBLIC_REPORT__", encode(report).translate(escapes))


def _report(config, rows):
    return dict(schema_version=1, config=config, generations=len(rows), timeline=rows)


def simulate(config, generations, cancel=None):
    """Replay just the public configuration, without a store, renderer or external input."""
    basin.validate(config, generations)
    state, rows = {}, []
    for n in range(1, generations + 1):
        if cancel is not None and cancel.is_set():
            raise InterruptedError("verification interrupted")
        state, row = basin.advance(config, n, state)
        rows.append(row)
    return _report(config, rows)


def _read_bounded(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"expected a regular, unlinked {path.name} file")
    if path.stat().st_size > _MAX_BYTES:
        raise ValueError("commons file too large")
    try:
        return _read(path)
    except RecursionError as exc:
        raise ValueError("commons file nested too deeply") from exc


def verify(path, cancel=None):
    """Compare every reported value to a fresh run. Do not open the private journal."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError("refusing linked commons report")
    report = _read_bounded(path / REPORT if path.is_dir() else path)
    if (
        set(report) != {"schema_version", "config", "generations", "timeline"}
        or type(report["schema_version"]) is not int
        or report["schema_version"] != 1
        or not isinstance(report["timeline"], list)
        or len(report["timeline"]) != report["generations"]
    ):
        raise ValueError("invalid commons report")
    result = simulate(report["config"], report["generations"], cancel)
    if civilization._digest(result) != civilization._digest(report):
        raise ValueError("commons report does not reproduce from the supplied settings")
    return result


def _load(directory):
    if directory.is_symlink() or (directory / (MANIFEST + ".tmp")).is_symlink():
        raise ValueError("refusing linked commons plan")
    info = _read_bounded(directory / MANIFEST)
    if set(info) != {"protocol", "config", "run_id", "backend", "total", "completed", "status"}:
        raise ValueError("incomplete commons plan")
    basin.validate(info["config"], info["total"])
    if (
        info["protocol"] != PROTOCOL
        or not isinstance(info["run_id"], str)
        or not re.fullmatch(r"commons-[a-f0-9]{32}", info["run_id"])
        or info["backend"] not in ("sqlite", "postgres")
        or type(info["completed"]) is not int
        or not 0 <= info["completed"] <= info["total"]
        or info["status"] not in ("running", "paused", "completed", "failed")
        or info["status"] == "completed"
        and info["completed"] != info["total"]
    ):
        raise ValueError("invalid commons plan")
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


def _publish(directory, report):
    data = encode(report) + "\n"
    if len(data.encode("utf-8")) > _MAX_BYTES:
        raise ValueError("commons report too large")
    with TemporaryDirectory(dir=directory, prefix=".export-") as temp:
        tmp = Path(temp)
        (tmp / REPORT).write_text(data, encoding="utf-8")
        (tmp / VIEW).write_text(render(report), encoding="utf-8")
        for name in (VIEW, REPORT):
            (tmp / name).replace(directory / name)


def _check_plan(info, journal):
    # An extension is committed before writing the manifest, even if the first new
    # generation is cancelled. Only that exact outstanding amendment can be recovered.
    plan = journal.plan
    approved = journal.config
    if (
        set(plan) != {"changes", "total", "previous"}
        or not isinstance(plan["changes"], list)
        or type(plan["previous"]) is not int
        or type(plan["total"]) is not int
        or not 0 <= plan["previous"] < plan["total"]
    ):
        raise ValueError("invalid commons checkpoint plan")
    basin.validate(approved, plan["total"])
    approved["charters"].extend(plan["changes"])
    basin.validate(approved, plan["total"])
    if (
        info["status"] == "completed"
        and info["total"] == journal.generation == plan["previous"]
        and info["total"] < plan["total"]
    ):
        prior = dict(approved, charters=[c for c in approved["charters"] if c["generation"] <= info["total"]])
        if civilization._digest(prior) != civilization._digest(info["config"]):
            raise ValueError("previous commons plan and journal disagree")
        info.update(config=approved, total=plan["total"], status="running")
    if (
        journal.run_id != info["run_id"]
        or journal.backend != info["backend"]
        or plan["total"] != info["total"]
        or civilization._digest(approved) != civilization._digest(info["config"])
        or not info["completed"] <= journal.generation <= min(info["completed"] + 1, info["total"])
    ):
        raise ValueError("commons journal and plan disagree")
    for row in journal.rows():
        rules = basin.active_rules(approved, row["generation"])
        if civilization._digest(row.get("rules")) != civilization._digest(rules):
            raise ValueError(f"commons charter disagrees with generation {row['generation']}")


def _run(directory, journal, info, cancel):
    info.update(status="running", completed=journal.generation)
    runner._save(directory, MANIFEST, info)
    try:
        state = journal.state
        for n in range(journal.generation + 1, info["total"] + 1):
            if cancel.is_set():
                info["status"] = "paused"
                break
            state, row = basin.advance(info["config"], n, state)
            if cancel.is_set():
                info["status"] = "paused"
                break
            journal.append(n, state, row)
            info["completed"] = n
            runner._save(directory, MANIFEST, info)
            arm = "protected" if "protected" in row else "commons"
            print(f"G{n} / {info['total']}  {arm} unmet {row[arm]['unmet']}", flush=True)
        else:
            _publish(directory, _report(info["config"], list(journal.rows())))
            info["status"] = "completed"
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
    villages=6,
    generations=12,
    trials=24,
    drought_at=6,
    charter=None,
    from_frontier=None,
    from_ledger=None,
    protect=False,
    backend="sqlite",
    cancel=None,
):
    if backend not in ("sqlite", "postgres"):
        raise ValueError("invalid backend")
    if type(villages) is not int:
        raise ValueError("villages must be an integer")
    config = dict(
        seed=seed,
        villages=villages,
        trials=trials,
        drought_at=drought_at,
        heritage=None,
        charters=[dict(generation=1, rules=basin.charter(charter, villages))],
    )
    if type(protect) is not bool:
        raise ValueError("protect must be boolean")
    if protect:
        from .protection import POLICY

        config["protection"] = POLICY
    basin.validate(config, generations)
    if from_ledger is not None:
        if from_frontier is not None:
            raise ValueError("choose one invention archive")
        from . import ledger

        config["heritage"] = ledger.heritage(from_ledger)
        basin.validate(config, generations)
    if from_frontier is not None:
        config["heritage"] = basin.heritage(from_frontier)
        basin.validate(config, generations)
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    plan = dict(total=generations, previous=0, changes=[])
    with (
        runner.exclusive(directory),
        Journal(directory, config=config, backend=backend, protocol=PROTOCOL, plan=plan) as journal,
    ):
        info = dict(
            protocol=PROTOCOL, config=config, run_id=journal.run_id, backend=backend, total=generations
        )
        return _run(directory, journal, info, cancel or Event())


def resume(directory, *, extend=0, charter=None, cancel=None):
    if type(extend) is not int or extend < 0:
        raise ValueError("extend must be a nonnegative integer")
    if charter is not None and not extend:
        raise ValueError("a new charter requires --extend N")
    directory = Path(directory)
    with runner.exclusive(directory):
        info = _load(directory)
        with Journal(directory, protocol=PROTOCOL) as journal:
            _check_plan(info, journal)
            if extend:
                if info["status"] != "completed":
                    raise ValueError("finish the current commons run before extending it")
                previous, config = info["total"], info["config"]
                if charter is not None:
                    rules = basin.charter(charter, config["villages"])
                    config["charters"].append(dict(generation=previous + 1, rules=rules))
                info["total"] += extend
                basin.validate(config, info["total"])
                journal.revise_plan(
                    dict(total=info["total"], previous=previous, changes=config["charters"][1:])
                )
            elif info["status"] == "completed" and all(
                (directory / name).is_file() for name in (VIEW, REPORT)
            ):
                raise ValueError("commons complete. Use --extend N to add generations")
            return _run(directory, journal, info, cancel or Event())
