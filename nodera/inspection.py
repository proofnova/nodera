"""Closed maintenance routes for a village's collector sites on an unobstructed grid."""

from itertools import groupby, islice, pairwise
from operator import itemgetter

from . import basin, commons, loom


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def length(route):
    return sum(distance(a, b) for a, b in pairwise(route))


def _sweep(sites, axis):
    ordered = sorted(sites, key=itemgetter(axis, 1 - axis))
    result = []
    for i, (_, line) in enumerate(groupby(ordered, key=itemgetter(axis))):
        entries = list(line)
        result.extend(entries[::-1] if i % 2 else entries)
    return result


def plan(depot, destinations):
    """Ordinary nearest neighbour and serpentine starts, followed by two standard 2-opt passes."""
    try:
        points = list(islice(destinations, 257))
    except TypeError as exc:
        raise ValueError("expected a list of destinations") from exc
    if any(
        type(p) is not tuple or len(p) != 2 or any(type(c) is not int for c in p) for p in [depot, *points]
    ):
        raise ValueError("expected pairs of integer coordinates")
    points.sort()
    if not 1 <= len(points) <= 256 or len(set(points)) != len(points) or depot in points:
        raise ValueError("expected 1..256 distinct destinations outside the depot")
    coords = [depot, *points]
    dist = [[distance(a, b) for b in coords] for a in coords]
    ids = {p: i for i, p in enumerate(coords)}
    remaining = list(range(1, len(coords)))
    nearest = [0]
    while remaining:
        nxt = min(remaining, key=dist[nearest[-1]].__getitem__)
        nearest.append(nxt)
        remaining.remove(nxt)
    nearest.append(0)
    candidates = [nearest, *[[0, *(ids[p] for p in _sweep(points, a)), 0] for a in (1, 0)]]

    def cost(route):
        return sum(dist[i][j] for i, j in pairwise(route))

    order = min(candidates, key=cost).copy()
    for _ in range(2):
        for i in range(len(order) - 3):
            a = dist[order[i]]
            for j in range(i + 2, len(order) - 1):
                if i == 0 and j == len(order) - 2:
                    continue
                b, c, d = order[i + 1], order[j], order[j + 1]
                if a[c] + dist[b][d] < a[b] + dist[c][d]:
                    order[i + 1 : j + 1] = order[i + 1 : j + 1][::-1]
    return dict(route=[coords[i] for i in order], length=cost(order), nearest=cost(nearest))


def inspection(path, village, generation=None):
    report = commons.verify(path)
    if generation is None:
        generation = report["generations"]
    if (
        type(village) is not int
        or type(generation) is not int
        or not 1 <= village <= report["config"]["villages"]
        or not 1 <= generation <= report["generations"]
    ):
        raise ValueError("village or generation outside this experiment")
    layouts = basin._roots(report["config"]["heritage"])
    for row in report["timeline"][:generation]:
        for town in row["commons"]["villages"]:
            if town["reviewed"]:
                a, b = town["parents"]
                layouts[town["design"]] = loom.compose(layouts[a], layouts[b])
    town = report["timeline"][generation - 1]["commons"]["villages"][village - 1]
    order = layouts[town["design"]]
    sites = [(order[i] % 8, order[i] // 8) for i in basin.COLLECTORS]
    return dict(generation=generation, village=village, design=town["design"], **plan((-1, -1), sites))
