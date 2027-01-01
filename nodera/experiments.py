"""Bounded dispatch and checkpoint-based recovery for paired experiments."""

import re
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import asdict
from pathlib import Path
from threading import Event
from uuid import uuid4

from . import WORLD_VERSION, runner
from .batch import CONDITIONS, _read, seed_range, validate_summary
from .core import Config
from .engine import Engine
from .metrics import compare

MANIFEST = "experiment.json"


def _seeds(info):
    return seed_range(info["seeds"], info["shard"], info["shards"])


def _world(info, seed, condition):
    return Config(
        seed=seed,
        condition=condition,
        turns=info["turns"],
        agents=info["agents"],
        seconds=info["seconds"],
        memory_mib=info["memory_mib"],
    )


def _validate(info):
    try:
        if (
            type(info["format"]) is not int
            or info["format"] != 1
            or info["engine_version"] != WORLD_VERSION
            or not re.fullmatch("[0-9a-f]{32}", info["experiment_id"])
            or info["backend"] not in ("sqlite", "postgres")
            or info["status"] not in ("running", "completed", "paused", "failed")
            or type(info["total"]) is not int
            or info["total"] != len(_seeds(info)) * len(CONDITIONS)
            or type(info["completed"]) is not int
            or not 0 <= info["completed"] <= info["total"]
            or info["status"] == "completed"
            and info["completed"] != info["total"]
            or type(info["seconds"]) not in (int, float)
        ):
            raise ValueError("incompatible or invalid experiment manifest")
        _world(info, 1, "base")
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("invalid experiment manifest") from exc
    return info


def status(directory):
    """Read one atomic snapshot, even when another process is updating it."""
    directory = Path(directory)
    info = _validate(_read(directory / MANIFEST))
    if info["status"] == "running":
        try:
            with runner.exclusive(directory):
                info = _validate(_read(directory / MANIFEST))
                if info["status"] == "running":
                    info["status"] = "interrupted"
        except runner.BusyError:
            pass
    return info


class Results:
    """The manifest and an iterable view of committed summaries, not a list of worlds."""

    def __init__(self, directory, info):
        self.directory = directory
        self.info = info

    def __len__(self):
        return self.info["completed"]

    def tasks(self):
        for seed in _seeds(self.info):
            for condition in CONDITIONS:
                name = f"{seed:02}-{condition}-{self.info['experiment_id']}"
                yield self.directory / name, _world(self.info, seed, condition)

    def __iter__(self):
        for path, config in self.tasks():
            if self.info["status"] == "completed" or (path / "summary.json").is_file():
                yield _summary(path, config, self.info)


def _check_world(run, path, config, info):
    expected = {**asdict(config), "disabled": []}
    if (
        run.get("run_id") != path.name
        or run.get("backend") != info["backend"]
        or run.get("engine_version") != info["engine_version"]
        or run.get("policy_version") != "v1"
        or run.get("config") != expected
    ):
        raise ValueError(f"world does not match experiment: {path.name}")


def _summary(path, config, info):
    run = _read(path / "run.json")
    _check_world(run, path, config, info)
    if run.get("status") == "stopped":
        raise ValueError(
            f"{path.name} closed by {run.get('reason')}. Start a new partition with adjusted limits"
        )
    summary = _read(path / "summary.json")
    validate_summary(run, summary, info["seeds"])
    return summary


def _one(path, config, info, cancel):
    if cancel.is_set():
        return False
    if path.is_symlink():
        raise ValueError(f"refusing linked world directory: {path.name}")
    if not path.exists() or (path.is_dir() and not any(path.iterdir())):
        result = runner.execute(config, path, cancel, backend=info["backend"], pause_on_cancel=True)
    elif (path / "summary.json").exists():
        _summary(path, config, info)
        return True
    else:
        # The process may have stopped after the final commit but before export.
        with runner.exclusive(path), Engine.resume(path) as engine:
            _check_world(engine.metadata(), path, config, info)
            if not engine.active:
                runner.export(engine)
                _summary(path, config, info)
                return True
        result = runner.supervise(path, cancel, pause_on_cancel=True)
    if result is None:
        return False
    _summary(path, config, info)
    print(f"{path.name}  {result['last_turn']} turns  {result['reason']}", flush=True)
    return True


def _dispatch(results, jobs, cancel):
    tasks = results.tasks()
    pending = {}
    info = results.info
    failure = None
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        while True:
            while len(pending) < jobs and not cancel.is_set():
                task = next(tasks, None)
                if task is None:
                    break
                path, config = task
                pending[pool.submit(_one, path, config, info, cancel)] = path
            if not pending:
                if failure is not None:
                    raise failure
                return
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                path = pending.pop(future)
                try:
                    if future.result():
                        info["completed"] += 1
                except Exception as exc:
                    # Drain outstanding workers so a sibling that already finished is counted.
                    cancel.set()
                    if failure is None:
                        info["failed_run"] = path.name
                        failure = exc
            runner._save(results.directory, MANIFEST, info)


def _run(directory, info, jobs, cancel):
    results = Results(directory, info)
    info.pop("failed_run", None)
    info.update(status="running", completed=0, jobs=jobs)
    runner._save(directory, MANIFEST, info)
    try:
        _dispatch(results, jobs, cancel or Event())
        if len(results) == info["total"]:
            # Revalidate every paired result as the evaluator consumes it.
            info["status"] = "completed"
            compare(results, directory)
        else:
            info["status"] = "paused"
    except BaseException:
        info["status"] = "failed"
        raise
    finally:
        runner._save(directory, MANIFEST, info)
    return results


def _validate_jobs(jobs):
    if type(jobs) is not int or jobs < 1:
        raise ValueError("provide a positive worker count")


def experiment(
    directory,
    seeds=20,
    jobs=1,
    turns=500,
    cancel=None,
    *,
    backend="sqlite",
    shard=0,
    shards=1,
    agents=8,
    seconds=600,
    memory_mib=1024,
):
    _validate_jobs(jobs)
    info = dict(
        format=1,
        experiment_id=uuid4().hex,
        engine_version=WORLD_VERSION,
        seeds=seeds,
        shard=shard,
        shards=shards,
        backend=backend,
        turns=turns,
        agents=agents,
        seconds=seconds,
        memory_mib=memory_mib,
        status="running",
        completed=0,
        total=len(seed_range(seeds, shard, shards)) * len(CONDITIONS),
    )
    _validate(info)
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    with runner.exclusive(directory):
        return _run(directory, info, jobs, cancel)


def resume_batch(directory, jobs=1, cancel=None):
    _validate_jobs(jobs)
    directory = Path(directory)
    with runner.exclusive(directory):
        info = _validate(_read(directory / MANIFEST))
        if info["status"] == "completed":
            raise ValueError("experiment is already complete")
        return _run(directory, info, jobs, cancel)
