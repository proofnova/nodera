"""Fit bounded power laws. A peer can transmit exponents, never code or observations."""

from functools import lru_cache
from itertools import product
from math import exp, fsum, isfinite, log, sqrt

from . import academy
from .academy import require

TOLERANCE = 1e-6


@lru_cache(maxsize=3)
def candidates(width):
    require(type(width) is int and 1 <= width <= 3)
    space = (p for p in product(range(-6, 7), repeat=width) if any(p))
    return tuple(sorted(space, key=lambda p: (sum(map(abs, p)), p)))


def _logs(rows):
    return [(tuple(log(v) for v in x), log(y)) for x, y in rows]


def _dot(a, b):
    return fsum(x * y for x, y in zip(a, b, strict=True))


def _residuals(logged, powers):
    slopes = tuple(p / 2 for p in powers)
    return [y - _dot(x, slopes) for x, y in logged]


def _mean(values):
    return fsum(values) / len(values)


def calibrate(rows, powers):
    """Estimate only the multiplicative scale on positive local training rows."""
    return _mean(_residuals(_logs(rows), powers))


def predict(powers, log_scale, x):
    return exp(log_scale + _dot(powers, map(log, x)) / 2)


def best(rows):
    """Least training log squared error. Construct the centered Gram matrix once.

    With b=(1,-k/2), SSE after fitting the intercept is b' (Z' Z) b,
    where Z has centered columns log(y), log(x_0), ... .
    """
    logged = _logs(rows)
    width = len(logged[0][0])
    columns = list(zip(*((y, *x) for x, y in logged), strict=True))
    centered = []
    for column in columns:
        avg = _mean(column)
        centered.append([v - avg for v in column])
    gram = [[_dot(a, b) for a in centered] for b in centered]

    def loss(p):
        b = (1, *(-v / 2 for v in p))
        return fsum(v * _dot(b, row) for v, row in zip(b, gram, strict=True))

    powers = min(candidates(width), key=loss)
    return powers, _mean(_residuals(logged, powers))


def _value(v):
    require(type(v) in (float, int) and 1e-12 <= v <= 1e12, "each measurement must be in [1e-12, 1e12]")


def _packet(data):
    require(type(data) is dict and data.keys() == {"train", "validation", "queries"})
    train, validation, queries = (data[k] for k in ("train", "validation", "queries"))
    for rows, minimum in ((train, 4), (validation, 2), (queries, 1)):
        require(type(rows) is list and minimum <= len(rows) <= 2048, "invalid number of examples or queries")
    require(type(queries[0]) is list)
    width = len(queries[0])
    require(1 <= width <= 3, "use one to three inputs per observation")
    seen = set()

    def check(x):
        require(type(x) is list and len(x) == width, "inconsistent input dimensions")
        for v in x:
            _value(v)
        require(tuple(x) not in seen, "every input including each query must be distinct")
        seen.add(tuple(x))

    for row in train + validation:
        require(type(row) is list and len(row) == 2)
        check(row[0])
        _value(row[1])
    for x in queries:
        check(x)
    return _logs(train), _logs(validation), queries, width


def _identifiable(logged):
    """Do not infer separate powers when training inputs vary together."""
    basis = []
    for column in zip(*(x for x, _ in logged), strict=True):
        avg = _mean(column)
        vector = [v - avg for v in column]
        for u in basis:
            projection = _dot(vector, u)
            vector = [v - projection * a for v, a in zip(vector, u, strict=True)]
        norm = sqrt(_dot(vector, vector))
        if norm <= 1e-9:
            return False
        basis.append([v / norm for v in vector])
    return True


def _decode(lesson, width):
    require(type(lesson) is dict and lesson.keys() == {"version", "powers_twice"}, "invalid lesson fields")
    require(type(lesson["version"]) is int and lesson["version"] == 1, "unsupported lesson")
    p = lesson["powers_twice"]
    require(type(p) is list and len(p) == width, "lesson width mismatch")
    require(all(type(v) is int and -6 <= v <= 6 for v in p) and any(p), "invalid lesson powers")
    return tuple(p)


def discover(data, *, lesson=None, tolerance=TOLERANCE):
    require(type(tolerance) in (float, int) and 0 < tolerance <= 1, "log tolerance must be in (0, 1]")
    train, validation, queries, width = _packet(data)
    peer = None if lesson is None else _decode(lesson, width)
    require(_identifiable(train), "vary each input independently in training")
    order = candidates(width)
    if peer is not None:
        order = (peer, *(p for p in order if p != peer))
    for probes, powers in enumerate(order, 1):
        values = _residuals(train, powers)
        intercept = _mean(values)
        fit = max(abs(v - intercept) for v in values)
        if fit > tolerance:
            continue
        error = max(abs(v - intercept) for v in _residuals(validation, powers))
        if error <= tolerance:
            predictions = [predict(powers, intercept, x) for x in queries]
            require(all(isfinite(y) and y > 0 for y in predictions))
            return dict(
                status="validated",
                peer="accepted" if peer == powers else ("rejected" if peer else "absent"),
                probes=probes,
                lesson=dict(version=1, powers_twice=list(powers)),
                powers=[p / 2 for p in powers],
                local_scale=exp(intercept),
                train_max_log_error=fit,
                validation_max_log_error=error,
                tolerance=tolerance,
                predictions=predictions,
                scope="Passed the supplied examples only. A causal or unique law is not established.",
            )
    return dict(status="abstained", peer="rejected" if peer else "absent", probes=len(order), predictions=[])


def run(args):
    lesson = None
    if args.lesson:
        lesson = academy.read(args.lesson)
        require(lesson is not None, "empty lesson")
    result = discover(academy.read(args.data), lesson=lesson, tolerance=args.tolerance)
    if args.export and result["status"] == "validated":
        academy.save(args.export, result["lesson"])
    return dict(result, exported=bool(args.export and result["status"] == "validated"))
