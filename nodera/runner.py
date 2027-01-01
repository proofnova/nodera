"""Run each world in a supervised process. Evaluate only durable, finished turns."""

import fcntl
import json
import os
import resource
import signal
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from .engine import Engine
from .metrics import summarize


class BusyError(ValueError):
    """Another coordinator or supervisor holds the directory."""


@contextmanager
def exclusive(directory):
    """Lock the inode, so replacing a progress or metadata file never drops the lock."""
    fd = os.open(directory, os.O_DIRECTORY | os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BusyError(f"another worker is running in {directory}") from exc
        yield fd
    finally:
        os.close(fd)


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
    temp = directory / "events.jsonl.tmp"

    def events(file):
        count = 0
        for line in engine.store.lines():
            file.write(line + "\n")
            count += 1
            event = json.loads(line)
            if event["run_id"] != run["run_id"] or event["event_id"] != f"e{count:07}":
                raise RuntimeError("out-of-order or foreign event")
            yield event
        if count != engine.state["serial"]:
            raise RuntimeError("incomplete ledger")
        run["event_count"] = count

    with temp.open("w", encoding="utf-8") as file:
        summary = summarize(run, events(file))
    if summary["spent"] + summary["remaining"] != engine.config.agents * engine.config.budget:
        raise RuntimeError("ledger and checkpoint disagree")
    temp.replace(directory / "events.jsonl")
    if engine.community and run["status"] == "completed":
        from .civilization import GENERATION, _digest, _file_digest, public_record

        _save(directory, GENERATION, public_record(engine))
        run["summary_digest"] = _digest(summary)
        run["events_digest"] = _file_digest(directory / "events.jsonl")
    _save(directory, "run.json", run)
    _save(directory, "summary.json", summary)
    return summary


def supervise(directory, cancel=None, *, pause_on_cancel=False):
    """The supervisor owns the deadline and can always reopen the last committed turn."""
    directory = Path(directory).resolve()
    with exclusive(directory) as lock:
        return _supervise(directory, cancel, pause_on_cancel, lock)


def _supervise(directory, cancel, pause_on_cancel, lock):
    with Engine.resume(directory) as engine:
        if not engine.active:
            # The supervisor may have died after the worker committed its final turn.
            # Rebuild an unfinished export without executing another action.
            if not (directory / "summary.json").exists():
                return export(engine)
            raise ValueError("run is already closed")
        is_community = bool(engine.community)
        if is_community and not pause_on_cancel:
            raise ValueError("use resume-civilization on the parent directory")
        limit = engine.config.memory_mib * 1024**2
        deadline = time.monotonic() + engine.config.seconds - engine.state["elapsed"]
    peak = 0
    reason = None
    process = subprocess.Popen(
        [sys.executable, "-m", "nodera.runner", str(directory), str(limit)],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        # If the supervisor is killed, the worker keeps the lease until it exits.
        pass_fds=(lock,),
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
            target = f"resume-batch {directory.parent}" if pause_on_cancel else f"resume {directory}"
            if is_community:
                target = f"resume-civilization {directory.parent}"
            raise RuntimeError(f"interrupted worker, resume with python -m nodera {target}")
    with Engine.resume(directory) as engine:
        if reason == "safety_stop" and pause_on_cancel and engine.active:
            _save(directory, "run.json", engine.metadata())
            return None
        if reason and engine.active:
            engine.stop(reason)
        return export(engine, peak)


def execute(config, directory, cancel=None, *, backend="sqlite", pause_on_cancel=False):
    directory = Path(directory)
    with Engine(config, directory, run_id=directory.name, backend=backend) as engine:
        _save(directory, "run.json", engine.metadata())
    return supervise(directory, cancel, pause_on_cancel=pause_on_cancel)


def experiment(*args, **kwargs):
    """Compatibility entry point. Results can be iterated directly from disk."""
    from .experiments import experiment as start

    return start(*args, **kwargs)


if __name__ == "__main__":
    sys.exit(_worker(Path(sys.argv[1]), int(sys.argv[2])))
