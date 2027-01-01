"""Keep the two question-visibility conditions distinct and compare task by task."""

from pathlib import Path

from . import blindfold
from .academy import require
from .attempt_bounds import _rows
from .comparison import _published


def summarize(rows, earlier, bounds):
    stats = blindfold.summarize(rows, bounds)
    require(len(earlier) == 24 and sum(int(r["first"]) for r in earlier) == 14)
    won = []
    lost = []
    for now, before in zip(rows, earlier, strict=True):
        require(all(str(now[k]) == str(before[k]) for k in ("task", "label", "author", "inputs")))
        if int(now["first"]) > int(before["first"]):
            won.append(now["task"])
        elif int(now["first"]) < int(before["first"]):
            lost.append(now["task"])
    # No fresh population draw in this comparison.
    stats.pop("above_floor_95_of_74")
    stats["human_and_task_thresholds_met"] = stats["criterion_met"]
    stats["gain_met"] = len(won) - len(lost) >= 3
    stats["criterion_met"] = stats["criterion_met"] and stats["gain_met"]
    return dict(**stats, won=won, lost=lost, tied=24 - len(won) - len(lost), net=len(won) - len(lost))


def verify(root):
    root = Path(root)
    before = _published(root, "blindfold")
    after = _published(root, "paired")
    archive = _published(root, "bounds")
    require(after["bounds_sha256"] == before["bounds_sha256"] == archive["trials_sha256"])
    require(after["prior_trials_sha256"] == before["trials_sha256"])
    rows = _rows(root, "paired", after)
    for r in rows:
        responses = r["responses"].split("|")
        require(int(r["fit"]) == int(responses != ["-"]))
        require(int(r["covered"]) == int(all(s == "grid" for s in responses)))
        if r["fit"] == "1":
            require(
                all(h == "0" or s == "grid" for h, s in zip(r["hits"].split("|"), responses, strict=True))
            )
    stats = summarize(rows, _rows(root, "blindfold", before), _rows(root, "bounds", archive))
    require(all(after[k] == v for k, v in stats.items()), "paired results changed")
    return stats
