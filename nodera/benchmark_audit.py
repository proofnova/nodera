"""Report each method's position within its own archive, with no pooled intelligence score."""

from itertools import accumulate
from pathlib import Path

from . import decisions, reasoning
from .academy import require
from .comparison import _published


def rank(histogram, hits):
    """Nearest-rank percentiles and strict comparisons from aggregate recorded scores."""
    require(type(histogram) is list and len(histogram) > 1)
    require(all(type(v) is int and v >= 0 for v in histogram))
    n = sum(histogram)
    require(n > 0 and type(hits) is int and 0 <= hits < len(histogram))
    total = sum(k * v for k, v in enumerate(histogram))
    p95 = next(i for i, count in enumerate(accumulate(histogram)) if count * 20 >= 19 * n)
    best = max(i for i, count in enumerate(histogram) if count)
    return dict(
        questions=len(histogram) - 1,
        method_hits=hits,
        records=n,
        human_mean=total / n,
        human_p95=p95,
        human_max=best,
        lower=sum(histogram[:hits]),
        tied=histogram[hits],
        higher=sum(histogram[hits + 1 :]),
        above_mean=hits * n > total,
        above_p95=hits > p95,
        above_max=hits > best,
    )


def verify(root):
    root = Path(root)
    allocation = decisions.verify(root)
    visual = reasoning.verify(root)
    histograms = _published(root, "reasoning")["histograms"]
    results = {
        "allocation_program": {
            k: rank(g["histogram"], g["program_hits"]) for k, g in allocation["groups"].items()
        }
    }
    for method in ("program", "agent"):
        groups = {}
        for k, g in visual["groups"].items():
            row = rank(histograms[k], g[method]["correct"])
            require((row["human_max"], row["human_p95"]) == (g["maximum"], g["p95"]))
            require(
                all(
                    row[field] == g[method]["rows_" + alias]
                    for field, alias in (("lower", "below"), ("higher", "above"), ("tied", "tied"))
                )
            )
            groups[k] = row
        results["matrix_" + method] = groups
    return dict(
        comparisons=results,
        registered=dict(decisions=allocation["criterion_met"], reasoning=visual["criterion_met"]),
        scope="Descriptive ranks within two public archives. Different programs and a separate tool-assisted agent were used. No common time limit, unseen-item guarantee or general intelligence score.",
    )
