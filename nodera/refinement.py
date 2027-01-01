"""A deterministic four-worker route search. No observations or state cross layouts."""

from itertools import groupby, pairwise
from random import Random

from . import inspection

WAVES = 6
WORKERS = 4


def _sweep(points, outer, reserve=None):
    """An alternating sweep, optionally leaving one edge of the grid for the return."""
    inner = 1 - outer
    indices = sorted(range(len(points)), key=lambda i: (points[i][outer], points[i][inner]))
    lane = []
    if reserve is not None:
        boundary = (max if reserve else min)(p[inner] for p in points)
        lane = [i for i in indices if points[i][inner] == boundary]
        indices = [i for i in indices if points[i][inner] != boundary]
    route = []
    lines = groupby(indices, key=lambda i: points[i][outer])
    for line, (_, group) in enumerate(lines):
        reverse = bool(line % 2) != bool(reserve)
        route.extend(reversed(list(group)) if reverse else group)
    route.extend(reversed(lane))
    depot = route.index(0)
    return route[depot:] + route[:depot] + [0]


def _start(slot, points, distances, original, incumbent):
    if slot <= 2:
        return original.copy()
    if slot <= 4:
        return _sweep(points, 4 - slot)
    if slot <= 8:
        return _sweep(points, int(slot <= 6), slot % 2 == 0)

    rng = Random(42 + slot)
    worker = (slot - 1) % WORKERS
    if worker == 0:
        route = [0]
        remaining = list(range(1, len(points)))
        while remaining:
            costs = distances[route[-1]]
            nearest = min(map(costs.__getitem__, remaining))
            nxt = rng.choice([i for i in remaining if costs[i] == nearest])
            route.append(nxt)
            remaining.remove(nxt)
        return route + [0]

    route = incumbent.copy()
    cuts = range(1, len(points))
    if worker == 3 and len(cuts) >= 2:
        for _ in range(4):
            a, b = sorted(rng.sample(cuts, 2))
            route[a : b + 1] = reversed(route[a : b + 1])
    elif len(cuts) >= 4:
        for _ in range(worker):
            a, b, c, d = sorted(rng.sample(cuts, 4))
            route = route[:a] + route[c:d] + route[b:c] + route[a:b] + route[d:]
    return route


def _two_opt(route, distances):
    end = len(route) - 1
    changed = True
    while changed:
        changed = False
        for i in range(end - 2):
            left = distances[route[i]]
            for j in range(i + 2, end if i else end - 1):
                b, c, d = route[i + 1], route[j], route[j + 1]
                if left[c] + distances[b][d] < left[b] + distances[c][d]:
                    route[i + 1 : j + 1] = reversed(route[i + 1 : j + 1])
                    changed = True


def _relocate(route, distances):
    """Or-opt without reversal. The first best edge wins ties, only strict gains move."""
    end = len(route) - 1
    changed = False
    for width in (1, 2, 3):
        for start in range(1, end - width + 1):
            stop = start + width
            left, right = route[start - 1], route[stop]
            first, last = distances[route[start]], distances[route[stop - 1]]
            # Removing the chain saves this much before reinsertion.
            best = first[left] + last[right] - distances[left][right]
            chosen = None
            for j in range(end):
                if start - 1 <= j < stop:
                    continue
                a, b = route[j], route[j + 1]
                cost = first[a] + last[b] - distances[a][b]
                if cost < best:
                    best, chosen = cost, j
            if chosen is not None:
                chain = route[start:stop]
                del route[start:stop]
                insert = chosen + 1 if chosen < start else chosen + 1 - width
                route[insert:insert] = chain
                changed = True
    return changed


def _improve(route, distances):
    while True:
        _two_opt(route, distances)
        if not _relocate(route, distances):
            return


def _verify(route, points, distances, bound):
    if route[0] != 0 or route[-1] != 0 or sorted(route[1:-1]) != list(range(1, len(points))):
        raise ValueError("invalid refinement tour")
    length = sum(distances[a][b] for a, b in pairwise(route))
    if length < bound or length != inspection.length([points[i] for i in route]):
        raise ValueError("invalid refinement distance")
    return length


def plan(depot, destinations):
    """Return the earliest shortest of 24 checked candidates. Input contract matches inspection.plan."""
    original = inspection.plan(depot, destinations)
    points = [depot, *sorted(original["route"][1:-1])]
    indices = {point: i for i, point in enumerate(points)}
    initial = [indices[p] for p in original["route"]]
    distances = [[abs(x - u) + abs(y - v) for u, v in points] for x, y in points]
    incident = sum(sum(sorted(row)[1:3]) for row in distances)
    bound = incident if len(points) == 2 else (incident + 1) // 2
    best = None
    for wave in range(WAVES):
        # All four starts see the previous wave's winner. Local moves mutate private lists only.
        incumbent = best[1] if best else initial
        candidates = []
        for worker in range(WORKERS):
            slot = wave * WORKERS + worker + 1
            route = _start(slot, points, distances, initial, incumbent)
            if slot != 1:
                _improve(route, distances)
            length = _verify(route, points, distances, bound)
            if slot == 1 and length != original["length"]:
                raise ValueError("invalid baseline length")
            candidates.append((length, route))
        for candidate in candidates:
            if best is None or candidate[0] < best[0]:
                best = candidate
    return dict(
        route=[points[i] for i in best[1]],
        length=best[0],
        nearest=original["nearest"],
        baseline=original["length"],
        candidates=WAVES * WORKERS,
        waves=WAVES,
    )
