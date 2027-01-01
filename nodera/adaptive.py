"""Compare a locally fitted rule to a transferable prior in noisy data."""

from math import exp, fsum, log

from . import academy, laws
from .academy import require


def choose(rows, peer):
    """Choose from training data only. Always calibrate scale on the recipient."""
    local, local_scale = laws.best(rows)
    peer_scale = laws.calibrate(rows, peer)

    def loss(rule, scale):
        errors = ((log(laws.predict(rule, scale, x)) - log(y)) ** 2 for x, y in rows)
        return max(fsum(errors) / len(rows), 1e-24)

    penalty = len(rows) * log(loss(peer, peer_scale) / loss(local, local_scale))
    return dict(
        local=local, local_scale=local_scale, peer_scale=peer_scale, penalty=penalty, accepted=penalty <= 4
    )


def assess(data, lesson, max_error):
    """Reserve the separate validation set for a final veto before prediction or export."""
    require(type(max_error) in (int, float) and 0 < max_error <= 1, "maximum log error must be in (0,1]")
    train, validation, queries, width = laws._packet(data)
    require(laws._identifiable(train), "vary each training input independently")
    if lesson is None:
        rule, scale = laws.best(data["train"])
        peer, penalty = "absent", None
    else:
        prior = laws._decode(lesson, width)
        choice = choose(data["train"], prior)
        penalty = choice["penalty"]
        if choice["accepted"]:
            rule, scale, peer = prior, choice["peer_scale"], "selected"
        else:
            rule, scale, peer = choice["local"], choice["local_scale"], "rejected"
    error = max(abs(v - scale) for v in laws._residuals(validation, rule))
    result = dict(peer=peer, penalty=penalty, validation_max_log_error=error, tolerance=max_error)
    if error > max_error:
        return dict(result, status="abstained", predictions=[])
    return dict(
        result,
        status="validated",
        lesson=dict(version=1, powers_twice=list(rule)),
        powers=[v / 2 for v in rule],
        local_scale=exp(scale),
        predictions=[laws.predict(rule, scale, x) for x in queries],
        scope="A model selected by training fit passed the supplied validation set. Check units and uncertainty.",
    )


def run(args):
    lesson = academy.read(args.lesson) if args.lesson else None
    require(not args.lesson or lesson is not None, "empty lesson")
    result = assess(academy.read(args.data), lesson, args.max_error)
    exported = bool(args.export and result["status"] == "validated")
    if exported:
        academy.save(args.export, result["lesson"])
    return dict(result, exported=exported)
