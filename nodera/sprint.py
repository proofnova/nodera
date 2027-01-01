"""Produce a replayable workshop ledger using bounded incremental search."""

from . import academy, loom, quick_relay, relay, research
from .academy import require


def build(family, seed, *, reference=False):
    require(
        family in ("layered", "mixed") and type(seed) is int and abs(seed) < 2**53, "invalid workshop or seed"
    )
    workshop, examiner = relay.world(family, seed)
    recipes, counts, sizes = quick_relay.run(workshop, examiner, seed, reference=reference)
    loom.replay(recipes, examiner)
    require(len(recipes) == counts[-1] and sum(sizes) <= 4608)
    return dict(
        version=1,
        family=family,
        seed=seed,
        goal=32,
        solved=len(recipes),
        goal_reached=len(recipes) >= 32,
        attempts=sum(sizes),
        sizes=sizes,
        cumulative=counts,
        cross_society=sum(1 for r in recipes if r["cross"]),
        catalogue_sha256=research.digest(recipes),
        recipes=recipes,
    )


def run(args):
    if args.check:
        require(
            args.family is None and args.seed is None, "replay uses the family and seed from the saved file"
        )
        packet = academy.read(args.check)
        require(type(packet) is dict, "invalid workshop file")
        record = build(packet.get("family"), packet.get("seed"), reference=True)
        require(
            research.digest(record) == research.digest(packet),
            "saved workshop differs from independent rendering",
        )
    else:
        record = build(args.family or "mixed", 42 if args.seed is None else args.seed)
        if args.out:
            academy.save(args.out, record)
    return dict(
        {k: v for k, v in record.items() if k != "recipes"},
        replayed=bool(args.check),
        scope="Single-process workshop. The seed reconstructs the world. Timing is not part of verification.",
    )
