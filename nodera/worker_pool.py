"""Four persistent local renderers. The coordinator alone has the sealed examiner."""

import json
import multiprocessing
from contextlib import contextmanager
from types import SimpleNamespace

from . import ledger, loom, quick_relay
from .academy import require
from .core import stream


def encode(message):
    return json.dumps(message, separators=(",", ":")).encode("ascii")


def _render(channel):
    renderer = None
    with channel:
        channel.send_bytes(b"ready")
        while raw := channel.recv_bytes():
            message = json.loads(raw)
            if "canvas" in message:
                renderer = quick_relay.Renderer(
                    SimpleNamespace(canvas=message["canvas"], examples=message["examples"])
                )
            for key, order in message["add"].items():
                renderer.add(key, order)
            hits = []
            for i, (left, right) in enumerate(message["pairs"]):
                if ids := renderer.matches(left, right):
                    hits.append((i, ids))
            channel.send_bytes(encode(hits))


def _receive(channel):
    if not channel.poll(10):
        raise TimeoutError("renderer did not respond")
    return channel.recv_bytes()


@contextmanager
def pool():
    """Spawn clean interpreters before any world exists. No sockets or shared memory."""
    context = multiprocessing.get_context("spawn")
    workers = []
    try:
        for _ in range(ledger.CITIES):
            parent, child = context.Pipe()
            process = context.Process(target=_render, args=(child,))
            try:
                process.start()
            except BaseException:
                parent.close()
                raise
            finally:
                child.close()
            workers.append((parent, process))
        require(all(_receive(channel) == b"ready" for channel, _ in workers))
        yield workers
    finally:
        for channel, _ in workers:
            try:
                channel.send_bytes(b"")
            except OSError:
                pass
            channel.close()
        for _, process in workers:
            process.join(timeout=5)
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
            if process.is_alive():
                process.kill()
                process.join()
        require(all(p.exitcode == 0 for _, p in workers), "unclean worker shutdown")


def dispatch(workers, pairs, additions, workshop=None):
    """Only the public canvas, examples, known recipes and assigned pairs cross the pipe."""
    public = dict(add=additions)
    if workshop is not None:
        public.update(canvas=workshop.canvas, examples=workshop.examples)
    sent = received = 0
    for i, (channel, _) in enumerate(workers):
        raw = encode(dict(public, pairs=pairs[i :: ledger.CITIES]))
        channel.send_bytes(raw)
        sent += len(raw)
    hits = []
    for i, (channel, _) in enumerate(workers):
        reply = _receive(channel)
        received += len(reply)
        hits.extend((j * ledger.CITIES + i, tuple(ids)) for j, ids in json.loads(reply))
    return hits, sent, received


def run(workers, ws, judge, seed, arm):
    """Maintain the legacy city order for ledger and the global slot order for frontier."""
    require(arm in ("ledger", "frontier") and len(workers) == ledger.CITIES)
    books, initial = ledger._original(ws, judge, seed, 1, [])
    require(len(initial) == ledger.CITIES and all(len(batch) == ledger.BUDGET for batch in initial))
    counts, sizes = [len(books)], [ledger.CITIES * ledger.BUDGET]
    sent = received = 0
    library, lengths = loom.replay(books, primitives=ws.primitives)
    owners = {tool["id"]: tool["society"] for tool in books}
    tried = set().union(*initial)
    queue = quick_relay.Frontier(tried) if arm == "frontier" else None
    waves = 4 if queue else 1
    additions = library
    for turn in range((ledger.GENERATIONS - 1) * waves):
        if len(books) >= 32:
            break
        generation = 2 + turn // waves
        if queue:
            for key in additions:
                queue.add(key, lengths[key])
            pairs = queue.batch()
        else:
            pairs = ledger.schedule(lengths, tried, sizes[0], stream(seed, "ledger:batch", generation))
            tried.update(pairs)
        if not pairs:
            break
        hits, outgoing, incoming = dispatch(workers, pairs, additions, ws if turn == 0 else None)
        sent += outgoing
        received += incoming
        if queue:
            hits.sort()
        additions = {}
        for slot, matches in hits:
            left, right = pairs[slot]
            order = loom.compose(library[left], library[right])
            key = judge.review(loom.Trial(left, right, order, matches))
            if key is None or key in library or key in additions:
                continue
            city = slot % ledger.CITIES + 1
            lengths[key] = lengths[left] + lengths[right]
            owners[key] = city
            additions[key] = order
            books.append(
                dict(
                    id=key,
                    left=left,
                    right=right,
                    steps=lengths[key],
                    society=city,
                    generation=generation,
                    cycle=1 + turn % waves,
                    cross=any(owners.get(p, city) != city for p in (left, right)),
                )
            )
        library.update(additions)
        sizes.append(len(pairs))
        counts.append(len(books))
    loom.replay(books, judge)
    return books, counts, sizes, sent, received
