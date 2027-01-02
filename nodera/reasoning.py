"""Offline checks of the precommitted IQ1 choices, item totals and score histograms."""

import hashlib
import hmac
import json
from pathlib import Path

from .academy import loads, require
from .comparison import _published, _read

PLAN = "1c75cb886a3a179515c31822bb6eefd71653b03d"
ADAPTER = "77ffa7878e878f17f3197ead86843a1f29017f7f"
FORECAST = "e21b25b997595e9d63e95a89fecf176aac65a1e4"
SOURCE = "99e3a918c0f3452ea25c38788bfa713b34a49f4370529dc0591cc4fc12ec2743"
SECRET_HASH = "09e8f0c1c94b41d6b725e9d2180476527f00fd47bad81aab85c97f2984bd1423"
WORKSHEET_HASH = "5eab5d417c5d8d5160446efa949eb6807d33eec3f524eaac31499921348b375c"
CHOICES_HASH = "66806c72f9aac9065f8965290f3319ddd9ab98700d2ba86ffe3bf704a10aa52c"
BLOCKS = {"first": (0, 12), "second": (12, 25), "all": (0, 25)}
METHODS = ("program", "agent")
RESPONSES = ("human_correct", "wrong", "missing", "unrecognized")
N = 400


def predictions(root):
    rows = loads(_read(Path(root) / "reasoning" / "predictions.json", CHOICES_HASH))
    require(len(rows) == 25)
    for i, entry in enumerate(rows, 1):
        require(entry["item"] == i and set(entry) == {"item", "pattern", *METHODS})
        require(all(entry[k] in tuple("ABCDEFGH") for k in METHODS))
    return rows


def answer(secret, item):
    """Determine the rank of hidden slot 8 independently of the input adapter."""
    require(1 <= item <= 25)
    values = [hmac.new(secret, f"{item}:{j}".encode(), hashlib.sha256).digest() for j in range(1, 9)]
    return "ABCDEFGH"[sum(digest <= values[-1] for digest in values[:-1])]


def block(items, histogram, choices):
    require(len(items) == len(choices) and len(histogram) == len(items) + 1)
    require(all(type(x) is int and x >= 0 for x in histogram) and sum(histogram) == N)
    hits = sum(row["human_correct"] for row in items)
    require(hits == sum(k * x for k, x in enumerate(histogram)), "question and respondent counts disagree")
    p95 = next(i for i in range(len(histogram)) if sum(histogram[: i + 1]) >= 380)
    highest = max(k for k, v in enumerate(histogram) if v)
    result = dict(items=len(items), human_correct=hits, human_mean=hits / N, p95=p95, maximum=highest)
    for method in METHODS:
        success = sum(q["key"] == a[method] for q, a in zip(items, choices, strict=True))
        result[method] = dict(
            correct=success,
            above_mean=success * N > hits,
            above_p95=success > p95,
            above_maximum=success > highest,
            rows_below=sum(histogram[:success]),
            rows_tied=histogram[success],
            rows_above=sum(histogram[success + 1 :]),
        )
    return result


def summarize(choices, secret, items, histograms, score_discrepancies):
    require(len(secret) == 32 and hashlib.sha256(secret).hexdigest() == SECRET_HASH, "changed shuffle seed")
    require(len(items) == len(choices) == 25 and histograms.keys() == BLOCKS.keys())
    require(type(score_discrepancies) is int and 0 <= score_discrepancies <= N)
    for i, item in enumerate(items, 1):
        require(set(item) == {"item", "key", "repeated_options", *RESPONSES})
        require(item["item"] == i and item["key"] == answer(secret, i), "wrong shuffled key")
        require(type(item["repeated_options"]) is int and 0 <= item["repeated_options"] <= 7)
        require(all(type(item[k]) is int and item[k] >= 0 for k in RESPONSES))
        require(sum(item[k] for k in RESPONSES) == N, "wrong denominator")
    groups = {k: block(items[a:b], histograms[k], choices[a:b]) for k, (a, b) in BLOCKS.items()}
    return dict(
        protocol_commit=PLAN,
        adapter_commit=ADAPTER,
        predictions_commit=FORECAST,
        archive_sha256=SOURCE,
        predictions_sha256=CHOICES_HASH,
        worksheet_sha256=WORKSHEET_HASH,
        shuffle_seed_hex=secret.hex(),
        human_rows=N,
        score_discrepancies=score_discrepancies,
        groups=groups,
        criterion_met=all(g["program"]["above_mean"] for g in groups.values()),
        agent_above_mean_all_blocks=all(g["agent"]["above_mean"] for g in groups.values()),
        matched_time=False,
        items=items,
        histograms=histograms,
    )


def verify(root):
    root = Path(root)
    report = _published(root, "reasoning")
    expected = summarize(
        predictions(root),
        bytes.fromhex(report["shuffle_seed_hex"]),
        report["items"],
        report["histograms"],
        report["score_discrepancies"],
    )
    require(
        json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True), "reasoning report changed"
    )
    return {k: expected[k] for k in ("groups", "criterion_met", "agent_above_mean_all_blocks", "human_rows")}
