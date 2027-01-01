"""A fifth water policy. Only overflow that the local reservoir cannot hold may leave."""

from copy import deepcopy

from . import basin, water_audit

POLICY = "overflow-v1"


def simulate(config, generations, cancel=None):
    """Pair a protected trajectory with all four original comparisons."""
    from . import commons

    if not isinstance(config, dict) or config.get("protection", POLICY) != POLICY:
        raise ValueError("invalid protection mode")
    return commons.simulate(dict(config, protection=POLICY), generations, cancel)


def advance(row, previous):
    """Run with the local design stream but its own carried state, before committing the generation."""
    rules, g = row["rules"], row["generation"]
    local = row["local"]
    towns = deepcopy(local["villages"])
    openings = [0] * len(towns) if g == 1 else previous.get("protected", {}).get("stock")
    if type(openings) is not list or len(openings) != len(towns):
        raise ValueError("missing protected stocks")
    for v, opening in zip(towns, openings, strict=True):
        if type(opening) is not int or opening != v["opening"]:
            raise ValueError("protected and local starting stocks differ")
        v["opening"] = opening

    # Protecting the full capacity is stronger than any ordinary reserve.
    effective = dict(rules, reserve=basin.CAPACITY)
    transfers = basin._allocate(towns, effective, g, True)
    served = sum(t["served"] for t in towns)
    result = dict(
        need=local["need"],
        served=served,
        unmet=local["need"] - served,
        worst=min(100 * t["served"] // t["need"] for t in towns),
        sent=sum(t["sent"] for t in towns),
        learned=local["learned"],
        reused=local["reused"],
        villages=towns,
        transfers=transfers,
    )
    basin.audit(result, effective)
    water_audit.check(result, rules, g, protected=True)
    for v, reference in zip(towns, local["villages"], strict=True):
        if (
            v["captured"] != reference["captured"]
            or v["need"] != reference["need"]
            or v["sent"] > reference["spill"]
            or v["served"] != reference["served"] + v["received"]
            or v["stored"] != reference["stored"]
        ):
            raise ValueError("protected supply or storage invariant failed")
    if served - local["served"] != result["sent"]:
        raise ValueError("gain must equal reused overflow")
    row["protected"] = result
    return {"stock": [v["stored"] for v in towns]}


def summary(report):
    """Summarize a replayed five-way history without averaging away a single shortfall."""
    if report["config"].get("protection") != POLICY:
        raise ValueError("this report has no protected trajectory. Start a new commons run with --protect")
    comparisons = losses = improvements = stock_changes = 0
    totals = dict(local=0, commons=0, protected=0)
    for row in report["timeline"]:
        for name in totals:
            totals[name] += row[name]["served"]
        for v, ref in zip(row["protected"]["villages"], row["local"]["villages"], strict=True):
            comparisons += 1
            losses += v["served"] < ref["served"]
            improvements += v["served"] > ref["served"]
            stock_changes += v["stored"] != ref["stored"]
    return dict(
        policy=POLICY,
        comparisons=comparisons,
        losses=losses,
        improvements=improvements,
        stock_changes=stock_changes,
        supplied=totals,
        gain_vs_local=totals["protected"] - totals["local"],
        difference_vs_commons=totals["protected"] - totals["commons"],
    )
