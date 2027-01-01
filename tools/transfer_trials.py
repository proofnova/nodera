"""Run the five predictions per episode, passing only examples and JSON lessons."""

import json
from math import log

from nodera import laws
from tools.hidden_worlds import worlds


def packet(rows):
    return dict(train=rows[:8], validation=rows[8:16], queries=[x for x, _ in rows[16:]])


def trial(index, episode):
    source, same, different = (episode[key] for key in ("source", "same", "different"))
    donor = laws.discover(packet(source))
    lesson = json.loads(json.dumps(donor.get("lesson"), allow_nan=False))
    runs = {"source": (source, donor)}
    for tag, rows in [("same", same), ("different", different)]:
        runs[tag] = rows, laws.discover(packet(rows), lesson=lesson)
        runs[tag + "_solo"] = rows, laws.discover(packet(rows))
    # Compare only after collecting all five runs. Abstentions score zero.
    record = {"episode": index, "match": runs["same"][1]["peer"], "mismatch": runs["different"][1]["peer"]}
    for name, (rows, result) in runs.items():
        predictions = result["predictions"]
        answers = [v for _, v in rows[16:]]
        record[name + "_probes"] = result["probes"]
        record[name + "_correct"] = (
            sum(abs(log(y) - log(v)) <= laws.TOLERANCE for y, v in zip(predictions, answers, strict=True))
            if predictions
            else 0
        )
        powers = result.get("lesson", {}).get("powers_twice", [])
        record[name + "_rule"] = "|".join(map(str, powers)) or "abstained"
    return record


def trials(seed):
    return [trial(i, episode) for i, episode in enumerate(worlds(seed), 1)]
