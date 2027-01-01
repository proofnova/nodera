"""Prove the one-village overflow rule using mathematical integers, without the simulator."""

import argparse
import json
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    import z3
except ModuleNotFoundError:
    z3 = None

_LOGIC = "QF_LIA"


def _min(a, b):
    return z3.If(a <= b, a, b)


def _positive(value):
    return z3.If(value > 0, value, 0)


def _close(water, demand, capacity):
    served = _min(water, demand)
    left = water - served
    stored = _min(left, capacity)
    return dict(served=served, stored=stored, spill=left - stored)


def _transition(inputs, *, reserve=None):
    """Clip proposals to local rights, then recompute service from net available water."""
    x = inputs
    capacity, demand = x["capacity"], x["demand"]
    water = x["opening"] + x["captured"]
    threshold = capacity if reserve is None else reserve
    exportable = _positive(water - demand - threshold)
    authorized = z3.And(x["sharing"], z3.Not(x["withheld"]))
    sent = z3.If(authorized, _min(x["requested"], exportable), 0)
    received = z3.If(x["sharing"], _min(x["offered"], _positive(demand - water)), 0)
    local = _close(water, demand, capacity)
    after = _close(water + received - sent, demand, capacity)
    after.update(sent=sent, received=received)
    return local, after


def _inputs():
    fields = ("capacity", "opening", "captured", "demand", "requested", "offered")
    x = {name: z3.Int(name) for name in fields}
    x.update(sharing=z3.Bool("sharing"), withheld=z3.Bool("withheld"))
    return x


def _solver(x, fixed=None):
    solver = z3.SolverFor(_LOGIC)
    solver.set(timeout=10_000)
    solver.add(
        x["capacity"] > 0,
        x["opening"] >= 0,
        x["opening"] <= x["capacity"],
        x["captured"] >= 0,
        x["demand"] > 0,
        x["requested"] >= 0,
        x["offered"] >= 0,
    )
    if fixed is not None:
        if fixed.keys() != x.keys():
            raise ValueError("incomplete witness")
        solver.add(*(term == fixed[key] for key, term in x.items()))
    return solver


def _require(solver, expected, name):
    found = solver.check()
    if found != expected:
        raise RuntimeError(f"{name} expected {expected}, got {found}")
    return str(found)


def _claims(x, local, after):
    sent, received = after["sent"], after["received"]
    served, stored, spill = after["served"], after["stored"], after["spill"]
    return {
        "no_service_loss": served >= local["served"],
        "unchanged_closing_stock": stored == local["stored"],
        "service_gain_equals_receipt": served - local["served"] == received,
        "spill_reduction_equals_export": local["spill"] - spill == sent,
        "outgoing_only_from_overflow": z3.And(
            0 <= sent,
            sent <= local["spill"],
            sent <= x["requested"],
            z3.Implies(sent > 0, z3.And(served == x["demand"], stored == x["capacity"])),
        ),
        "incoming_only_for_unmet_need": z3.And(
            0 <= received,
            received <= x["offered"],
            received <= x["demand"] - local["served"],
            z3.Or(sent == 0, received == 0),
        ),
        "withheld_village_cannot_be_charged": z3.Implies(x["withheld"], sent == 0),
        "sharing_pause_blocks_transfers": z3.Implies(z3.Not(x["sharing"]), z3.And(sent == 0, received == 0)),
        "physical_limits": z3.And(
            0 <= served, served <= x["demand"], 0 <= stored, stored <= x["capacity"], spill >= 0
        ),
        "local_conservation": x["opening"] + x["captured"] + received == served + stored + spill + sent,
    }


def _refute(x, name, claim):
    solver = _solver(x)
    solver.add(z3.Not(claim))
    return _require(solver, z3.unsat, name)


def _values(model, terms):
    return {key: model.eval(term).as_long() for key, term in terms.items()}


def _witnesses(x, local, after):
    # Supply and demand match across the first two examples. The donor really
    # exports and the exempt recipient really receives. Do not accept vacuity.
    donor = dict(
        capacity=24, opening=4, captured=95, demand=70, requested=5, offered=0, sharing=True, withheld=False
    )
    recipient = dict(donor, captured=61, requested=0, offered=5, withheld=True)
    examples = (
        ("consenting_donor", donor, after["sent"] > 0),
        ("exempt_recipient", recipient, after["served"] > local["served"]),
        ("exempt_donor", dict(donor, withheld=True), z3.And(local["spill"] > 0, after["sent"] == 0)),
        (
            "sharing_paused",
            dict(recipient, sharing=False),
            z3.And(local["served"] < x["demand"], after["received"] == 0),
        ),
    )
    results = {}
    for name, fixed, requirement in examples:
        solver = _solver(x, fixed)
        solver.add(requirement)
        status = _require(solver, z3.sat, name)
        model = solver.model()
        results[name] = dict(
            result=status, inputs=fixed, local=_values(model, local), protected=_values(model, after)
        )
    if (
        results["consenting_donor"]["protected"]["sent"]
        != results["exempt_recipient"]["protected"]["received"]
    ):
        raise RuntimeError("unmatched witness transfer")
    return results


def _counterexample(x):
    """A lower reserve can cost a donor water next season even with identical rain."""
    first = dict(
        capacity=24, opening=0, captured=94, demand=70, requested=16, offered=0, sharing=True, withheld=False
    )
    reserve, next_capture = z3.Ints("reserve next_capture")
    local, ordinary = _transition(x, reserve=reserve)
    later = dict(x, captured=next_capture, requested=z3.IntVal(0), offered=z3.IntVal(0))
    next_local, _ = _transition(dict(later, opening=local["stored"]))
    _, next_ordinary = _transition(dict(later, opening=ordinary["stored"]), reserve=reserve)
    solver = _solver(x, first)
    solver.add(
        0 <= reserve,
        reserve < x["capacity"],
        reserve == 8,
        next_capture == 46,
        ordinary["sent"] > 0,
        ordinary["served"] == local["served"],
        ordinary["stored"] < local["stored"],
        next_ordinary["served"] < next_local["served"],
    )
    status = _require(solver, z3.sat, "lower reserve counterexample")
    model = solver.model()
    return dict(
        result=status,
        reserve=model.eval(reserve).as_long(),
        first=dict(inputs=first, local=_values(model, local), lower_reserve=_values(model, ordinary)),
        second=dict(
            captured=model.eval(next_capture).as_long(),
            demand=first["demand"],
            requested=0,
            offered=0,
            local=_values(model, next_local),
            lower_reserve=_values(model, next_ordinary),
        ),
    )


def prove():
    if z3 is None:
        raise RuntimeError("install the optional proof dependency with python3 -m pip install '.[proof]'")
    x = _inputs()
    local, after = _transition(x)
    claims = _claims(x, local, after)
    obligations = {name: _refute(x, name, formula) for name, formula in claims.items()}
    return dict(
        schema_version=1,
        policy="overflow-v1",
        solver=dict(
            distribution="z3-solver",
            version=version("z3-solver"),
            engine=z3.get_version_string(),
            logic=_LOGIC,
        ),
        scope="One village, one transition over mathematical integers. Each result concerns the negated claim.",
        assumptions=[
            "Capacity and demand are positive. Opening stock lies between zero and capacity.",
            "Capture and both proposed transfer amounts are nonnegative.",
            "Both policies start with the same stock, capture, demand and capacity.",
            "Consent gates exports. The transfer rule clips accepted quantities to surplus beyond full capacity and unserved demand.",
        ],
        limits="The model does not prove the Python implementation, route selection, weather or real-world safety. Cross-village gains require matched transfers.",
        obligations=obligations,
        witnesses=_witnesses(x, local, after),
        lower_reserve_counterexample=_counterexample(x),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--out", type=Path, help="write deterministic proof results to this JSON file")
    options.add_argument("--check", type=Path, help="recompute and require a byte-for-byte match")
    args = parser.parse_args()
    try:
        report = prove()
        data = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode()
        if args.check is not None:
            if args.check.read_bytes() != data:
                raise RuntimeError("saved evidence differs from the recomputed proof")
        elif args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=args.out.parent) as tmp:
                path = Path(tmp) / "proof.json"
                path.write_bytes(data)
                path.replace(args.out)
        else:
            sys.stdout.buffer.write(data)
            return 0
    except (OSError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(
        f"{len(report['obligations'])} negated claims unsatisfiable, {len(report['witnesses'])} witnesses and one lower-reserve counterexample confirmed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
