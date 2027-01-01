"""Recompute lesson-stratified comparisons from anonymous pre/post count tables."""

import csv
import io
from collections import Counter
from fractions import Fraction
from itertools import product
from math import comb, sqrt
from pathlib import Path

from .academy import require
from .comparison import _published, _read

SOURCE = "e6801fb72e0642df548d63fa75ec3487e3b4b283df5759ba2b70d7e2e41289c4"
ARMS = ("ChatGPT", "No-hint control", "Human tutor")
EXCLUDED = dict(zip(ARMS, (36, 41, 43), strict=True))
# Metadata checked before reanalysis. Each tuple follows ARMS order.
SIZES = {
    "addition": (26, 25, 26),
    "equations": (21, 25, 23),
    "linear": (28, 18, 16),
    "probability": (23, 22, 21),
}
COLUMNS = ("lesson", "arm", "pre_correct", "post_correct", "learners")
CELLS = tuple(product(SIZES, ARMS, range(4), range(4)))


def allocations(changes, size):
    """Count labelled subsets of exactly size, retaining the sum of integer changes."""
    states = Counter({(0, 0): 1})
    for change, n in sorted(changes.items()):
        updated = Counter()
        for (used, total), count in states.items():
            for k in range(min(n, size - used) + 1):
                updated[used + k, total + k * change] += count * comb(n, k)
        states = updated
    result = Counter({total: ways for (used, total), ways in states.items() if used == size})
    require(result.total() == comb(changes.total(), size) > 0)
    return result


def permutation_tail(strata):
    """With harmonic weights, only the treated sum varies when labels are reassigned."""
    distribution = Counter({0: 1})
    observed = 0
    for treated, other in strata:
        observed += sum(change * n for change, n in treated.items())
        local = allocations(treated + other, treated.total())
        combined = Counter()
        for a, ways_a in distribution.items():
            for b, ways_b in local.items():
                combined[a + b] += ways_a * ways_b
        distribution = combined
    return Fraction(sum(n for score, n in distribution.items() if score >= observed), distribution.total())


def _stats(table):
    changes = Counter()
    pre = post = 0
    for (a, b), count in table.items():
        changes[b - a] += count
        pre += a * count
        post += b * count
    n = changes.total()
    mean = Fraction(post - pre, 3 * n)
    variance = (sum(Fraction(d, 3) ** 2 * k for d, k in changes.items()) - n * mean**2) / (n - 1)
    return changes, Fraction(pre, 3 * n), mean, variance / n


def _bounds(totals, arm):
    """Extreme possible all-recruit mean gains, ignoring lesson as its missing counts are unknown."""
    n, change = totals[arm]
    missing = EXCLUDED[arm]
    return tuple((change + sign * missing) / (n + missing) for sign in (-1, 1))


def _contrast(tables, comparator):
    strata = []
    lessons = {}
    totals = {arm: (0, Fraction()) for arm in (ARMS[0], comparator)}
    weight_sum = baseline = change = variance = Fraction()
    positive = 0
    for lesson in SIZES:
        a, pre_a, gain_a, var_a = _stats(tables[lesson, ARMS[0]])
        b, pre_b, gain_b, var_b = _stats(tables[lesson, comparator])
        strata.append((a, b))
        for arm, n, gain in ((ARMS[0], a.total(), gain_a), (comparator, b.total(), gain_b)):
            count, total = totals[arm]
            totals[arm] = count + n, total + n * gain
        weight = Fraction(a.total() * b.total(), a.total() + b.total())
        weight_sum += weight
        baseline += weight * (pre_a - pre_b)
        change += weight * (gain_a - gain_b)
        variance += weight**2 * (var_a + var_b)
        positive += gain_a > gain_b
        lessons[lesson] = dict(
            chatgpt_gain=float(gain_a),
            comparator_gain=float(gain_b),
            gain_difference_exact=str(gain_a - gain_b),
            gain_difference=float(gain_a - gain_b),
            pre_difference=float(pre_a - pre_b),
            post_difference=float(pre_a + gain_a - pre_b - gain_b),
            weight_exact=str(weight),
        )
    change /= weight_sum
    baseline /= weight_sum
    half_width = 1.96 * sqrt(variance / weight_sum**2)
    p = permutation_tail(strata)
    low_a, high_a = _bounds(totals, ARMS[0])
    low_b, high_b = _bounds(totals, comparator)
    return dict(
        comparator=comparator,
        lessons=lessons,
        positive_lessons=positive,
        pre_difference=float(baseline),
        post_difference=float(baseline + change),
        gain_difference_exact=str(change),
        gain_difference=float(change),
        approximate_95_interval=[float(change) - half_width, float(change) + half_width],
        unstratified_all_recruit_bounds=[float(low_a - high_b), float(high_a - low_b)],
        p_exact=str(p),
        p=float(p),
        criterion_met=change >= Fraction(1, 20) and p <= Fraction(1, 40) and positive >= 3,
    )


def recount(raw):
    """No row-level records or model calls are needed to replay the frozen analysis."""
    reader = csv.reader(io.StringIO(raw), strict=True)
    require(next(reader, None) == list(COLUMNS), "invalid header")
    tables = {(lesson, arm): Counter() for lesson, arm in product(SIZES, ARMS)}
    for lesson, arm, a, b in CELLS:
        row = next(reader, [])
        require(len(row) == 5 and row[:4] == [lesson, arm, str(a), str(b)], "unexpected score cell")
        count = row[-1]
        require(count.isascii() and count.isdecimal() and len(count) <= 2 and str(int(count)) == count)
        tables[lesson, arm][a, b] = int(count)
    require(next(reader, None) is None, "extra score cell")
    for lesson, sizes in SIZES.items():
        for arm, size in zip(ARMS, sizes, strict=True):
            require(tables[lesson, arm].total() == size, "lesson or arm count mismatch")
    primary = _contrast(tables, ARMS[1])
    secondary = _contrast(tables, ARMS[2])
    participants = {arm: sum(tables[lesson, arm].total() for lesson in SIZES) for arm in ARMS}
    return dict(
        criterion_met=primary["criterion_met"],
        participants=sum(participants.values()),
        completers=participants,
        excluded=EXCLUDED.copy(),
        recruited=sum(participants.values()) + sum(EXCLUDED.values()),
        primary=primary,
        secondary=secondary,
    )


def verify(root):
    root = Path(root)
    report = _published(root, "tutoring")
    require(report["source_sha256"] == SOURCE)
    trials = _read(root / "tutoring" / "trials.csv", report["trials_sha256"])
    result = recount(trials)
    require(all(report[k] == v for k, v in result.items()), "inconsistent tutoring report")
    return result
