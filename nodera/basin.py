"""Cooperative rain collection on a synthetic 8×8 basin.

Each village has the same proposal budget. Proposal agents use past public
designs and imagined rain. Separate reviewers test the chosen layout before
the season arrives. Water is a conserved integer quantity, never a reward.
"""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import loom, water_audit
from .batch import _read
from .core import stream

ARMS = ("commons", "local", "independent", "fresh")
DEFAULT = dict(reserve=8, minimum=60, priority=0, withhold=[], sharing=True)
CAPACITY = 24
COLLECTORS = tuple(y * 8 + x for y in range(8) for x in range(3))
IDENTITY = tuple(range(64))
DEPTH = 16
MEMORY = 4


def _check(ok, message="invalid commons configuration"):
    if not ok:
        raise ValueError(message)


def _int(value, low, high):
    return type(value) is int and low <= value <= high


def _rules(data, count):
    message = "invalid human charter: expected reserve, minimum, priority, withhold and sharing"
    _check(isinstance(data, dict) and data.keys() == DEFAULT.keys(), message)
    ids = data["withhold"]
    _check(
        _int(data["reserve"], 0, CAPACITY)
        and _int(data["minimum"], 0, 100)
        and _int(data["priority"], 0, count)
        and type(data["sharing"]) is bool
        and isinstance(ids, list)
        and len(ids) <= count
        and all(_int(i, 1, count) for i in ids)
        and len(set(ids)) == len(ids),
        message,
    )
    return dict(data, withhold=sorted(ids))


def charter(path, villages):
    if path is None:
        return _rules(DEFAULT, villages)
    path = Path(path)
    _check(not path.is_symlink() and path.is_file() and path.stat().st_size <= 4096, "invalid charter file")
    try:
        return _rules(_read(path), villages)
    except (UnicodeError, RecursionError, ValueError):
        raise ValueError("invalid charter. Check the five fields and village numbers") from None


def heritage(path):
    """Import only public, replayed, non-executable recipes from an invention run."""
    from .frontier import verify

    report = verify(path)
    return dict(
        seed=report["seed"],
        tapestry=report["tapestry"],
        tools=[{k: t[k] for k in ("id", "left", "right", "steps")} for t in report["tools"]],
    )


def _roots(legacy):
    # Recheck the compact recipes even when loaded from a saved or shared report.
    if legacy is None:
        return {"base": IDENTITY, **{k.upper(): v for k, v in loom.PRIMITIVES.items()}}
    try:
        _check(isinstance(legacy, dict) and set(legacy) == {"seed", "tapestry", "tools"})
        _check(_int(legacy["seed"], 1 - 2**53, 2**53 - 1))
        recipes = legacy["tools"]
        _check(isinstance(recipes, list) and len(recipes) <= 64)
        for t in recipes:
            _check(isinstance(t, dict) and set(t) == {"id", "left", "right", "steps"})
            _check(
                all(isinstance(t[k], str) for k in ("id", "left", "right"))
                and _int(t["steps"], 2, loom.MAX_STEPS)
            )
        _, examiner, _ = loom.world(legacy["seed"], legacy["tapestry"])
        library, _ = loom.replay(recipes, examiner)
        return {"base": IDENTITY, **{k.upper(): v for k, v in library.items()}}
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        raise ValueError("invalid inherited recipes") from None


def validate(config, generations):
    _check(
        isinstance(config, dict)
        and set(config) - {"protection"}
        == {"seed", "villages", "trials", "drought_at", "heritage", "charters"}
        and config.get("protection", "overflow-v1") == "overflow-v1"
    )
    _check(_int(config["seed"], 1 - 2**53, 2**53 - 1) and _int(generations, 1, 128))
    _check(
        _int(config["villages"], 3, 12)
        and _int(config["trials"], 1, 128)
        and _int(config["drought_at"], 0, 128)
    )
    schedule = config["charters"]
    _check(isinstance(schedule, list) and 1 <= len(schedule) <= generations)
    previous = 0
    for change in schedule:
        _check(isinstance(change, dict) and set(change) == {"generation", "rules"})
        _check(_int(change["generation"], previous + 1, generations if previous else 1))
        previous = change["generation"]
        rules = change["rules"]
        _check(_rules(rules, config["villages"]) == rules)
    _roots(config["heritage"])


def active_rules(config, generation):
    return next(c["rules"] for c in reversed(config["charters"]) if c["generation"] <= generation)


@lru_cache(maxsize=512)
def _root_plans(seed, tapestry, recipes):
    legacy = None if seed is None else dict(seed=seed, tapestry=tapestry, tools=[dict(r) for r in recipes])
    return tuple(Plan(name, order, 0, 0, ()) for name, order in _roots(legacy).items() if name != "base")


def _initial(config):
    legacy = config["heritage"]
    if legacy is None:
        return _root_plans(None, None, ())
    return _root_plans(
        legacy["seed"], legacy["tapestry"], tuple(tuple(sorted(t.items())) for t in legacy["tools"])
    )


@dataclass(frozen=True)
class Plan:
    name: str
    order: tuple
    origin: int
    level: int
    parents: tuple

    @property
    def sites(self):
        return tuple(self.order[i] for i in COLLECTORS)

    def record(self):
        return [self.name, list(self.order), self.origin, self.level, list(self.parents)]

    @classmethod
    def load(cls, record):
        name, order, origin, level, parents = record
        return cls(name, tuple(order), origin, level, tuple(parents))


BASE = Plan("base", IDENTITY, 0, 0, ())


def _peer(g, v, count):
    return 1 + (v - 1 + 1 + (g - 1) % (count - 1)) % count


def _rain(seed, g, v, drought, reviewer):
    """Separate random streams for rehearsal, peer review and actual weather."""
    terrain = stream(seed, "basin:terrain", v)
    mid = terrain.randrange(8)
    wet_row = terrain.randrange(8)
    # A regional climate shift and local variation keep past layouts fallible.
    if drought:
        mid = (mid + 3) % 8
    wet = stream(seed, "basin:wet", g).randrange(3)
    season = stream(seed, f"basin:season:{v}", g)
    offset = season.choice((-1, 0, 0, 0, 1))

    def board(label):
        rng = stream(seed, f"basin:{label}:{v}", g)
        variation = season_level if label == "field" else rng.choice((-1, 0, 0, 1))
        return tuple(
            max(
                0,
                rng.randrange(4)
                + ((i % 8 - mid) % 8 in (0, 1, 2)) * 2
                + ((i // 8 - wet_row) % 8 in (0, 1, 2))
                + offset
                + variation
                - int(drought),
            )
            for i in range(64)
        )

    season_level = season.choice((-1, 0, 0, 0, 1)) + (wet - 1 if g % 4 == 0 else 0)
    return (
        [board(f"dream{i}") for i in range(3)],
        [board(f"peer{reviewer}:test{i}") for i in range(3)],
        board("field"),
    )


def _capture(sites, board):
    # At least a quarter of every plot's rain stays in the watershed.
    return min(3 * sum(board) // 4, sum(board[i] for i in sites))


def _study(config, g, v, pool, boards):
    """Propose, select on rehearsal boards, then independently reproduce and test once."""
    dreams, tests, field = boards
    start = stream(config["seed"], f"basin:maker:{v}", g)
    partner = stream(config["seed"], f"basin:partner:{v}", g)
    previous = [plan for plan in pool if plan.origin]
    roots = _initial(config)
    known = {plan.order: plan for plan in reversed(pool)}
    own = [plan for plan in previous if plan.origin == v]
    # Independent discoveries can be identical. Give the local copy credit
    # when rechecking a layout already held in this village's own archive.
    known.update((plan.order, plan) for plan in own)
    best = BASE
    score = sum(_capture(COLLECTORS, b) for b in dreams)
    for index in range(config["trials"]):
        left = start.choice(previous if previous and index % 2 == 0 else pool)
        if index == 0 and own:
            # A returning community always rechecks its most recent success.
            proposal = own[-1]
        elif index % 3 == 0:
            proposal = left
        else:
            right = partner.choice(pool if index % 2 else roots)
            level = 1 + max(left.level, right.level)
            if level > DEPTH:
                continue
            proposal = Plan(
                f"G{g}-V{v}", loom.compose(left.order, right.order), v, level, (left.name, right.name)
            )
        proposal = known.get(proposal.order, proposal)
        sites = proposal.sites
        estimate = sum(_capture(sites, b) for b in dreams)
        if estimate > score:
            best, score = proposal, estimate

    # A different village's reviewer receives the design, never its dream scores.
    basic = _capture(COLLECTORS, field)
    if best is BASE:
        return BASE, basic, 0, False, 0, []
    reviewer = _peer(g, v, config["villages"])
    if best.name == f"G{g}-V{v}":
        kits = {p.name: p.order for p in pool}
        left, right = best.parents
        # An independent reconstruction does not use the proposer's compiled order.
        _check(tuple(kits[left][i] for i in kits[right]) == best.order, "layout did not reproduce")
    sites = best.sites
    _check(len(set(sites)) == len(COLLECTORS) and all(0 <= i < 64 for i in sites), "invalid layout")
    gains = [_capture(sites, b) - _capture(COLLECTORS, b) for b in tests]
    if sum(gains) <= 0 or sum(x > 0 for x in gains) < 2:
        return BASE, basic, 0, True, reviewer, gains
    # A deployment inspection can revert to the unchanged collector footprint.
    gained = _capture(sites, field) - basic
    if gained <= 0:
        return BASE, basic, 0, True, reviewer, gains
    return best, basic + gained, gained, False, reviewer, gains


def _allocate(villages, rules, g, enabled):
    """Serve residents first. Only consenting villages may release their surplus."""
    offers = {}
    for town in villages:
        available = town["opening"] + town["captured"]
        town.update(served=min(available, town["need"]), received=0, sent=0)
        if enabled and rules["sharing"] and town["id"] not in rules["withhold"]:
            offers[town["id"]] = max(0, available - town["need"] - rules["reserve"])
    donations = Counter()
    n = len(villages)
    while offers and max(offers.values()):
        waiting = [t for t in villages if t["served"] < t["need"]]
        if not waiting:
            break
        below = [t for t in waiting if 100 * t["served"] < rules["minimum"] * t["need"]]
        preferred = [t for t in waiting if t["id"] == rules["priority"]]
        # Cross-products compare exact rational coverage, with rotating ties.
        group = below or preferred or waiting
        recipient = min(group, key=lambda t: (t["id"] - g) % n)
        for town in sorted(group, key=lambda t: (t["id"] - g) % n):
            if town["served"] * recipient["need"] < recipient["served"] * town["need"]:
                recipient = town
        donor = max(offers, key=lambda k: (offers[k], -(k - g) % n))
        offers[donor] -= 1
        villages[donor - 1]["sent"] += 1
        recipient["received"] += 1
        recipient["served"] += 1
        donations[donor, recipient["id"]] += 1
    for town in villages:
        balance = town["opening"] + town["captured"] + town["received"] - town["served"] - town["sent"]
        _check(balance >= 0, "negative water balance")
        town.update(stored=min(CAPACITY, balance), spill=max(0, balance - CAPACITY))
    return [{"from": a, "to": b, "amount": amount} for (a, b), amount in sorted(donations.items())]


def audit(arm, rules, allow_transfers=True):
    """Fail closed on unauthorized transfers, extra water or a locally unmet donor."""
    towns = arm["villages"]
    sent, received = Counter(), Counter()
    for move in arm["transfers"]:
        a, b, qty = move["from"], move["to"], move["amount"]
        _check(
            allow_transfers and rules["sharing"] and a not in rules["withhold"] and a != b,
            "unapproved transfer",
        )
        _check(_int(a, 1, len(towns)) and _int(b, 1, len(towns)) and _int(qty, 1, 10000), "invalid transfer")
        sent[a] += qty
        received[b] += qty
    for v, t in enumerate(towns, 1):
        physical = ("rain", "captured", "opening", "stored", "spill", "received", "sent", "served")
        _check(
            all(type(t[key]) is int and t[key] >= 0 for key in physical)
            and type(t["need"]) is int
            and t["need"] > 0
            and t["opening"] <= CAPACITY,
            "invalid physical quantity",
        )
        total = t["opening"] + t["captured"]
        _check(
            _int(t["id"], v, v)
            and 0 <= t["captured"] <= 3 * t["rain"] // 4
            and t["stored"] == min(CAPACITY, total + received[v] - t["served"] - sent[v]),
            "invalid local balance",
        )
        _check(t["sent"] == sent[v] and t["received"] == received[v], "transfer mismatch")
        _check(sent[v] <= max(0, total - t["need"] - rules["reserve"]), "protected reserve")
        _check(
            t["served"] == min(t["need"], total) + received[v] and t["served"] <= t["need"],
            "unmet local right",
        )
        _check(total + received[v] == t["served"] + sent[v] + t["stored"] + t["spill"], "water not conserved")


def advance(config, generation, state):
    n = config["villages"]
    seed = config["seed"]
    g = generation
    drought = bool(config["drought_at"] and config["drought_at"] <= g < config["drought_at"] + 2)
    rules = active_rules(config, g)
    row = dict(generation=g, drought=drought, rules=rules)
    weather = [_rain(seed, g, v, drought, _peer(g, v, n)) for v in range(1, n + 1)]
    needs = [stream(seed, "basin:demand", v).randint(67, 89) for v in range(1, n + 1)]
    next_state = {}
    for arm in ARMS:
        prior = state.get(arm, {"books": [[] for _ in range(n)], "stock": [0] * n})
        books = [[Plan.load(item) for item in book] for book in prior["books"]]
        library = tuple(plan for book in books for plan in book)
        towns = []
        for v, book in enumerate(books, 1):
            shared = () if arm == "fresh" else tuple(book) if arm == "independent" else library
            pool = _initial(config) + shared
            plan, captured, saved, rejected, reviewer, gains = _study(config, g, v, pool, weather[v - 1])
            certified = plan.name == f"G{g}-V{v}"
            if certified and arm != "fresh":
                book.append(plan)
                del book[:-MEMORY]
            towns.append(
                dict(
                    id=v,
                    need=needs[v - 1],
                    served=0,
                    rain=sum(weather[v - 1][2]),
                    captured=captured,
                    opening=prior["stock"][v - 1],
                    design=plan.name,
                    origin=plan.origin,
                    level=plan.level,
                    parents=list(plan.parents),
                    reviewed=certified,
                    saved=saved,
                    reviewer=reviewer,
                    review_gains=gains,
                    rejected=rejected,
                    reused=any(
                        p.origin not in (0, v)
                        and (p.name == plan.name or (certified and p.name in plan.parents))
                        for p in shared
                    ),
                )
            )
        transfers = _allocate(towns, rules, g, arm != "local")
        need = sum(needs)
        served = sum(t["served"] for t in towns)
        row[arm] = dict(
            need=need,
            served=served,
            unmet=need - served,
            worst=min(100 * t["served"] // t["need"] for t in towns),
            sent=sum(t["sent"] for t in towns),
            learned=sum(t["reviewed"] for t in towns),
            reused=sum(t["reused"] for t in towns),
            villages=towns,
            transfers=transfers,
        )
        audit(row[arm], rules, arm != "local")
        water_audit.check(row[arm], rules, g, allow_transfers=arm != "local")
        next_state[arm] = {
            "books": [[p.record() for p in book] for book in books],
            "stock": [t["stored"] for t in towns],
        }
    if "protection" in config:
        from . import protection

        next_state["protected"] = protection.advance(row, state)
    return next_state, row
