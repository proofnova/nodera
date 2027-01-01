"""A resumable lineage of independent worlds, with paired, memory-free controls."""

import hashlib
import json
import re
from dataclasses import asdict
from pathlib import Path
from threading import Event
from uuid import uuid4

from . import WORLD_VERSION, chronicle, culture, inquiry, runner
from .batch import _read
from .core import Config
from .engine import Engine

MANIFEST = "lineage.json"
GENERATION = "generation.json"
EMPTY = {"rules": [], "works": []}


def _digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def _file_digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _config(info, generation):
    return Config(
        seed=info["seed"] + generation - 1,
        turns=info["turns"],
        agents=info["agents"],
        memory_mib=info["memory_mib"],
        seconds=info["seconds"],
    )


def _modes(info):
    return ("inherit", "reset") if info["paired"] else ("inherit",)


def _validate(info):
    try:
        if (
            any(
                type(info[k]) is not int
                for k in (
                    "format",
                    "seed",
                    "generations",
                    "agents",
                    "turns",
                    "memory_mib",
                    "completed",
                    "total",
                )
            )
            or not re.fullmatch(r"[0-9a-f]{32}", info["lineage_id"])
            or info["format"] != 1
            or info["engine_version"] != WORLD_VERSION
            or info["backend"] not in ("sqlite", "postgres")
            or type(info["paired"]) is not bool
            or info["protocol"] != inquiry.PROTOCOL
            or info["generations"] < 1
            or info["agents"] < 8
            or type(info["seconds"]) not in (int, float)
            or info["status"] not in ("running", "completed", "paused", "failed")
            or not 0 <= info["completed"] <= info["total"] == len(_modes(info)) * info["generations"]
            or (info["status"] == "completed" and info["completed"] != info["total"])
            or (
                info["shift_at"] is not None
                and (type(info["shift_at"]) is not int or not 2 <= info["shift_at"] <= info["generations"])
            )
        ):
            raise ValueError(
                "invalid lineage: use at least 8 agents, positive generations and shift-at in 2..generations"
            )
        _config(info, 1)
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("invalid lineage manifest") from exc
    return info


def status(directory):
    path = Path(directory) / MANIFEST
    info = _validate(_read(path))
    if info["status"] == "running":
        try:
            with runner.exclusive(directory):
                info = _validate(_read(path))
                if info["status"] == "running":
                    info["status"] = "interrupted"
        except runner.BusyError:
            pass
    return info


def _identity(info, generation, condition, heritage):
    return dict(
        protocol=inquiry.PROTOCOL,
        lineage_id=info["lineage_id"],
        generation=generation,
        condition=condition,
        founder_seed=info["seed"],
        paired=info["paired"],
        shift_at=info["shift_at"],
        input_digest=_digest(heritage),
    )


def public_record(engine):
    """Derive the next cohort's small allowlisted input directly from the sealed checkpoint."""
    state = engine.state["civilization"]
    if engine.state["status"] != "completed" or engine.state["reason"] not in (
        "turn_limit",
        "budget_exhausted",
    ):
        raise ValueError("cannot inherit an unfinished or stopped generation")
    art = culture.collect(engine)
    works = art.pop("works")
    rules = [{key: claim["rule"][key] for key in inquiry.RULE_FIELDS} for claim in state["active"].values()]
    row = dict(
        generation=state["generation"],
        condition=state["condition"],
        seed=engine.config.seed,
        agents=engine.config.agents,
        last_turn=engine.turn,
        **state["stats"],
        **art,
        inherited=state["inherited"],
        active=len(rules),
        discoveries=state["discoveries"],
    )
    # A control may discover new interpretations but can never be a parent.
    heritage = dict(rules=rules, works=works) if row["condition"] == "inherit" else EMPTY
    return dict(row=row, heritage=heritage)


def _validate_world(engine, config, path, identity, backend):
    society = engine.state.get("civilization", {})
    if (
        engine.run_id != path.name
        or engine.store.backend != backend
        or engine.state["version"] != WORLD_VERSION
        or _digest(asdict(engine.config)) != _digest(asdict(config))
        or any(society.get(k) != v for k, v in identity.items())
    ):
        raise ValueError(f"foreign generation or changed parent: {path.name}")


def _read_completed(engine, path):
    """Do not accept an edited export as input to a descendant."""
    record = public_record(engine)
    if (path / GENERATION).exists() and _digest(_read(path / GENERATION)) != _digest(record):
        raise ValueError(f"public record does not match checkpoint: {path.name}")
    meta = _read(path / "run.json") if (path / "run.json").exists() else {}
    summary = _read(path / "summary.json") if (path / "summary.json").exists() else None
    events = path / "events.jsonl"
    # summary.json is the last file written. Its presence seals all preceding
    # exports. Never repair by trusting a public JSON record in place of the DB.
    if summary is not None and meta:
        if (
            any(meta.get(k) != v for k, v in engine.metadata().items())
            or meta.get("event_count") != engine.state["serial"]
            or meta.get("summary_digest") != _digest(summary)
            or (events.exists() and _file_digest(events) != meta.get("events_digest"))
        ):
            raise ValueError(f"generation export differs from the sealed result: {path.name}")
    if not meta or summary is None or not events.exists() or not (path / GENERATION).exists():
        summary = runner.export(engine, meta.get("peak_rss_bytes", 0))
    predictions = summary.get("predictions")
    river = predictions.get("river") if isinstance(predictions, dict) else None
    if (
        summary.get("run_id") != engine.run_id
        or summary.get("spent") != engine.state["spent"]
        or summary.get("balances") != engine.metadata()["balances"]
        or summary.get("remaining") != sum(engine.metadata()["balances"].values())
        or not isinstance(river, dict)
        or river.get("numerator") != record["row"]["hits"]
        or river.get("denominator") != record["row"]["trials"]
    ):
        raise ValueError(f"generation metadata or totals mismatch: {path.name}")
    return record


def _world(directory, info, generation, mode, heritage, cancel):
    config = _config(info, generation)
    path = directory / f"g{generation:04}-{mode}-{info['lineage_id']}"
    ordinal = (generation - 1) * len(_modes(info)) + _modes(info).index(mode) + 1
    if (
        ordinal <= info["completed"]
        and not (path / "world.sqlite" if info["backend"] == "sqlite" else path / "postgres.json").is_file()
    ):
        raise ValueError("missing previously committed world: " + path.name)
    if path.is_symlink():
        raise ValueError("refusing linked generation directory")
    identity = _identity(info, generation, mode, heritage)
    if path.exists() and any(path.iterdir()):
        if any(
            (path / file).is_symlink()
            for file in (
                GENERATION,
                "world.sqlite",
                "postgres.json",
                "summary.json",
                "run.json",
                "events.jsonl",
            )
        ):
            raise ValueError("refusing linked generation data")
        with runner.exclusive(path), Engine.resume(path) as engine:
            _validate_world(engine, config, path, identity, info["backend"])
            if engine.state["status"] == "stopped":
                raise ValueError(f"generation closed by {engine.state['reason']}. Start a new lineage")
            if not engine.active:
                return _read_completed(engine, path)
            if (path / "summary.json").exists() or (path / GENERATION).exists():
                raise ValueError("unfinished world with conflicting exports")
    else:
        shifted = info["shift_at"] is not None and generation >= info["shift_at"]
        society = inquiry.found(info["seed"], generation, mode, heritage, shifted=shifted)
        society.update(identity)
        with Engine(config, path, run_id=path.name, backend=info["backend"], civilization=society) as engine:
            runner._save(path, "run.json", engine.metadata())
    summary = runner.supervise(path, cancel, pause_on_cancel=True)
    if summary is None:
        return None
    if summary["reason"] not in ("turn_limit", "budget_exhausted"):
        raise ValueError(f"generation closed by {summary['reason']}. Start a new lineage")
    # Re-read the durable checkpoint, never a Python object left by the worker.
    with runner.exclusive(path), Engine.resume(path) as engine:
        _validate_world(engine, config, path, identity, info["backend"])
        return _read_completed(engine, path)


class _Paused(Exception):
    pass


def _generations(directory, info, cancel):
    parent = EMPTY
    seen = 0
    for generation in range(1, info["generations"] + 1):
        for mode in _modes(info):
            if cancel.is_set():
                raise _Paused
            record = _world(directory, info, generation, mode, parent if mode == "inherit" else EMPTY, cancel)
            if record is None:
                raise _Paused
            if mode == "inherit":
                parent = record["heritage"]
            row = record["row"]
            seen += 1
            if seen > info["completed"]:
                info["completed"] = seen
                runner._save(directory, MANIFEST, info)
            print(
                f"G{generation} {mode} • river {row['hits']}/{row['trials']} • "
                f"{row['active']} rules • {row['remixes']} remixes",
                flush=True,
            )
            yield row


def _run(directory, info, cancel):
    info["status"] = "running"
    runner._save(directory, MANIFEST, info)
    try:
        chronicle.build(_generations(directory, info, cancel or Event()), directory)
        info["status"] = "completed"
    except _Paused:
        info["status"] = "paused"
    except BaseException:
        info["status"] = "failed"
        raise
    finally:
        runner._save(directory, MANIFEST, info)
    return info


def start(
    directory,
    *,
    seed=42,
    generations=4,
    turns=96,
    agents=12,
    backend="sqlite",
    seconds=600,
    memory_mib=1024,
    paired=True,
    shift_at=None,
    cancel=None,
):
    info = dict(
        format=1,
        lineage_id=uuid4().hex,
        engine_version=WORLD_VERSION,
        protocol=inquiry.PROTOCOL,
        seed=seed,
        generations=generations,
        turns=turns,
        agents=agents,
        backend=backend,
        seconds=seconds,
        memory_mib=memory_mib,
        paired=paired,
        shift_at=shift_at,
        status="running",
        completed=0,
        total=generations * (2 if paired else 1),
    )
    _validate(info)
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    with runner.exclusive(directory):
        return _run(directory, info, cancel)


def resume(directory, *, extend=0, cancel=None):
    directory = Path(directory)
    with runner.exclusive(directory):
        info = _validate(_read(directory / MANIFEST))
        if type(extend) is not int or extend < 0:
            raise ValueError("extend must be a nonnegative integer")
        if info["status"] == "completed":
            if not extend:
                raise ValueError("lineage complete. Use --extend N to add generations")
            info["generations"] += extend
            info["total"] += extend * len(_modes(info))
        elif extend:
            raise ValueError("finish the current lineage before extending it")
        return _run(directory, info, cancel)
