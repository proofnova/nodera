"""Post-study lower bound for distinct sites on the integer Manhattan grid."""

import math
from itertools import combinations
from pathlib import Path

from . import tours
from .academy import loads, require
from .comparison import _published, _read


def certificate(points):
    """Bound the edges spent crossing components of the shortest-edge graph."""
    require(len(points) >= 3 and all(len(p) == 2 and all(type(x) is int for x in p) for p in points))
    unseen = set(map(tuple, points))
    require(len(unseen) == len(points))
    nearest = min(tours.distance(a, b) for a, b in combinations(unseen, 2))
    components = []
    while unseen:
        group = [unseen.pop()]
        for site in group:
            adjacent = [q for q in unseen if tours.distance(q, site) == nearest]
            unseen.difference_update(adjacent)
            group.extend(adjacent)
        components.append(group)
    crossings = len(components) if len(components) > 1 else 0
    bridge = min(
        (tours.distance(a, b) for left, right in combinations(components, 2) for a in left for b in right),
        default=None,
    )
    # Each proper component needs a way in and a way out, counting each crossing twice.
    base = len(points) * nearest + crossings * ((bridge or nearest) - nearest)
    # Total positive travel equals total negative travel on each axis of a closed walk.
    step = 2 * math.gcd(*(x - y for p in points for x, y in zip(p, points[0], strict=True)))
    return dict(
        vertices=len(points),
        component_sizes=sorted(map(len, components)),
        nearest=nearest,
        crossings=crossings,
        bridge=bridge,
        raw_bound=base,
        step=step,
        lower_bound=-(-base // step) * step,
    )


def prove(rows):
    result = []
    for row in rows:
        key = tours.check_route(row)
        points = [tours.DEPOT, *row["sites"]]
        cert = certificate(points)
        length = tours.cost(points, row["order"])
        require(cert["lower_bound"] <= length, "contradictory route bound")
        result.append(dict(layout_sha256=key, **cert, length=length, optimal=cert["lower_bound"] == length))
    require(len({c["layout_sha256"] for c in result}) == len(result) == 6)
    return result


def verify(root):
    root = Path(root)
    stats = tours.verify(root)
    info = _published(root, "tours")
    rows = loads(_read(root / "tours" / "routes.json", info["routes_sha256"]))
    proofs = prove(rows)
    count = sum(c["optimal"] for c in proofs)
    # Each remaining noncertified route could contribute at most one extra strict win.
    maximum = min(6, stats["overall"]["shorter"] + 6 - count)
    return dict(
        checked=count,
        strict_wins_at_most=maximum,
        majority_possible_by_bound=maximum >= 4,
        certificates=proofs,
        scope="Post-study geometric check. The given six layouts and distance metric only.",
    )
