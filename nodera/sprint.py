"""Produce a replayable workshop ledger using bounded incremental search."""

from . import academy, loom, quick_relay, relay, research
from .academy import require


def build(family, seed, *, reference=False, batched=False):
    require(
        family in ("layered", "mixed") and type(seed) is int and abs(seed) < 2**53, "invalid workshop or seed"
    )
    workshop, examiner = relay.world(family, seed)
    if batched:
        from . import batched_pool, worker_pool

        if reference:
            recipes, counts, sizes, _, _ = batched_pool.run(None, workshop, examiner, seed, "batched")
        else:
            with worker_pool.pool() as renderers:
                recipes, counts, sizes, _, _ = batched_pool.run(
                    renderers, workshop, examiner, seed, "batched"
                )
    else:
        recipes, counts, sizes = quick_relay.run(workshop, examiner, seed, reference=reference)
    loom.replay(recipes, examiner)
    require(len(recipes) == counts[-1] and sum(sizes) <= 4608)
    return dict(
        version=2 if batched else 1,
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
    batched = getattr(args, "batched", False)
    if args.check:
        require(not batched, "replay uses the method from the saved file")
        require(
            args.family is None and args.seed is None, "replay uses the family and seed from the saved file"
        )
        packet = academy.read(args.check)
        require(type(packet) is dict, "invalid workshop file")
        require(type(packet.get("version")) is int and packet["version"] in (1, 2), "unknown sprint version")
        batched = packet["version"] == 2
        record = build(packet.get("family"), packet.get("seed"), reference=True, batched=batched)
        require(
            research.digest(record) == research.digest(packet),
            "saved workshop differs from independent rendering",
        )
    else:
        record = build(args.family or "mixed", 42 if args.seed is None else args.seed, batched=batched)
        if args.out:
            academy.save(args.out, record)
    return dict(
        {k: v for k, v in record.items() if k != "recipes"},
        replayed=bool(args.check),
        scope="Four-worker batch policy. Replay checks each proposal locally without measuring time."
        if batched
        else "Single-process workshop. The seed reconstructs the world. Timing is not part of verification.",
    )
