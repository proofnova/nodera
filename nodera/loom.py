"""A finite, non-executable language for cooperative invention on 8 x 8 mosaics.

A program rearranges source cells. A candidate is one composition of two
already certified rearrangements. No candidate has access to the teacher's
construction tree, test canvases, complexity labels, future rounds or files.
"""

from collections import defaultdict
from dataclasses import dataclass
from operator import itemgetter

from .core import stream

SIZE = 8
CELLS = SIZE**2
MAX_STEPS = 65536
DEPTH = 8
ROUNDS = 4
ARMS = ("shared", "isolated", "reset")


def _geometry(f):
    positions = tuple(8 * y + x for y, x in (f(*divmod(i, 8)) for i in range(CELLS)))
    if sorted(positions) != list(range(CELLS)):
        raise ValueError("a brush must preserve every tile")
    return positions


# Specify the source position for each destination. These are the only built-ins.
BRUSHES = (
    ("오른쪽 회전", _geometry(lambda y, x: (7 - x, y))),
    ("좌우 반사", _geometry(lambda y, x: (y, 7 - x))),
    ("행 기울이기", _geometry(lambda y, x: (y, (x + y) % 8))),
    ("열 물결", _geometry(lambda y, x: ((y + (0, 1, 2, 1, 0, -1, -2, -1)[x]) % 8, x))),
    ("홀수 행 뒤집기", _geometry(lambda y, x: (y, 7 - x if y % 2 else x))),
    ("네 조각 회전", _geometry(lambda y, x: (y // 4 * 4 + 3 - x % 4, x // 4 * 4 + y % 4))),
    ("열 엮기", _geometry(lambda y, x: (y, x // 2 + x % 2 * 4))),
    ("가운데 열 이동", _geometry(lambda y, x: ((y + 3) % 8 if 2 <= x < 6 else y, x))),
)
PRIMITIVES = {f"p{i}": order for i, (_, order) in enumerate(BRUSHES, 1)}


def apply(order, canvas):
    """Render in constant space even when an invention expands into thousands of actions."""
    return "".join(itemgetter(*order)(canvas))


def compose(first, second):
    return itemgetter(*second)(first)


def brushes(tapestry):
    """An inherited work governs the sideways motion of its own row."""
    if tapestry is None:
        return BRUSHES
    if not isinstance(tapestry, str) or len(tapestry) != CELLS or set(tapestry) - set("0123"):
        raise ValueError("expected an 8 x 8 tapestry of four symbols")
    offsets = []
    for i in range(0, CELLS, SIZE):
        row = tapestry[i : i + SIZE]
        changes = sum(left != right for left, right in zip(row, row[1:]))
        offsets.append(min(changes + 1, SIZE - 1))
    return (*BRUSHES[:-1], ("작품 행 이동", _geometry(lambda y, x: (y, (x + offsets[y]) % SIZE))))


def _curriculum(rng, primitives):
    # Build a fixed collection before anyone acts. Neither answer trees nor
    # original depths are returned. A different but equivalent recipe also wins.
    last = list(primitives.values())
    known = {tuple(range(CELLS)), *last}
    targets = []
    for _ in range(DEPTH):
        pairs = [(a, b) for a in last for b in last]
        rng.shuffle(pairs)
        layer = []
        for a, b in pairs:
            order = compose(a, b)
            if order not in known:
                known.add(order)
                layer.append(order)
                if len(layer) == len(BRUSHES):
                    break
        if len(layer) != len(BRUSHES):
            raise ValueError("insufficient distinct mosaic targets")
        targets.extend(layer)
        last = layer
    rng.shuffle(targets)
    return {f"t{i}": order for i, order in enumerate(targets, 1)}


@dataclass(frozen=True)
class Trial:
    left: str
    right: str
    order: tuple
    matches: tuple


class Workshop:
    """Public training examples only. A candidate's observations are sealed before review."""

    def __init__(self, canvas, examples, primitives=None):
        self.primitives = primitives or PRIMITIVES
        self.canvas = canvas
        index = defaultdict(list)
        for key, pixels in examples.items():
            index[pixels].append(key)
        self.examples = {pixels: tuple(ids) for pixels, ids in index.items()}

    def imagine(self, left, right, library):
        order = compose(library[left], library[right])
        return Trial(left, right, order, self.examples.get(apply(order, self.canvas), ()))


class Examiner:
    """Three fresh four-colour boards give every position a unique joint signature."""

    def __init__(self, seed, targets, primitives=None):
        self.primitives = primitives or PRIMITIVES
        labels = list(range(CELLS))
        stream(seed, "loom:exam", 0).shuffle(labels)
        self.boards = tuple("".join(str(i // d % 4) for i in labels) for d in (1, 4, 16))
        self.answers = {key: self._render(order) for key, order in targets.items()}

    def _render(self, order):
        return tuple(apply(order, board) for board in self.boards)

    def review(self, proposal):
        if not proposal.matches:
            return None
        result = self._render(proposal.order)
        return next((key for key in proposal.matches if self.answers.get(key) == result), None)


def world(seed, tapestry=None):
    primitives = {f"p{i}": order for i, (_, order) in enumerate(brushes(tapestry), 1)}
    targets = _curriculum(stream(seed, "loom:briefs", 0), primitives)
    # A woven pattern deliberately admits plausible false positives.
    palette = list("0123")
    stream(seed, "loom:palette", 0).shuffle(palette)
    canvas = "".join(palette[(y + x // 2) % 4] for y in range(8) for x in range(8))
    display = "".join(
        palette[(x // 2 + y // 2 + int(x == y) + int(x + y == 7)) % 4] for y in range(8) for x in range(8)
    )
    if tapestry is not None:
        canvas = display = tapestry
    examples = {key: apply(order, canvas) for key, order in targets.items()}
    return Workshop(canvas, examples, primitives), Examiner(seed, targets, primitives), display


def replay(tools, examiner=None, *, primitives=None):
    """Compile a public catalogue in dependency order, rejecting cycles and fake qualifications."""
    library = (examiner.primitives if examiner is not None else primitives or PRIMITIVES).copy()
    lengths = dict.fromkeys(library, 1)
    for tool in tools:
        key, left, right = tool["id"], tool["left"], tool["right"]
        if key in library or left not in library or right not in library:
            raise ValueError("invalid tool dependency")
        steps = lengths[left] + lengths[right]
        if steps != tool["steps"] or steps > MAX_STEPS:
            raise ValueError("invalid expanded recipe length")
        order = compose(library[left], library[right])
        if examiner is not None and examiner.review(Trial(left, right, order, (key,))) != key:
            raise ValueError("unverified tool in archive")
        library[key], lengths[key] = order, steps
    return library, lengths


class Dreamers:
    """Two proposal policies. One starts a pattern, another proposes how to finish it."""

    def __init__(self, seed, generation, city):
        self.starter = stream(seed, f"loom:starter:{city}", generation)
        self.partner = stream(seed, f"loom:partner:{city}", generation)
        self.tried = set()
        self.wins = []

    def propose(self, lengths, count):
        # Each cycle only sees the previous cycle's certificates. Successful
        # experiments bias future starts. Agents never see a target's depth.
        keys = list(lengths)
        bands = defaultdict(list)
        for key in keys:
            bands[lengths[key].bit_length()].append(key)
        repeatable = [k for k in keys if lengths[k] < MAX_STEPS]
        fallback = None
        for _ in range(count):
            for _ in range(12):
                left = self.starter.choice(self.wins if self.wins and self.starter.random() < 0.5 else keys)
                peers = bands[lengths[left].bit_length()] if self.partner.random() < 0.8 else keys
                right = self.partner.choice(peers)
                if (left, right) not in self.tried and lengths[left] + lengths[right] <= MAX_STEPS:
                    break
            else:
                # At very large budgets exhaust distinct compositions before replication.
                if fallback is None:
                    fallback = [(a, b) for a in keys for b in keys if lengths[a] + lengths[b] <= MAX_STEPS]
                    self.starter.shuffle(fallback)
                while fallback and fallback[-1] in self.tried:
                    fallback.pop()
                if fallback:
                    left, right = fallback.pop()
                else:
                    # Independent repeated trials after all distinct pairs have been used.
                    left, right = self.starter.choice(repeatable), self.partner.choice(list(PRIMITIVES))
            self.tried.add((left, right))
            yield left, right


def invent(workshop, examiner, seed, generation, city, budget, archive):
    """One society runs four collaboration cycles, starting without private experience."""
    library, lengths = replay(archive, primitives=workshop.primitives)
    owners = {t["id"]: t["society"] for t in archive}
    team = Dreamers(seed, generation, city)
    accepted = []
    rejected = 0
    for cycle in range(ROUNDS):
        count = (cycle + 1) * budget // ROUNDS - cycle * budget // ROUNDS
        proposals = [workshop.imagine(a, b, library) for a, b in team.propose(lengths, count)]
        for trial in proposals:
            if not trial.matches:
                continue
            key = examiner.review(trial)
            if key is None:
                rejected += 1
                continue
            if key in library:
                continue
            left, right = trial.left, trial.right
            lengths[key] = lengths[left] + lengths[right]
            library[key] = trial.order
            owners[key] = city
            accepted.append(
                dict(
                    id=key,
                    left=left,
                    right=right,
                    steps=lengths[key],
                    society=city,
                    generation=generation,
                    cycle=cycle + 1,
                    cross=any(owners.get(parent, city) != city for parent in (left, right)),
                )
            )
            team.wins.append(key)
    return accepted, rejected, len(team.tried)


def catalogue(pools):
    """Count equivalent tools once, retaining the earliest certified derivation.

    Same-generation replicas never transmit information between workshops.
    Only this reporting step substitutes equivalent parents. Only the sharing
    arm can read this catalogue when the next generation starts.
    """
    first = {}

    def rank(item):
        return item["generation"], item["cycle"], item["society"]

    for pool in pools:
        for tool in pool:
            if tool["id"] not in first or rank(tool) < rank(first[tool["id"]]):
                first[tool["id"]] = tool
    sizes = dict.fromkeys(PRIMITIVES, 1)
    output = []
    for tool in sorted(first.values(), key=rank):
        steps = sizes[tool["left"]] + sizes[tool["right"]]
        sizes[tool["id"]] = steps
        output.append(dict(tool, steps=steps))
    return output


def advance(workshop, examiner, config, generation, state, check=None):
    """All three arms share the tasks, initial conditions and per-city random streams."""
    next_state = {}
    row = {"generation": generation}
    n = config["societies"]
    for arm in ARMS:
        start = state.get(arm, [])
        if arm == "shared":
            pools = [start] * n
        elif arm == "isolated" and start:
            pools = start
        else:
            pools = [[] for _ in range(n)]
        before = {t["id"] for pool in pools for t in pool}
        results = []
        rejected = distinct = 0
        for city, pool in enumerate(pools, 1):
            if check:
                check()
            new, failed, unique = invent(
                workshop, examiner, config["seed"], generation, city, config["budget"], pool
            )
            results.append(new)
            rejected += failed
            distinct += unique
        closed = [pool + batch for pool, batch in zip(pools, results, strict=True)]
        canonical = catalogue(closed)
        added = [tool for tool in canonical if tool["id"] not in before]
        if arm == "shared":
            replay(canonical, examiner)
            next_state[arm] = canonical
        elif arm == "isolated":
            next_state[arm] = closed
        row[arm] = dict(
            solved=len(canonical),
            new=len(added),
            longest=max((t["steps"] for t in canonical), default=0),
            probes=n * config["budget"],
            distinct=distinct,
            cross=sum(t["cross"] for t in added),
            rejected=rejected,
        )
    return next_state, row
