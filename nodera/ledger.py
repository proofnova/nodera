"""Share failed attempts as well as certified techniques. Compare two schedules with the original policy."""

from concurrent.futures import ProcessPoolExecutor
from itertools import cycle, islice

from . import academy, loom, research
from .academy import require
from .core import stream

PROTOCOL = "6b3006197d5fa9983ff9d93b8cb3b0ab36b159ab"
ARMS = ("coordinated", "private_logs", "original")
CITIES = 4
BUDGET = 96
GENERATIONS = 12


class _Log:
    """Collect attempts at the public workshop boundary. No answer or teacher access."""

    def __init__(self, workshop):
        self.primitives = workshop.primitives
        self.imagine_at = workshop.imagine
        self.attempts = [[] for _ in range(CITIES)]
        self.city = 0

    def imagine(self, a, b, library):
        self.attempts[self.city].append((a, b))
        return self.imagine_at(a, b, library)


def _original(ws, judge, seed, g, books):
    log = _Log(ws)
    archive = []
    for city in range(CITIES):
        log.city = city
        found, _, _ = loom.invent(log, judge, seed, g, city + 1, BUDGET, books)
        archive.append(found)
    return loom.catalogue([books, *archive]), log.attempts


def schedule(lengths, tried, count, rng):
    """Rank known pairs by prior attempts, then by size. Use no task, example or reviewer information."""
    buckets = [[] for _ in range(6)]
    for a, na in lengths.items():
        for b, nb in lengths.items():
            if na + nb > loom.MAX_STEPS:
                continue
            band = 0 if na == nb else 1 if na.bit_length() == nb.bit_length() else 2
            buckets[band + 3 * ((a, b) in tried)].append((a, b))
    ordered = []
    for bucket in buckets:
        rng.shuffle(bucket)
        ordered.extend(bucket)
        if len(ordered) >= count:
            return ordered[:count]
    return list(islice(cycle(ordered), count))


def _scheduled(ws, judge, seed, g, books, logs, joint):
    library, lengths = loom.replay(books, primitives=ws.primitives)
    owners = {t["id"]: t["society"] for t in books}
    if joint:
        batch = schedule(lengths, set().union(*logs), CITIES * BUDGET, stream(seed, "ledger:batch", g))
        attempts = [batch[i::CITIES] for i in range(CITIES)]
    else:
        attempts = [
            schedule(lengths, s, BUDGET, stream(seed, f"ledger:independent:{i}", g))
            for i, s in enumerate(logs)
        ]
    archive = books.copy()
    known = set(library)
    for city, pairs in enumerate(attempts, 1):
        for left, right in pairs:
            proposal = ws.imagine(left, right, library)
            key = judge.review(proposal)
            if key is None or key in known:
                continue
            known.add(key)
            archive.append(
                dict(
                    id=key,
                    left=left,
                    right=right,
                    steps=lengths[left] + lengths[right],
                    society=city,
                    generation=g,
                    cycle=1,
                    cross=any(owners.get(p, city) != city for p in (left, right)),
                )
            )
    return archive, attempts


def simulate(seed, *, export=False):
    require(type(seed) is int and abs(seed) < 2**53, "invalid ledger seed")
    ws, judge, _ = loom.world(seed)
    result = {"seed": seed}
    for arm in ARMS:
        logs = [set() for _ in range(CITIES)]
        books = []
        solved = []
        for g in range(1, GENERATIONS + 1):
            if g == 1 or arm == "original":
                books, attempts = _original(ws, judge, seed, g, books)
            else:
                books, attempts = _scheduled(ws, judge, seed, g, books, logs, arm == "coordinated")
            for prior, batch in zip(logs, attempts, strict=True):
                require(len(batch) == BUDGET, "proposal budget mismatch")
                prior.update(batch)
            solved.append(len(books))
        loom.replay(books, judge)
        first = next((g for g, n in enumerate(solved, 1) if n >= 32), None)
        seen = set().union(*logs)
        result[arm] = dict(
            first_hit=first,
            wait=GENERATIONS if first is None else first - 1,
            solved=solved,
            repeats=GENERATIONS * CITIES * BUDGET - len(seen),
        )
        if arm == "coordinated" and export:
            result["tools"] = books
            result["attempts"] = sorted([a, b] for a, b in seen)
    require(len({result[a]["solved"][0] for a in ARMS}) == 1, "unmatched first generation")
    return result


def heritage(path):
    record = academy.read(path)
    require(type(record) is dict and "seed" in record, "expected a single ledger")
    expected = simulate(record["seed"], export=True)
    require(research.digest(expected) == research.digest(record), "ledger did not reproduce")
    return dict(
        seed=expected["seed"],
        tapestry=None,
        tools=[{k: t[k] for k in ("id", "left", "right", "steps")} for t in expected["tools"]],
    )


def summarize(start, rows):
    require([r["seed"] for r in rows] == list(range(start, start + 64)))
    comparisons = {}
    for control in ARMS[1:]:
        stats = research.paired(
            [(r[control]["wait"], r["coordinated"]["wait"]) for r in rows], "lower", comparisons=4
        )
        # Four comparisons, one predeclared family.
        stats["passes"] = stats["result"] == "supports"
        comparisons[control] = stats
    return dict(
        first_seed=start,
        comparisons=comparisons,
        arms={
            a: dict(
                mean_wait=sum(r[a]["wait"] for r in rows) / len(rows),
                misses=sum(r[a]["first_hit"] is None for r in rows),
                mean_repeats=sum(r[a]["repeats"] for r in rows) / len(rows),
                mean_final_solved=sum(r[a]["solved"][-1] for r in rows) / len(rows),
            )
            for a in ARMS
        },
        observations=rows,
    )


def study(jobs):
    require(type(jobs) is int and 1 <= jobs <= 16, "expected 1..16 workers")
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        cohorts = [
            summarize(start, list(pool.map(simulate, range(start, start + 64)))) for start in (40001, 50001)
        ]
    return dict(
        protocol_commit=PROTOCOL,
        criterion_met=all(r["passes"] for c in cohorts for r in c["comparisons"].values()),
        cohorts=cohorts,
    )
