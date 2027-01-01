"""A two-input log-scale fit with independent size and shape penalties."""

from math import exp, fsum, isfinite, log

from . import academy, laws
from .academy import require


def fit(rows, powers, *, shrink=(1, 0.5), trim=0):
    """Minimize training squared error around the donor's softened exponents.

    The intercept is unpenalized. The optional trim is used only for reconstructing
    earlier model selection, never for the registered external estimator.
    """
    n = len(rows)
    require(n > 2 * trim and trim >= 0 and all(v > 0 for v in shrink))
    a, b = powers
    logged = [(log(x), log(h / x), log(y)) for (x, h), y in rows]
    mu, mv, my = [fsum(col) / n for col in zip(*logged, strict=True)]
    size0, shape0 = a + b, b / 2
    centered = [(u - mu, v - mv, y - my - size0 * (u - mu) - shape0 * (v - mv)) for u, v, y in logged]

    def cross(i, j):
        return fsum(r[i] * r[j] for r in centered)

    uu = cross(0, 0) + shrink[0]
    vv = cross(1, 1) + shrink[1]
    uv, uy, vy = cross(0, 1), cross(0, 2), cross(1, 2)
    det = uu * vv - uv * uv
    require(det > 0, "invalid design")
    size = size0 + (vv * uy - uv * vy) / det
    shape = shape0 + (uu * vy - uv * uy) / det
    offsets = sorted(y - size * u - shape * v for u, v, y in logged)
    return size, shape, fsum(offsets[trim : n - trim]) / (n - 2 * trim)


def log_prediction(model, x):
    size, shape, offset = model
    a, b = x
    return offset + size * log(a) + shape * log(b / a)


def predict(model, x):
    value = log_prediction(model, x)
    require(-700 <= value <= 700, "prediction outside supported range")
    return exp(value)


def assess(data, lesson, tolerance):
    require(type(tolerance) in (int, float) and 0 < tolerance <= 1, "maximum log error must be in (0,1]")
    train, _, queries, width = laws._packet(data)
    require(width == 2 and laws._identifiable(train), "two independently varying measurements required")
    powers = laws._decode(lesson, 2)
    require(all(p > 0 for p in powers), "use positive scaling exponents")
    model = fit(data["train"], tuple(v / 2 for v in powers))
    validation = data["validation"]
    error = max(abs(log_prediction(model, x) - log(y)) for x, y in validation)
    require(isfinite(error))
    result = dict(
        tolerance=tolerance,
        validation_max_log_error=error,
        training_rows=len(train),
        validation_rows=len(validation),
        scope="Two positive size measurements. Check variable order and units. Validation does not establish a universal law.",
    )
    if error > tolerance or any(abs(log_prediction(model, x)) > 700 for x in queries):
        return dict(result, status="abstained", predictions=[])
    return dict(
        result,
        status="validated",
        size_exponent=model[0],
        shape_exponent=model[1],
        powers=[model[0] - model[1], model[1]],
        log_scale=model[2],
        predictions=[predict(model, x) for x in queries],
    )


def run(args):
    return assess(academy.read(args.data), academy.read(args.lesson), args.max_error)
