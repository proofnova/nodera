"""Post-hoc integer bounds for the Euclidean study, independent of its primary decision."""

from functools import lru_cache
from itertools import pairwise
from math import isqrt
from pathlib import Path

from . import circuits
from .academy import loads, require
from .comparison import _published, _read

SCALE = 10**12
TOLERANCE = SCALE // 10**8
LIMIT = 50_000
EXTENDED_LIMIT = 500_000
COMPLETION_DIGEST = "f8c84da9003d27b631d8e9bb5604a5768ad54fe9b3054b08798b076d35f6626d"
DIGEST = "04a55fd966751d2e6969626edb5c150efbad0a0f4d1e5be6ca790e23b7c45f33"


def weights(points):
    return [[isqrt(((x - u) ** 2 + (y - v) ** 2) * SCALE**2) for u, v in points] for x, y in points]


def cost(w, order):
    return sum(w[i][j] for i, j in pairwise(order))


def _tree(w, vertices):
    """Prim's algorithm, including for negative adjusted edge weights."""
    first, *others = vertices
    prices = {j: (w[first][j], first) for j in others}
    while prices:
        j = min(prices, key=prices.__getitem__)
        price, i = prices.pop(j)
        yield price, i, j
        for k in prices:
            if w[j][k] < prices[k][0]:
                prices[k] = (w[j][k], j)


def _adjust(w, target):
    """Raise a one-tree lower bound. Every cycle gains exactly twice the sum of penalties."""
    n = len(w)
    penalties = [0] * n
    best, step, stalled = -1, 2000, 0
    for _ in range(500):
        adjusted = [[d + a + b for d, b in zip(row, penalties)] for row, a in zip(w, penalties)]
        degree = [0] * n
        shift = 2 * sum(penalties)
        bound = -shift
        edges = list(_tree(adjusted, range(1, n)))
        for j in sorted(range(1, n), key=adjusted[0].__getitem__)[:2]:
            edges.append((adjusted[0][j], 0, j))
        for price, i, j in edges:
            degree[i] += 1
            degree[j] += 1
            bound += price
        if bound > best:
            best, best_matrix, best_shift, stalled = bound, adjusted, shift, 0
        else:
            stalled += 1
            if stalled >= 25:
                step //= 2
                stalled = 0
        norm = sum((d - 2) ** 2 for d in degree)
        if not norm or bound >= target or not step:
            break
        delta = max(1, (target - bound) * step // (norm * 1000))
        penalties = [a + (d - 2) * delta for a, d in zip(penalties, degree)]
    return best, best_matrix, best_shift


def bracket(w, order, limit=LIMIT):
    """Bracket the integer optimum. On cutoff retain only the proved one-tree lower bound."""
    n = len(w)
    require(3 <= n <= 51 and order[0] == order[-1] == 0 and sorted(order[:-1]) == list(range(n)))
    bound, matrix, shift = _adjust(w, cost(w, order))
    best, winner = cost(matrix, order), order
    neighbors = [
        sorted((j for j in range(1, n) if i != j), key=row.__getitem__) for i, row in enumerate(matrix)
    ]
    seen = {}
    visits = 0
    path = [0]

    @lru_cache(maxsize=LIMIT)
    def tree(mask):
        return sum(value for value, _, _ in _tree(matrix, [j for j in range(n) if mask & (1 << j)]))

    def visit(i, mask, prefix):
        nonlocal visits, best, winner
        if visits >= limit:
            return False
        visits += 1
        if not mask:
            closed = prefix + matrix[i][0]
            if closed < best:
                best, winner = closed, [*path, 0]
            return True
        key = (i, mask)
        if key in seen and seen[key] <= prefix:
            return True
        seen[key] = prefix

        def nearest(k):
            return next(matrix[k][j] for j in neighbors[k] if mask & (1 << j))

        if prefix + nearest(i) + nearest(0) + tree(mask) >= best:
            return True
        for j in neighbors[i]:
            if mask & (1 << j):
                path.append(j)
                complete = visit(j, mask ^ (1 << j), prefix + matrix[i][j])
                path.pop()
                if not complete:
                    return False
        return True

    complete = bound == best - shift or visit(0, (1 << n) - 2, 0)
    tree.cache_clear()
    seen.clear()
    candidate = cost(w, winner)
    require(bound <= candidate == best - shift)
    return dict(
        lower_units=candidate if complete else bound,
        candidate_units=candidate,
        candidate_order=winner,
        complete=complete,
        visits=visits,
    )


def summary(rows):
    counts = {}
    for name, group in (("all", rows), ("A", rows[:9]), ("B", rows[9:])):
        blocked = [r["id"] for r in group if r["human_units"] + r["cities"] - r["lower_units"] <= TOLERANCE]
        counts[name] = dict(
            no_strict_win_possible=blocked,
            max_possible_wins=len(group) - len(blocked),
            witnessed_strict_wins=[
                r["id"] for r in group if r["human_units"] - r["candidate_units"] - r["cities"] > TOLERANCE
            ],
            required_wins=len(group) // 2 + 1,
        )
    return dict(
        post_hoc=True,
        scale=SCALE,
        tolerance_units=TOLERANCE,
        visit_limit=LIMIT,
        groups=counts,
        majority_impossible=any(r["max_possible_wins"] < r["required_wins"] for r in counts.values()),
        layouts=rows,
    )


def check(report, original):
    rows = report["layouts"]
    require(len(rows) == len(circuits.SIZES))
    for r, reference in zip(rows, original["layouts"], strict=True):
        n = reference["cities"]
        require(r["id"] == reference["id"] and n == r["cities"])
        order = r["candidate_order"]
        require(order[0] == order[-1] == 0 and sorted(order[:-1]) == list(range(n)))
        fields = ("human_units", "program_units", "lower_units", "candidate_units", "visits")
        require(all(type(r[k]) is int and r[k] >= 0 for k in fields))
        require(abs(reference["human_best"] * SCALE - r["human_units"]) <= n + 1)
        require(abs(reference["program"] * SCALE - r["program_units"]) <= n + 1)
        require(r["lower_units"] <= r["candidate_units"] <= r["program_units"])
        require(r["lower_units"] <= r["human_units"])
        require(type(r["complete"]) is bool and r["visits"] <= LIMIT)
        require(r["lower_units"] == r["candidate_units"] if r["complete"] else r["visits"] == LIMIT)
    require(report == summary(rows), "invalid bound totals")
    return {k: report[k] for k in ("post_hoc", "groups", "majority_impossible")}


def check_completion(report, completion):
    """A higher cap must certify the previously published candidate, leaving its order unchanged."""
    require(completion["post_hoc"] is True and completion["visit_limit"] == EXTENDED_LIMIT)
    pending = [r for r in report["layouts"] if not r["complete"]]
    require(len(pending) == len(completion["layouts"]), "missing continuation")
    for first, final in zip(pending, completion["layouts"], strict=True):
        require(final["id"] == first["id"] and final["complete"] is True)
        require(final["candidate_order"] == first["candidate_order"])
        require(final["lower_units"] == final["candidate_units"] == first["candidate_units"])
        require(type(final["visits"]) is int and 0 <= final["visits"] <= EXTENDED_LIMIT)
    return len(report["layouts"])


def verify(root):
    root = Path(root)
    original = _published(root, "circuits")
    circuits.check_summary(original)
    report = loads(_read(root / "circuits" / "bounds.json", DIGEST))
    result = check(report, original)
    completion = loads(_read(root / "circuits" / "completion.json", COMPLETION_DIGEST))
    result["integer_minima"] = check_completion(report, completion)
    return result
