"""Local TCP executor for replayable, independent NODERA workshops."""

import json
import multiprocessing
import secrets
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from queue import Empty, SimpleQueue
from time import perf_counter_ns

from . import academy, research, sprint
from .academy import require

TIMEOUT = 60
LIMIT = 65536
WARMUP = (("layered", 110001), ("mixed", 130001))


def _send(sock, packet):
    data = json.dumps(packet, separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n"
    require(len(data) <= LIMIT)
    sock.sendall(data)


def _receive(reader):
    data = reader.readline(LIMIT + 1)
    if not data:
        raise EOFError("worker connection closed")
    require(len(data) <= LIMIT and data.endswith(b"\n"), "invalid TCP frame")
    return academy.loads(data)


def _server(listener, token, audit):
    """The auxiliary pipe carries a shutdown audit only, never assignments or results."""
    trace = []
    with listener, audit:
        listener.settimeout(TIMEOUT)
        while True:
            sock, _ = listener.accept()
            with sock, sock.makefile("rb") as reader:
                sock.settimeout(TIMEOUT)
                require(_receive(reader) == token, "unexpected connection")
                _send(sock, "ready")
                while True:
                    task = _receive(reader)
                    if task == "stop":
                        audit.send_bytes(json.dumps(trace).encode())
                        return
                    index, family, seed, mode = task
                    require(mode in ("run", "disconnect", "exit", "warmup"))
                    record = sprint.build(family, seed)
                    if mode != "warmup":
                        trace.append([index, mode, research.digest(record)])
                    if mode == "exit":
                        audit.send_bytes(json.dumps(trace).encode())
                        return
                    if mode == "disconnect":
                        break
                    _send(sock, [index, record])


class _Lane:
    """One client owns one worker. Any replacement starts in a fresh interpreter."""

    def __init__(self):
        self.trace = []
        self.lost = self.restarts = 0
        self.process = self.reader = self.sock = self.audit = None

    def start(self):
        context = multiprocessing.get_context("spawn")
        self.token = secrets.token_hex(32)
        with socket.create_server(("127.0.0.1", 0), backlog=1) as listener:
            self.address = listener.getsockname()
            self.audit, writer = context.Pipe(duplex=False)
            with writer:
                process = context.Process(target=_server, args=(listener, self.token, writer))
                process.start()
                self.process = process
        self.connect()

    def connect(self):
        self.sock = socket.create_connection(self.address, timeout=TIMEOUT)
        self.reader = self.sock.makefile("rb")
        _send(self.sock, self.token)
        require(_receive(self.reader) == "ready", "worker not ready")

    def disconnect(self):
        if self.reader:
            self.reader.close()
            self.reader = None
        if self.sock:
            self.sock.close()
            self.sock = None

    def finish(self):
        process = self.process
        try:
            if process is not None:
                if self.sock is not None:
                    _send(self.sock, "stop")
                require(self.audit.poll(TIMEOUT), "missing worker trace")
                self.trace.extend(academy.loads(self.audit.recv_bytes(LIMIT)))
        finally:
            self.disconnect()
            if self.audit is not None:
                self.audit.close()
            if process is not None:
                process.join(timeout=5)
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=5)
                if process.is_alive():
                    process.kill()
                    process.join()
                self.process = None
                code = process.exitcode
                process.close()
                require(code == 0, "unclean TCP worker shutdown")

    def request(self, index, task, mode):
        _send(self.sock, [index, *task, mode])
        try:
            reply, record = _receive(self.reader)
        except EOFError:
            if mode not in ("exit", "disconnect"):
                raise
            self.lost += 1
            self.disconnect()
            if mode == "exit":
                self.finish()
                self.start()
                self.restarts += 1
            else:
                self.connect()
            return self.request(index, task, "run")
        require(mode in ("run", "warmup") and reply == index, "unexpected worker reply")
        require((record["family"], record["seed"]) == task, "wrong job returned")
        return record

    def drain(self, pending, inject):
        while True:
            try:
                index, task = pending.get_nowait()
            except Empty:
                return
            mode = "run"
            if inject and index % 16 == 3:
                mode = "exit" if index in (3, 67) else "disconnect"
            yield index, self.request(index, task, mode)
            if inject and index % 16 == 7:
                yield index, self.request(index, task, "run")


def _drain(lane, queue, faults):
    return list(lane.drain(queue, faults))


def merge(replies, size):
    """Accept each logical job once, and reject a conflicting result for the same ID."""
    records = {}
    duplicates = 0
    for index, record in replies:
        require(type(index) is int and 0 <= index < size, "unexpected result ID")
        if index in records:
            require(records[index] == record, "conflicting duplicate")
            duplicates += 1
        else:
            records[index] = record
    require(len(records) == size, "missing result")
    return [research.digest(records[i]) for i in range(size)], duplicates


def execute(tasks, workers, faults=False):
    """Run a bounded batch with full workers, including deterministic fault injection if requested."""
    require(type(workers) is int and 1 <= workers <= 8 and type(faults) is bool)
    require(1 <= len(tasks) <= 128 and all(type(t) is tuple and len(t) == 2 for t in tasks))
    require(all(t[0] in ("mixed", "layered") and type(t[1]) is int and abs(t[1]) < 2**53 for t in tasks))
    lanes = [_Lane() for _ in range(workers)]
    with ExitStack() as stack:
        for lane in lanes:
            stack.callback(lane.finish)
            lane.start()
            for task in WARMUP:
                lane.request(-1, task, "warmup")
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=workers))
        start = perf_counter_ns()
        queue = SimpleQueue()
        for job in enumerate(tasks):
            queue.put(job)
        runs = [pool.submit(_drain, lane, queue, faults) for lane in lanes]
        digests, duplicates = merge((item for run in runs for item in run.result()), len(tasks))
        digest = research.digest(digests)
        elapsed = perf_counter_ns() - start
    trace = sorted(event for lane in lanes for event in lane.trace)
    return dict(
        elapsed_ns=elapsed,
        unique=len(digests),
        executions=len(trace),
        dropped=sum(lane.lost for lane in lanes),
        restarts=sum(lane.restarts for lane in lanes),
        duplicates=duplicates,
        result_sha256=digest,
        trace_sha256=research.digest(trace),
    )
