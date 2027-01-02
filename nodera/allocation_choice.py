"""One binary decision on six items. This worker receives only the public numerical inputs."""

import json
import sys


def choose(weights, values, capacity, target):
    """Standard 0–1 capacity table. Each of the six items may be taken once."""
    if not (
        type(weights) is type(values) is list
        and len(weights) == len(values) == 6
        and all(type(x) is int and 0 < x <= 1000 for x in (*weights, *values, capacity, target))
    ):
        raise ValueError("expected six positive bounded items and two thresholds")
    table = [0] * (capacity + 1)
    for weight, value in zip(weights, values, strict=True):
        for budget in range(capacity, weight - 1, -1):
            table[budget] = max(table[budget], table[budget - weight] + value)
    return "yes" if table[capacity] >= target else "no"


if __name__ == "__main__":
    print(choose(**json.load(sys.stdin)))
