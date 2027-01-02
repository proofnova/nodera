"""Defer new certificates until up to four groups of candidates have been processed."""

from . import ledger, loom, quick_relay, worker_pool
from .academy import require


def take(queue):
    pairs = []
    for _ in range(4):
        group = queue.batch()
        pairs.extend(group)
        if len(group) < 96:
            break
    return pairs


def run(workers, ws, judge, seed, arm):
    """With no workers use the original Workshop for every proposal, including misses."""
    require(arm == "batched" and (workers is None or len(workers) == ledger.CITIES))
    books, initial = ledger._original(ws, judge, seed, 1, [])
    require(len(initial) == ledger.CITIES and all(len(batch) == ledger.BUDGET for batch in initial))
    counts, sizes = [len(books)], [ledger.CITIES * ledger.BUDGET]
    sent = received = 0
    library, lengths = loom.replay(books, primitives=ws.primitives)
    owners = {tool["id"]: tool["society"] for tool in books}
    queue = quick_relay.Frontier(set().union(*initial))
    additions = library
    for generation in range(2, ledger.GENERATIONS + 1):
        if len(books) >= 32:
            break
        for key in additions:
            queue.add(key, lengths[key])
        pairs = take(queue)
        if not pairs:
            break
        if workers is None:
            candidates = (
                (slot, ws.imagine(left, right, library)) for slot, (left, right) in enumerate(pairs)
            )
        else:
            hits, outgoing, incoming = worker_pool.dispatch(
                workers, pairs, additions, ws if generation == 2 else None
            )
            sent += outgoing
            received += incoming
            candidates = (
                (slot, loom.Trial(left, right, loom.compose(library[left], library[right]), matches))
                for slot, matches in sorted(hits)
                for left, right in [pairs[slot]]
            )
        additions = {}
        for slot, proposal in candidates:
            key = judge.review(proposal)
            if key is None or key in library or key in additions:
                continue
            left, right = proposal.left, proposal.right
            city = slot % ledger.CITIES + 1
            lengths[key] = lengths[left] + lengths[right]
            owners[key] = city
            additions[key] = proposal.order
            books.append(
                dict(
                    id=key,
                    left=left,
                    right=right,
                    steps=lengths[key],
                    society=city,
                    generation=generation,
                    cycle=1,
                    cross=any(owners.get(p, city) != city for p in (left, right)),
                )
            )
        library.update(additions)
        sizes.append(len(pairs))
        counts.append(len(books))
    loom.replay(books, judge)
    return books, counts, sizes, sent, received
