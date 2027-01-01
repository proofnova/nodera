"""Independent check of one completed water allocation, with bounded work.

Opening stock, rain, capture, demand and the two design flags are inputs. Their
provenance needs a multi-generation replay. The charter, allocation, local books
and all seven arm totals are checked here without calling the producer.
"""

from collections import Counter
from fractions import Fraction
from heapq import merge

_CAPACITY = 24
_MAX_RAIN = 64 * 9  # 64 cells, each at most 3 base + 3 terrain + 1 offset + 2 seasonal
_TOTALS = {"need", "served", "unmet", "worst", "sent", "learned", "reused"}


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _integer(value, low=0, high=2**53 - 1):
    return type(value) is int and low <= value <= high


def _charter(rules, n):
    _require(
        type(rules) is dict
        and rules.keys() == {"reserve", "minimum", "priority", "withhold", "sharing"}
        and _integer(rules["reserve"], 0, _CAPACITY)
        and _integer(rules["minimum"], 0, 100)
        and _integer(rules["priority"], 0, n)
        and type(rules["sharing"]) is bool,
        "invalid water charter",
    )
    exempt = rules["withhold"]
    _require(
        type(exempt) is list
        and len(exempt) <= n
        and all(_integer(v, 1, n) for v in exempt)
        and exempt == sorted(set(exempt)),
        "invalid donor exemptions",
    )


def _offers(village, surplus, rank):
    # An offer's first unit has the full surplus as its weight, then one less
    # for each subsequent unit. The highest remaining offer goes first.
    for weight in range(surplus, 0, -1):
        yield -weight, rank, village


def _requests(village, own, need, rank, floor, preferred):
    for covered in range(own, need):
        share = Fraction(covered, need)
        tier = 0 if share < floor else 1 if preferred else 2
        yield tier, share, rank, village


def _expected(towns, rules, g, enabled, protected):
    """Merge two independent ordered streams, then pair their common prefix.

    Each village's own stream is monotone. A request is priced at coverage
    *before* that unit arrives. Below-floor villages precede even a preferred
    village above the floor. No reported move or closing balance is an input.
    """
    donors, recipients = [], []
    n = len(towns)
    reserve = _CAPACITY if protected else rules["reserve"]
    floor = Fraction(rules["minimum"], 100)
    for v, town in enumerate(towns, 1):
        _require(
            type(town) is dict
            and _integer(town.get("id"), v, v)
            and _integer(town.get("need"), 1)
            and _integer(town.get("opening"), 0, _CAPACITY)
            and _integer(town.get("rain"), 0, _MAX_RAIN)
            and _integer(town.get("captured"), 0, 3 * town["rain"] // 4)
            and type(town.get("reviewed")) is bool
            and type(town.get("reused")) is bool,
            "invalid village inputs",
        )
        available, need = town["opening"] + town["captured"], town["need"]
        # Recipient ties start at generation g, donor ties one village later.
        if available < need:
            recipients.append(_requests(v, available, need, (v - g) % n, floor, v == rules["priority"]))
        elif enabled and rules["sharing"] and v not in rules["withhold"] and available > need + reserve:
            donors.append(_offers(v, available - need - reserve, (v - g - 1) % n))
    # Lazy streams bound the loop by the physical supply, even under extreme demand.
    flows = Counter()
    for offer, request in zip(merge(*donors), merge(*recipients)):
        flows[offer[-1], request[-1]] += 1
    return flows


def check(arm, rules, g, *, allow_transfers=True, protected=False):
    """Return None for an exact allocation. Reject bad types, flows or totals with ValueError."""
    _require(
        _integer(g, 1, 128) and type(allow_transfers) is bool and type(protected) is bool,
        "invalid allocation context",
    )
    _require(
        type(arm) is dict
        and arm.keys() == _TOTALS | {"villages", "transfers"}
        and type(arm["villages"]) is list
        and 3 <= len(arm["villages"]) <= 12,
        "invalid water arm",
    )
    towns, moves = arm["villages"], arm["transfers"]
    n = len(towns)
    _charter(rules, n)
    flows = _expected(towns, rules, g, allow_transfers, protected)
    _require(type(moves) is list and len(moves) == len(flows), "unexpected number of transfers")
    sent, received = Counter(), Counter()
    for move, ((source, target), quantity) in zip(moves, sorted(flows.items()), strict=True):
        _require(
            type(move) is dict
            and move.keys() == {"from", "to", "amount"}
            and _integer(move["from"], source, source)
            and _integer(move["to"], target, target)
            and _integer(move["amount"], quantity, quantity),
            "transfer does not follow the charter",
        )
        sent[source] += quantity
        received[target] += quantity

    total = dict(need=0, served=0, unmet=0, worst=100, sent=0, learned=0, reused=0)
    for v, town in enumerate(towns, 1):
        need = town["need"]
        available = town["opening"] + town["captured"]
        served = min(available, need) + received[v]
        left = available + received[v] - served - sent[v]
        stored = min(left, _CAPACITY)
        expected = dict(served=served, sent=sent[v], received=received[v], stored=stored, spill=left - stored)
        for key, value in expected.items():
            _require(_integer(town.get(key)) and town[key] == value, f"incorrect village {key}")
        total["need"] += need
        total["served"] += served
        total["unmet"] += need - served
        total["worst"] = min(total["worst"], 100 * served // need)
        total["sent"] += sent[v]
        total["learned"] += town["reviewed"]
        total["reused"] += town["reused"]
    for key, value in total.items():
        _require(_integer(arm[key]) and arm[key] == value, f"incorrect allocation total {key}")
