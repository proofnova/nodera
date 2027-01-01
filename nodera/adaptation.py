"""Recount the registered recipient decisions from aggregate, paired runs."""

import csv
import hashlib
import io
import json
import math
from pathlib import Path

from . import measurements
from .academy import require
from .comparison import _published, _read

PROTOCOL = "596f59942b0d8861d6a5a5eba3c098f7aea54f0f"
SOURCES = {
    "trees.csv": measurements.SOURCES["trees.csv"],
    "diamonds.csv": measurements.SOURCES["diamonds.csv"],
    "abalone.data": "de37cdcdcaaa50c309d514f248f7c2302a5f1f88c168905eba23fe2fbc78449f",
}
PREVIOUS = "5c69104e9ed3cfa89fca6bf5bdd2deb1df4d854b80da83aa698ffcd551e8712b"
SIZES = (841, 800, 829, 801, 904)
COLUMNS = (
    "domain",
    "fold",
    "repeat",
    "train",
    "test",
    "a",
    "b",
    "peer_a",
    "peer_b",
    "penalty",
    "accepted",
    "local_sum",
    "transfer_sum",
    "selected_sum",
    "linear_sum",
    "continuous_sum",
)


def _metrics(rows, models):
    n = sum(r["test"] for r in rows)
    mae = {name: math.fsum(r[name + "_sum"] for r in rows) / n for name in models}
    return dict(predictions=n, accepted=sum(r["accepted"] for r in rows), mae=mae)


def _comparison(rows, model):
    pairs = [r for r in rows if r[model + "_sum"] != "singular"]
    if not pairs:
        return dict(runs=0, wins=0, ties=0, losses=0)
    wins = sum(r["selected_sum"] < r[model + "_sum"] for r in pairs)
    losses = sum(r["selected_sum"] > r[model + "_sum"] for r in pairs)
    return dict(
        runs=len(pairs),
        wins=wins,
        ties=len(pairs) - wins - losses,
        losses=losses,
        **_metrics(pairs, ("selected", model)),
    )


def summarize(rows):
    new = rows[:100]
    models = ("selected", "local", "transfer")
    main = _metrics(new, models)
    folds = [_metrics([r for r in new if r["fold"] == i], models) for i in range(5)]
    wins = sum(f["mae"]["selected"] < f["mae"]["local"] for f in folds)
    comparisons = {k: _comparison(new, k) for k in ("local", "transfer", "continuous")}
    retro = {}
    for name in measurements.DOMAINS:
        block = _metrics([r for r in rows[100:] if r["domain"] == name], (*models, "linear"))
        mae = block["mae"]
        block["met"] = mae["selected"] < mae["linear"] and mae["selected"] <= 1.1 * mae["local"]
        retro[name] = block
    return dict(
        criterion_met=main["mae"]["selected"] <= 0.95 * main["mae"]["local"] and wins >= 4,
        abalone=dict(
            rows=4175,
            groups=1754,
            excluded=2,
            labels_per_run=8,
            runs=100,
            folds=folds,
            winning_folds=wins,
            comparisons=comparisons,
            singular=100 - comparisons["continuous"]["runs"],
            **main,
        ),
        repair_met=all(v["met"] for v in retro.values()),
        retrospective=retro,
    )


def recount(text, previous):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS, "wrong columns")
    prior = list(csv.DictReader(io.StringIO(previous), strict=True))
    require(len(prior) == 10)
    rows = []
    for i in range(110):
        row = next(reader, None)
        require(row and tuple(row) == COLUMNS and None not in row.values(), "missing run")
        for key in ("fold", "repeat", "train", "test", "accepted"):
            row[key] = int(row[key])
        if i < 100:
            fold, repeat = divmod(i, 20)
            require((row["domain"], row["fold"], row["repeat"]) == ("abalone", fold, repeat), "wrong repeat")
            require(row["train"] == 8 and row["test"] == SIZES[fold], "wrong sample size")
            require(row["linear_sum"] == "" and row["continuous_sum"])
        else:
            original = prior[i - 100]
            require(row["repeat"] == -1 and row["continuous_sum"] == "")
            for k in (
                "domain",
                "fold",
                "train",
                "test",
                "a",
                "b",
                "peer_a",
                "peer_b",
                "local_sum",
                "transfer_sum",
                "linear_sum",
            ):
                require(str(row[k]) == original[k], "changed prior fold")
        for k in (
            "a",
            "b",
            "peer_a",
            "peer_b",
            "penalty",
            "local_sum",
            "transfer_sum",
            "selected_sum",
            "linear_sum",
            "continuous_sum",
        ):
            if (k == "linear_sum" and i < 100) or (
                k == "continuous_sum" and (i >= 100 or row[k] == "singular")
            ):
                continue
            value = float(row[k])
            require(math.isfinite(value) and (not k.endswith("_sum") or value >= 0))
            row[k] = value
        for prefix in ("", "peer_"):
            powers = (row[prefix + "a"], row[prefix + "b"])
            require(any(powers) and all(2 * p in range(-6, 7) for p in powers))
        if 0 < i < 100:
            require(all(row[k] == rows[0][k] for k in ("peer_a", "peer_b")), "changed donor")
        require(row["accepted"] == int(row["penalty"] <= 4), "wrong decision")
        require(
            row["selected_sum"] == row["transfer_sum" if row["accepted"] else "local_sum"], "wrong selection"
        )
        if (row["a"], row["b"]) == (row["peer_a"], row["peer_b"]):
            require(row["penalty"] == 0 and row["transfer_sum"] == row["local_sum"])
        rows.append(row)
    require(next(reader, None) is None, "extra run")
    return summarize(rows)


def report(text, root):
    prior = _read(Path(root) / "measurements" / "trials.csv", PREVIOUS)
    return dict(
        protocol_commit=PROTOCOL,
        sources_sha256=SOURCES,
        prior_trials_sha256=PREVIOUS,
        trials_sha256=hashlib.sha256(text.encode()).hexdigest(),
        **recount(text, prior),
    )


def verify(root):
    """Verify pooled row weights, run choices and the exact original retrospective folds."""
    root = Path(root)
    saved = _published(root, "adaptation")
    text = _read(root / "adaptation" / "trials.csv", saved["trials_sha256"])
    calculated = report(text, root)
    require(json.dumps(calculated, sort_keys=True) == json.dumps(saved, sort_keys=True), "changed study")
    return calculated
