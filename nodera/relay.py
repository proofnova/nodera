"""Compare cross-society review every round with the two previously published policies."""

import csv
import hashlib
import io
from concurrent.futures import ProcessPoolExecutor
from itertools import cycle, islice
from pathlib import Path
from tempfile import TemporaryDirectory

from . import academy, ledger, loom, research
from .academy import require
from .core import stream

PROTOCOL = "f495b636226b1e8517f739084401d5fb988d54ee"
COHORTS = (("layered", 60001), ("layered", 70001), ("mixed", 80001), ("mixed", 90001))
SWITCHES = {
    "relay": (True, True),
    "shared": (True, False),
    "reserved": (False, True),
    "private": (False, False),
}
CONTROLS = ("original", "ledger")
ARMS = (*SWITCHES, *CONTROLS)
PRIMARY = ("relay", *CONTROLS)
CITIES, BUDGET, GENERATIONS = 4, 96, 12
SLOTS = BUDGET // loom.ROUNDS
TOTAL = GENERATIONS * BUDGET * CITIES
SIZE = 64
TESTS = len(COHORTS) * len(CONTROLS)
HEADER = ["family", "seed", "arm", "wait", "repeats", *(f"g{g}" for g in range(1, GENERATIONS + 1))]


def _mixed(seed, primitives):
    """Build all targets privately. Only the examiner receives the answer permutations."""
    rng = stream(seed, "relay:mixed", 0)
    previous, earlier = list(primitives.values()), []
    known = {tuple(range(loom.CELLS)), *previous}
    targets = []
    for depth in range(loom.DEPTH):
        if depth == 0:
            pairs = [(a, b) for a in previous for b in previous]
        else:
            pairs = [p for a in previous for b in earlier for p in ((a, b), (b, a))]
        rng.shuffle(pairs)
        layer = []
        for a, b in pairs:
            order = loom.compose(a, b)
            if order not in known:
                known.add(order)
                layer.append(order)
                if len(layer) == len(primitives):
                    break
        require(len(layer) == len(primitives), "insufficient new mixed targets")
        targets.extend(layer)
        earlier.extend(previous)
        previous = layer
    rng.shuffle(targets)
    return {f"t{i}": order for i, order in enumerate(targets, 1)}


def world(family, seed):
    require(family in ("layered", "mixed"), "unknown task family")
    require(type(seed) is int and abs(seed) < 2**53, "invalid seed")
    ws, examiner, _ = loom.world(seed)
    if family == "layered":
        return ws, examiner
    targets = _mixed(seed, ws.primitives)
    examples = {key: loom.apply(order, ws.canvas) for key, order in targets.items()}
    return loom.Workshop(ws.canvas, examples), loom.Examiner(seed, targets)


def _classes(pairs, seen):
    buckets = [[], [], [], []]
    for same, group in enumerate(pairs):
        for p in group:
            buckets[2 * (p in seen) + same].append(p)
    return buckets


def _choices(buckets, rng, n):
    # At most n slots in the round. A uniform prefix suffices even if every other
    # city reserves a choice. Avoid shuffling thousands of irrelevant tail entries.
    for start in (0, 2):
        a, b = buckets[start : start + 2]
        a, b = rng.sample(a, min(n, len(a))), rng.sample(b, min(n, len(b)))
        for i in range(max(len(a), len(b))):
            if i < len(a):
                yield a[i]
            if i < len(b):
                yield b[i]


def schedule(lengths, logs, public, shared, reserve, seed, turn):
    """Schedule one simultaneous round with no access to workshop examples or answers."""
    lists = ([], [])
    for a, na in lengths.items():
        for b, nb in lengths.items():
            if na + nb <= loom.MAX_STEPS:
                lists[na != nb].append((a, b))
    available = sum(map(len, lists))
    require(available and len(logs) == CITIES, "empty or incomplete workshop")
    common = _classes(lists, set().union(*logs, public)) if shared else None
    n = min(available, CITIES * SLOTS if reserve else SLOTS)
    queues = []
    for i, previous in enumerate(logs):
        groups = common if shared else _classes(lists, previous | public)
        rng = stream(seed, f"relay:city:{i}", turn)
        queues.append(list(islice(_choices(groups, rng, n), n)))
    assignments = [[] for _ in logs]
    if not reserve:
        return [list(islice(cycle(q), SLOTS)) for q in queues]
    # Each cycle here is a full traversal of all legal pairs. For small catalogues
    # prefer pairs the requesting city has not yet taken in this round.
    taken = set()
    pointers = [0] * CITIES
    for slot in range(SLOTS * CITIES):
        city = slot % CITIES
        if len(taken) == available:
            taken.clear()
            pointers = [0] * CITIES
            for j, q in enumerate(queues):
                own = set(assignments[j])
                q.sort(key=own.__contains__)
        q = queues[city]
        while q[pointers[city]] in taken:
            pointers[city] += 1
        pair = q[pointers[city]]
        pointers[city] += 1
        taken.add(pair)
        assignments[city].append(pair)
    return assignments


def _rounds(ws, judge, seed, g, books, logs, shared, reserve):
    library, lengths = loom.replay(books, primitives=ws.primitives)
    owners = {t["id"]: t["society"] for t in books}
    public = {(t["left"], t["right"]) for t in books}
    for wave in range(loom.ROUNDS):
        batches = schedule(lengths, logs, public, shared, reserve, seed, (g - 1) * loom.ROUNDS + wave)
        pending = {}
        for city, batch in enumerate(batches, 1):
            require(len(batch) == SLOTS, "round budget changed")
            logs[city - 1].update(batch)
            for left, right in batch:
                trial = ws.imagine(left, right, library)
                key = judge.review(trial)
                if key is not None and key not in library:
                    pending.setdefault(key, (city, trial))
        for key, (city, trial) in pending.items():
            left, right = trial.left, trial.right
            public.add((left, right))
            lengths[key] = lengths[left] + lengths[right]
            library[key] = trial.order
            owners[key] = city
            books.append(
                dict(
                    id=key,
                    left=left,
                    right=right,
                    steps=lengths[key],
                    society=city,
                    generation=g,
                    cycle=wave + 1,
                    cross=any(owners.get(k, city) != city for k in (left, right)),
                )
            )


def _wait(solved):
    return next((i for i, n in enumerate(solved) if n >= 32), GENERATIONS)


def simulate(family, seed, primary_only=False):
    ws, judge = world(family, seed)
    # The first 384 proposals are identical. Compute them once and fork the state.
    common, initial = ledger._original(ws, judge, seed, 1, [])
    require(len(initial) == CITIES and all(len(batch) == BUDGET for batch in initial))
    row = {"seed": seed}
    for arm in PRIMARY if primary_only else ARMS:
        books = common.copy()
        logs = list(map(set, initial))
        solved = [len(books)]
        for g in range(2, GENERATIONS + 1):
            if arm in SWITCHES:
                _rounds(ws, judge, seed, g, books, logs, *SWITCHES[arm])
            else:
                if arm == "original":
                    books, attempts = ledger._original(ws, judge, seed, g, books)
                else:
                    books, attempts = ledger._scheduled(ws, judge, seed, g, books, logs, True)
                for seen, batch in zip(logs, attempts, strict=True):
                    require(len(batch) == BUDGET)
                    seen.update(batch)
            solved.append(len(books))
        loom.replay(books, judge)
        row[arm] = dict(solved=solved, wait=_wait(solved), repeats=TOTAL - len(set().union(*logs)))
    return row


def summarize(family, start, observations):
    require(
        (family, start) in COHORTS and [r["seed"] for r in observations] == list(range(start, start + SIZE))
    )
    for r in observations:
        require(len({r[a]["solved"][0] for a in ARMS}) == 1, "divergent first generation")
        for arm in ARMS:
            record = r[arm]
            solved = record["solved"]
            require(
                len(solved) == GENERATIONS and 0 <= solved[0] <= solved[-1] <= 64 and sorted(solved) == solved
            )
            require(record["wait"] == _wait(solved) and 0 <= record["repeats"] <= TOTAL - solved[-1])
    comparisons = {
        a: research.paired(
            [(r[a]["wait"], r["relay"]["wait"]) for r in observations], "lower", comparisons=TESTS
        )
        for a in CONTROLS
    }
    arms = {}
    for a in ARMS:
        items = [r[a] for r in observations]
        arms[a] = dict(
            mean_wait=sum(o["wait"] for o in items) / SIZE,
            misses=sum(o["wait"] == GENERATIONS for o in items),
            mean_final_solved=sum(o["solved"][-1] for o in items) / SIZE,
            mean_repeats=sum(o["repeats"] for o in items) / SIZE,
        )
    effects = {}
    for name, low, high in (
        ("share_without_reservations", "private", "shared"),
        ("share_with_reservations", "reserved", "relay"),
        ("reserve_with_private_memory", "private", "reserved"),
        ("reserve_with_shared_memory", "shared", "relay"),
    ):
        effects[name] = dict(
            mean_wait_saved=arms[low]["mean_wait"] - arms[high]["mean_wait"],
            mean_repeats_avoided=arms[low]["mean_repeats"] - arms[high]["mean_repeats"],
        )
    return dict(
        family=family,
        first_seed=start,
        criterion_met=all(c["result"] == "supports" for c in comparisons.values()),
        comparisons=comparisons,
        arms=arms,
        effects=effects,
        observations=observations,
    )


def _report(cohorts):
    require(tuple((c["family"], c["first_seed"]) for c in cohorts) == COHORTS)
    return dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        criterion_met=all(c["criterion_met"] for c in cohorts),
        threshold=0.05 / TESTS,
        cohorts=cohorts,
    )


def study(jobs):
    require(type(jobs) is int and 1 <= jobs <= 16, "expected 1..16 workers")
    cohorts = []
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for family, start in COHORTS:
            observations = list(pool.map(simulate, [family] * SIZE, range(start, start + SIZE)))
            cohorts.append(summarize(family, start, observations))
    return _report(cohorts)


def _table(report, arms=ARMS):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(HEADER)
    for cohort in report["cohorts"]:
        for row in cohort["observations"]:
            for arm in arms:
                d = row[arm]
                writer.writerow([cohort["family"], row["seed"], arm, d["wait"], d["repeats"], *d["solved"]])
    return out.getvalue().encode("ascii")


def summary(report):
    cohorts = [{k: v for k, v in c.items() if k != "observations"} for c in report["cohorts"]]
    return dict(_report(cohorts), trials_sha256=hashlib.sha256(_table(report)).hexdigest())


def read_trials(directory, cohorts, size, arms):
    directory = Path(directory)
    path = directory / "trials.csv"
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= 512 * 1024, "expected trials.csv"
    )
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    reader = csv.reader(io.StringIO(raw.decode("ascii")), strict=True)
    require(next(reader, None) == HEADER, "invalid trial header")
    batches = []
    for family, start in cohorts:
        observations = []
        for seed in range(start, start + size):
            row = {"seed": seed}
            for arm in arms:
                fields = next(reader, [])
                require(
                    len(fields) == len(HEADER) and fields[:3] == [family, str(seed), arm],
                    "missing or unordered trial",
                )
                require(all(n.isdecimal() and len(n) <= 4 for n in fields[3:]), "invalid trial value")
                wait, repeats, *solved = map(int, fields[3:])
                row[arm] = dict(wait=wait, repeats=repeats, solved=solved)
            observations.append(row)
        batches.append((family, start, observations))
    require(next(reader, None) is None, "surplus trial")
    return raw, batches


def load(directory):
    """Recalculate the prespecified comparisons from all 1,536 trajectories, without simulating."""
    directory = Path(directory)
    raw, batches = read_trials(directory, COHORTS, SIZE, ARMS)
    report = _report([summarize(*batch) for batch in batches])
    require(_table(report) == raw, "noncanonical trial records")
    require(
        research.digest(summary(report)) == research.digest(academy.read(directory / "summary.json")),
        "study summary or trial data changed",
    )
    return report


def publish(report, directory):
    directory = Path(directory)
    require(not directory.exists() and not directory.is_symlink(), "choose a new study directory")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as temp:
        folder = Path(temp) / "verified"
        folder.mkdir()
        (folder / "trials.csv").write_bytes(_table(report))
        academy.save(folder / "summary.json", summary(report))
        require(research.digest(load(folder)) == research.digest(report), "inconsistent evidence")
        folder.rename(directory)


def run(jobs, out=None, check=None):
    require((out is None) != (check is None))
    if out is not None:
        require(not Path(out).exists(), "choose a new study directory")
    expected = load(check) if check is not None else None
    report = study(jobs)
    if expected is not None:
        require(
            research.digest(expected) == research.digest(report), "recorded trials differ from the replay"
        )
    else:
        publish(report, out)
    return summary(report)
