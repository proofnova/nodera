"""Run each world in a supervised process. Evaluate only durable, finished turns."""

import json
import os
import resource
import signal
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

from .batch import CONDITIONS, partition
from .core import Config
from .engine import Engine
from .metrics import compare, summarize


def _worker(directory, memory):
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    try:
        with Engine.resume(directory) as engine:
            engine.run()
    except MemoryError:
        return 75
    return 0


def _rss(pid):
    """RSS of the simulation and its selector. A hard address-space limit also applies."""
    try:
        children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
        return sum(
            int(Path(f"/proc/{p}/statm").read_text().split()[1]) for p in [pid, *children]
        ) * os.sysconf("SC_PAGE_SIZE")
    except (FileNotFoundError, ProcessLookupError):
        return 0


def _save(directory, name, data):
    temp = directory / (name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(directory / name)


def export(engine, peak=0):
    if engine.active:
        raise ValueError("cannot evaluate a running world")
    directory = engine.store.directory
    run = engine.metadata()
    run["peak_rss_bytes"] = peak
    _save(directory, "run.json", run)
    temp = directory / "events.jsonl.tmp"
    with temp.open("w", encoding="utf-8") as file:
        for line in engine.store.lines():
            file.write(line + "\n")
    temp.replace(directory / "events.jsonl")
    summary = summarize(run, engine.events())
    if summary["spent"] + summary["remaining"] != engine.config.agents * engine.config.budget:
        raise RuntimeError("ledger and checkpoint disagree")
    _save(directory, "summary.json", summary)
    return summary


def supervise(directory, cancel=None):
    """The supervisor owns the deadline and can always reopen the last committed turn."""
    directory = Path(directory).resolve()
    with Engine.resume(directory) as engine:
        if not engine.active:
            raise ValueError("run is already closed")
        limit = engine.config.memory_mib * 1024**2
        deadline = time.monotonic() + engine.config.seconds - engine.state["elapsed"]
    peak = 0
    reason = None
    process = subprocess.Popen(
        [sys.executable, "-m", "nodera.runner", str(directory), str(limit)],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
    )
    try:
        while process.poll() is None:
            peak = max(peak, _rss(process.pid))
            if peak > limit:
                reason = "memory_limit"
            elif time.monotonic() >= deadline:
                reason = "time_limit"
            elif cancel is not None and cancel.is_set():
                reason = "safety_stop"
            if reason:
                break
            time.sleep(0.025)
    except KeyboardInterrupt:
        reason = "safety_stop"
    finally:
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.wait()
    if reason is None and process.returncode:
        if process.returncode == 75:
            reason = "memory_limit"
        else:
            raise RuntimeError(f"interrupted worker, resume with python -m nodera resume {directory}")
    with Engine.resume(directory) as engine:
        if reason and engine.active:
            engine.stop(reason)
        return export(engine, peak)


def execute(config, directory, cancel=None, *, backend="sqlite"):
    directory = Path(directory)
    with Engine(config, directory, run_id=directory.name, backend=backend) as engine:
        _save(directory, "run.json", engine.metadata())
    return supervise(directory, cancel)


def experiment(directory, seeds=20, jobs=1, turns=500, cancel=None, *, backend="sqlite", shard=0, shards=1):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    if seeds < 1 or jobs < 1:
        raise ValueError("provide a positive seed count and worker count")
    tasks = [
        Config(seed=i, condition=k, turns=turns) for i in partition(seeds, shard, shards) for k in CONDITIONS
    ]
    cancel = cancel or Event()

    def one(config):
        if cancel.is_set():
            return None
        name = f"{config.seed:02}-{config.condition}-{uuid.uuid4().hex[:12]}"
        result = execute(config, directory / name, cancel, backend=backend)
        print(f"{name}  {result['last_turn']} turns  {result['reason']}", flush=True)
        return result

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = [s for s in pool.map(one, tasks) if s is not None]
    if results:
        compare(results, directory)
    return results


if __name__ == "__main__":
    sys.exit(_worker(Path(sys.argv[1]), int(sys.argv[2])))
