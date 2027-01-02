"""Read one private cohort under lock and independently recount the frozen pilot."""

from fractions import Fraction
from math import comb

from . import enrollment, live
from .academy import require
from .runner import BusyError, exclusive


def _probability(differences):
    """Count positive signs in the |d|=1 and |d|=2 groups. Zeros cancel."""
    ones = sum(abs(d) == 1 for d in differences)
    twos = sum(abs(d) == 2 for d in differences)
    observed = sum(differences)
    # For i and j positive signs the statistic is 2i + 4j - ones - 2*twos.
    favorable = 0
    for j in range(twos + 1):
        lower = max(0, (observed + ones + 2 * twos - 4 * j + 1) // 2)
        favorable += comb(twos, j) * sum(comb(ones, i) for i in range(lower, ones + 1))
    return Fraction(favorable, 2 ** (ones + twos))


def _recount(records, design):
    """Read each bit as a choice of the first or second question in its pair."""
    require(len(records) == 64 and len(design["tasks"]) == 12 and design["bank"] == enrollment.BANK)
    arms = {key: dict(first=0, final=0, corrected=0, lost=0) for key in ("review", "advice")}
    differences = []
    participants = dict(positive=0, zero=0, negative=0)
    for record in records:
        net = 0
        for pair in range(6):
            first_advised = (record["mask"] >> pair) & 1
            changes = {}
            for label, offset in (("review", first_advised), ("advice", 1 - first_advised)):
                index = pair + 6 * offset
                answer = record["responses"][index]
                correct = design["tasks"][index]["correct"]
                initial = int(answer["first"] == correct)
                final = int(answer["final"] == correct)
                arm = arms[label]
                arm["first"] += initial
                arm["final"] += final
                arm["corrected"] += (1 - initial) * final
                arm["lost"] += initial * (1 - final)
                changes[label] = final - initial
            difference = changes["advice"] - changes["review"]
            net += difference
            differences.append(difference)
        participants["positive" if net > 0 else "negative" if net < 0 else "zero"] += 1
    total = sum(differences)
    p = _probability(differences)
    gap = Fraction(total, 384)
    gates = dict(
        benefit=total >= 20,  # ceil(384 / 20)
        randomization=p.numerator * 20 <= p.denominator,
        losses=arms["advice"]["lost"] <= arms["review"]["lost"],
    )
    expected = dict(
        **arms,
        status="complete_unverified",
        sessions=64,
        required=64,
        per_arm=384,
        difference=float(gap),
        difference_exact=str(gap),
        randomization_p=float(p),
        randomization_p_exact=str(p),
        criterion_met=all(gates.values()),
        live_effect_established=False,
    )
    return expected, dict(
        gates=gates,
        net_extra_correct=total,
        participant_net_changes=participants,
        distinct_assignment_masks=len({r["mask"] for r in records}),
    )


def check(directory):
    """Never score an incomplete cohort or expose file paths, IDs or responses."""
    design = live.bank()
    try:
        root = enrollment._path(directory)
        enrollment._private(root)
        with exclusive(root):
            _, records, _, duplicates = enrollment._load(root, design)
    except BusyError:
        raise ValueError("the private roster is busy") from None
    except (ValueError, OSError):
        raise ValueError("cannot validate private roster and responses") from None
    require(live.TARGET == 64 and live.PAIRS == 6 and len(records) <= 64)
    if len(records) < 64:
        return dict(
            status="pending",
            sessions=len(records),
            required=64,
            remaining=64 - len(records),
            criterion_met=None,
            live_effect_established=False,
        )
    expected, diagnostics = _recount(records, design)
    primary = live.analyze(records, design)
    require(
        all(type(primary.get(k)) is type(v) and primary[k] == v for k, v in expected.items()),
        "pilot calculations disagree, withhold decision for review",
    )
    return dict(
        **expected,
        **diagnostics,
        remaining=0,
        numerical_cross_check=True,
        independent_review_required=True,
        matching_patterns_to_review=duplicates,
        scope="Review recruitment, consent, eligibility, randomization and provenance independently.",
    )
