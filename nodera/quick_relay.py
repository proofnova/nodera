"""A shared work queue for mosaic proposals. Only the examiner sees hidden boards."""

from collections import deque

from . import ledger, loom
from .academy import require

_PADDING = bytes(256 - loom.CELLS)


class Frontier:
    """Register each legal ordered pair at the arrival of its later operand."""

    def __init__(self, attempted):
        self.attempted = attempted
        self.lengths = {}
        self.same = deque()
        self.mixed = deque()

    def add(self, key, length):
        require(key not in self.lengths)
        for other, size in self.lengths.items():
            if length + size <= loom.MAX_STEPS:
                queue = self.same if length == size else self.mixed
                if (key, other) not in self.attempted:
                    queue.append((key, other))
                if (other, key) not in self.attempted:
                    queue.append((other, key))
        if 2 * length <= loom.MAX_STEPS and (key, key) not in self.attempted:
            self.same.append((key, key))
        self.lengths[key] = length

    def batch(self):
        pairs = []
        while len(pairs) < 96 and (self.same or self.mixed):
            if self.same:
                pairs.append(self.same.popleft())
            if self.mixed and len(pairs) < 96:
                pairs.append(self.mixed.popleft())
        return pairs


class Renderer:
    """For each destination i, read the public canvas at left[right[i]]."""

    def __init__(self, ws):
        self.canvas = ws.canvas
        self.examples = {pixels.encode("ascii"): ids for pixels, ids in ws.examples.items()}
        self.images = {}
        self.indices = {}

    def add(self, key, order):
        self.indices[key] = bytes(order)
        self.images[key] = loom.apply(order, self.canvas).encode("ascii") + _PADDING

    def matches(self, left, right):
        pixels = self.indices[right].translate(self.images[left])
        return self.examples.get(pixels, ())


def run(ws, judge, seed, *, reference=False):
    """Share new certificates at wave boundaries. Reference mode uses the ordinary public renderer."""
    books, initial = ledger._original(ws, judge, seed, 1, [])
    require(len(initial) == 4 and all(len(batch) == 96 for batch in initial))
    counts, sizes = [len(books)], [384]
    if counts[0] >= 32:
        return books, counts, sizes
    library, lengths = loom.replay(books, primitives=ws.primitives)
    owners = {tool["id"]: tool["society"] for tool in books}
    queue = Frontier(set().union(*initial))
    renderer = None if reference else Renderer(ws)
    for key, order in library.items():
        queue.add(key, lengths[key])
        if renderer:
            renderer.add(key, order)
    for turn in range(44):
        pairs = queue.batch()
        if not pairs:
            break
        pending = {}
        for slot, (left, right) in enumerate(pairs):
            if renderer:
                matches = renderer.matches(left, right)
                if not matches:
                    continue
                order = loom.compose(library[left], library[right])
                proposal = loom.Trial(left, right, order, matches)
            else:
                proposal = ws.imagine(left, right, library)
            key = judge.review(proposal)
            if key is not None and key not in library:
                pending.setdefault(key, (slot % 4 + 1, proposal))
        for key, (city, trial) in pending.items():
            left, right = trial.left, trial.right
            lengths[key] = lengths[left] + lengths[right]
            owners[key] = city
            library[key] = trial.order
            books.append(
                dict(
                    id=key,
                    left=left,
                    right=right,
                    steps=lengths[key],
                    society=city,
                    generation=2 + turn // 4,
                    cycle=1 + turn % 4,
                    cross=any(owners.get(p, city) != city for p in (left, right)),
                )
            )
        sizes.append(len(pairs))
        counts.append(len(books))
        if len(books) >= 32 or turn == 43:
            break
        for key in pending:
            queue.add(key, lengths[key])
            if renderer:
                renderer.add(key, library[key])
    return books, counts, sizes
