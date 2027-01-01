"""Generate independent, reproducible examples of two-variable power laws.

Call `worlds("example")` to get 64 JSON-compatible episodes in memory. Each
episode contains a source and two recipients, each with 24 [[x0, x1], y] rows.
The same-law recipient changes the scale. The other changes both exponents as
well. Only the observations are returned. Generation requires no data files.
"""

from math import log
from random import Random
from statistics import correlation
from typing import TypeVar

_Power = tuple[float, float]
_T = TypeVar("_T")
_ROWS = 24
_POWERS = tuple(k / 2 for k in range(-6, 7) if k)


def _shuffled(rng: Random, items: list[_T]) -> list[_T]:
    # Use only Random.random(), whose stream is stable across Python versions.
    return sorted(items, key=lambda _: rng.random())


def _pools(rng: Random) -> tuple[list[_Power], list[_Power]]:
    """Draw disjoint pools with each signed power used 2–3 times per axis."""
    left = _shuffled(rng, list(_POWERS))
    right = _shuffled(rng, list(_POWERS))
    n = len(left)
    shifts = _shuffled(rng, list(range(n)))

    def draw() -> list[_Power]:
        # Distinct cyclic shifts pair every left value with a new right value.
        pool = []
        for size in (12, 12, 8):
            shift = shifts.pop()
            indices = _shuffled(rng, list(range(n)))[:size]
            pool.extend((left[i], right[(i + shift) % n]) for i in indices)
        return pool

    return draw(), draw()


def _block(rng: Random, sources: list[_Power], others: list[_Power]) -> list[tuple[_Power, _Power]]:
    """Match each law once, excluding simple swaps and pure sign changes."""
    while True:
        remaining = _shuffled(rng, others)
        pairs = []
        for a, b in _shuffled(rng, sources):
            for i, (c, d) in enumerate(remaining):
                if a != c and b != d and (a, b) != (d, c) and (a, b) != (-c, -d):
                    pairs.append(((a, b), remaining.pop(i)))
                    break
            else:
                # The last few partners can conflict. Retry the whole matching.
                break
        else:
            return pairs


def _rounded(value: float) -> float:
    return float(f"{value:.9g}")


def _axis(rng: Random, used: set[float]) -> list[float]:
    """Jitter one draw inside each equal-width interval in log space."""
    values = []
    for i in range(_ROWS):
        while True:
            t = (i + 0.05 + 0.9 * rng.random()) / _ROWS
            x = _rounded(0.5 * 20**t)
            if x != 1.0 and x not in used:
                used.add(x)
                values.append(x)
                break
    return _shuffled(rng, values)


def _observations(rng: Random, used: set[float], law: _Power, scale: float) -> list:
    a, b = law
    xs = _axis(rng, used)
    zs = _axis(rng, used)
    # Avoid near-collinear log inputs that could conceal changes in the powers.
    while abs(correlation(list(map(log, xs)), list(map(log, zs)))) > 0.45:
        zs = _shuffled(rng, zs)
    return [[[x, z], _rounded(scale * x**a * z**b)] for x, z in zip(xs, zs)]


def worlds(seed: str) -> list[dict[str, list]]:
    """Return two shuffled passes over 32 laws with fresh scales and inputs.

    The seed determines separate random streams for law selection and data.
    Inputs span [0.5, 10] and are unique across all roles and episodes. Targets
    are computed from the returned inputs, with no noise. All observations are
    rounded to nine significant digits.
    """
    laws = Random(f"worlds/v1/laws/{seed}")
    data = Random(f"worlds/v1/data/{seed}")
    sources, others = _pools(laws)
    used: set[float] = set()
    episodes = []
    for _ in range(2):
        for source, different in _block(laws, sources, others):
            episode = {}
            scales: set[float] = set()
            for role, law in (("source", source), ("same", source), ("different", different)):
                scale = _rounded(0.2 + 9.8 * data.random())
                while scale in scales:
                    scale = _rounded(0.2 + 9.8 * data.random())
                scales.add(scale)
                episode[role] = _observations(data, used, law, scale)
            episodes.append(episode)
    return episodes
