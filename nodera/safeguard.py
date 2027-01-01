"""Limit cumulative extra absolute error when a local forecaster consults a peer."""

import re

from . import academy
from .academy import require

# Fixed-point integer arithmetic keeps the bound exact even after long histories.
_PLACES = 64
_SCALE = 10**_PLACES
_DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]{0,63})(?:\.[0-9]{1,64})?")


def _units(value):
    require(
        type(value) is str and _DECIMAL.fullmatch(value),
        "expected a decimal string with up to 64 digits on either side of the point",
    )
    whole, _, fraction = value.removeprefix("-").partition(".")
    magnitude = int(whole) * _SCALE + int(fraction.ljust(_PLACES, "0"))
    return -magnitude if value.startswith("-") else magnitude


def _decimal(value):
    whole, fraction = divmod(abs(value), _SCALE)
    sign = "-" if value < 0 else ""
    suffix = f".{fraction:0{_PLACES}d}".rstrip("0") if fraction else ""
    return f"{sign}{whole}{suffix}"


def _forecast(local, peer, allowance):
    """Clip the peer to the closed interval around local before observing the outcome."""
    return min(local + allowance, max(local - allowance, peer))


def guard(data):
    """Replay completed forecasts in order. Never disclose a trace or accept a future answer."""
    require(
        type(data) is dict and data.keys() == {"budget", "history", "next"}, "expected budget, history, next"
    )
    budget = _units(data["budget"])
    require(budget >= 0, "budget cannot be negative")
    history, pair = data["history"], data["next"]
    require(type(history) is list and len(history) <= 10_000, "expected at most 10000 completed forecasts")
    require(type(pair) is list and len(pair) == 2, "next must contain only local and peer forecasts")
    local_error = guarded_error = 0
    allowance = budget
    for row in history:
        require(type(row) is list and len(row) == 3, "history rows must contain local, peer and truth")
        local, peer = _units(row[0]), _units(row[1])
        prediction = _forecast(local, peer, allowance)
        truth = _units(row[2])
        local_error += abs(local - truth)
        guarded_error += abs(prediction - truth)
        allowance = budget + local_error - guarded_error
        require(allowance >= 0, "cumulative error limit violated")
    prediction = _forecast(_units(pair[0]), _units(pair[1]), allowance)
    return dict(
        steps=len(history),
        local_error=_decimal(local_error),
        guarded_error=_decimal(guarded_error),
        limit=_decimal(budget + local_error),
        allowance=_decimal(allowance),
        guarded_forecast=_decimal(prediction),
    )


def run(args):
    return guard(academy.read(args.data))
