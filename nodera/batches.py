"""Audit of one exchange per generation with both search policies."""

from . import elapsed, frontierclock, workers
from .academy import require

PROTOCOL = "abc23b89455695fcc9a0caf514227df055294a13"
BATCH_SHA256 = "c2fc7baae74c3268e9e0c12a3ad8f2d477037edce43ac5f069196ef50619792c"
FAMILIES = {"layered": 270001, "mixed": 280001}
ARMS = ("ledger", "batched")
COLUMNS = workers.COLUMNS


def schedule():
    return workers.schedule(FAMILIES, ARMS)


def score(arm, ns, counts, sizes):
    if arm == "ledger":
        return frontierclock.score(arm, ns, counts, sizes)
    require(arm == "batched" and type(ns) is int and ns > 0)
    require(len(counts) == len(sizes) and 1 <= len(sizes) <= 12 and sizes[0] == 384)
    require(all(1 <= b <= 384 for b in sizes))
    require(all(0 <= n < 32 for n in counts[:-1]) and 0 <= counts[-1] <= 64)
    for i in range(1, len(counts)):
        delta = counts[i] - counts[i - 1]
        require(0 <= delta <= sizes[i])
        require(i == len(counts) - 1 or sizes[i] == 384 or delta > 0, "continued after queue exhaustion")
    reached = counts[-1] >= 32
    miss = not reached or ns > elapsed.LIMIT_NS
    return dict(
        scored_ns=elapsed.LIMIT_NS if miss else ns,
        miss=int(miss),
        reached=int(reached),
        wait=len(sizes) - 1 if reached else 12,
        proposals=sum(sizes),
    )


def parse(text):
    return workers.parse(text, schedule=schedule, score=score)


def report(text, environment):
    return workers.report(
        text,
        environment,
        parse=parse,
        alternative=ARMS[1],
        protocol=PROTOCOL,
        sources={"batched_pool.py": BATCH_SHA256},
    )


def verify(root):
    return workers.verify(root, study="batches", report=report)
