"""Exact, hypothetical sensitivity of the registered paired review decision."""

from fractions import Fraction
from math import comb

from . import live

# Percentage weights for advice correction, unaided correction, no change, advice loss.
# They specify probability models, never counts of observed participants.
SCENARIOS = (
    ("sharp_null", 30, 30, 40, 0),
    ("at_threshold", 45, 15, 40, 0),
    ("larger_benefit", 50, 10, 40, 0),
    ("same_mean_with_losses", 50, 9, 40, 1),
)


def _passing_counts(n):
    """Enumerate passing counts of people and their multinomial multiplicities."""
    # There are no unaided losses in this model, so every passing cohort has zero advice losses.
    for active in range(n + 1):
        tail = 0
        for plus in range(active, -1, -1):
            minus = active - plus
            ways = comb(active, plus)
            # Under sign swaps each of the active pairs is independently +1 or -1.
            # The numerator of the upper tail increases as we decrease plus.
            tail += ways
            if 20 * (plus - minus) < n * live.PAIRS or 20 * tail > 2**active:
                break
            yield plus, minus, n - active, comb(n, active) * ways


def _scenario(n, counts, name, advice, review, unchanged, lost):
    weights = dict(advice_correction=advice, review_correction=review, unchanged=unchanged, advice_loss=lost)
    if sum(weights.values()) != 100 or any(type(w) is not int or w < 0 for w in weights.values()):
        raise ValueError("expected nonnegative integer percentage weights totaling 100")
    # Keep the full denominator. Cohorts with any advice loss failed the third criterion.
    numerator = sum(
        ways * advice**plus * review**minus * unchanged**neutral for plus, minus, neutral, ways in counts
    )
    probability = Fraction(numerator, 100**n)
    mean = Fraction(advice - review - lost, 100 * live.PAIRS)
    return dict(
        name=name,
        participant_probabilities_percent=weights,
        expected_difference=float(mean),
        expected_difference_exact=str(mean),
        decision_probability=float(probability),
        decision_probability_exact=str(probability),
    )


def analyze():
    """Compute design properties only. No files, participant responses or simulations."""
    n = live.TARGET
    counts = tuple(_passing_counts(n))
    return dict(
        status="design_only",
        uses_participant_data=False,
        unit="participant",
        participants_per_cohort=n,
        pairs_per_participant=live.PAIRS,
        minimum_net_change=(n * live.PAIRS + 19) // 20,
        assumptions=(
            "Independent participants, at most one changed item per person, no unaided losses. "
            "Under the sharp null a correcting item improves regardless of its random assignment."
        ),
        scope=(
            "Exact probabilities of meeting all three numerical criteria under specified hypothetical "
            "models. These calculations cannot establish an observed benefit or verify recruitment."
        ),
        scenarios=[_scenario(n, counts, *scenario) for scenario in SCENARIOS],
    )
