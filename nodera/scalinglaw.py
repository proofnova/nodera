"""Separate an explored 32-setting development run from an untouched population."""

import csv
import io
from math import fsum, isfinite
from pathlib import Path

from . import adaptation
from .academy import require
from .comparison import _published, _read

PROTOCOL = "da43fb5eb5b2e422d7ad147fd533d5686823fc15"
SOURCES = {k: adaptation.SOURCES[k] for k in ("trees.csv", "abalone.data")}
SOURCES["penguins.csv"] = "f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93"
METHODS = ("local", "transfer", "selected", "continuous", "fixed", "soft")
SIZES = {"abalone": adaptation.SIZES, "penguins": (69, 69, 68, 68, 68)}
COLUMNS = ("domain", "fold", "repeat", "test", *METHODS)
GRID = tuple(
    (p, a, b, t)
    for p in (0.25, 0.5, 0.75, 1)
    for a, b, t in (
        (1000, 1000, 0),
        (0.125, 0.125, 0),
        (0.03, 0.03, 0),
        (0.25, 0.25, 0),
        (0.125, 0.025, 0),
        (1, 0.05, 0),
        (1, 0.5, 0),
        (0.25, 0.125, 1),
    )
)
PRIOR_SHA = "09b90b0dc0d93e98d6e03887db2d0ab9985a995178347c8cb5befbc8991b9ba7"


def stats(rows):
    n = sum(row["test"] for row in rows)

    def mae(name):
        return fsum(r[name] for r in rows) / n

    errors = {k: mae(k) for k in METHODS}
    return dict(predictions=n, mae=errors)


def summarize(rows):
    result = stats(rows)
    folds = [stats([r for r in rows if r["fold"] == i]) for i in range(5)]
    comparisons = {}
    for name in METHODS[:-1]:
        wins = sum(r["soft"] < r[name] for r in rows)
        losses = sum(r["soft"] > r[name] for r in rows)
        comparisons[name] = dict(
            wins=wins,
            losses=losses,
            ties=len(rows) - wins - losses,
            winning_folds=sum(part["mae"]["soft"] < part["mae"][name] for part in folds),
            relative_reduction=1 - result["mae"]["soft"] / result["mae"][name],
        )
    passed = (
        20 * result["mae"]["soft"] <= 19 * result["mae"]["local"]
        and comparisons["local"]["winning_folds"] >= 4
    )
    return dict(
        result,
        observations=result["predictions"] // 20,
        folds=folds,
        comparisons=comparisons,
        threshold_met=passed,
    )


def recount(text, settings, prior):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS)
    previous = list(csv.DictReader(io.StringIO(prior), strict=True))[:100]
    domains = {}
    for name, sizes in SIZES.items():
        rows = []
        for i in range(100):
            r = next(reader, None)
            require(r and None not in r and all(r.values()) and r["domain"] == name)
            for k in ("fold", "repeat", "test"):
                r[k] = int(r[k])
            require(
                (r["fold"], r["repeat"], r["test"]) == (i // 20, i % 20, sizes[i // 20]),
                "incorrect fold or label budget",
            )
            for k in METHODS:
                r[k] = float(r[k])
                require(isfinite(r[k]) and r[k] > 0)
            require(r["selected"] in (r["transfer"], r["local"]))
            if name == "abalone":
                base = previous[i]
                for k in METHODS[:4]:
                    require(r[k] == float(base[k + "_sum"]), "prior comparison changed")
            rows.append(r)
        domains[name] = summarize(rows)
    require(next(reader, None) is None)
    search = csv.reader(io.StringIO(settings), strict=True)
    require(next(search, None) == ["shape", "size_penalty", "shape_penalty", "trim", "mae"])
    selection = {}
    for p in GRID:
        values = next(search, None)
        require(values and len(values) == 5 and tuple(map(float, values[:4])) == p)
        score = float(values[4])
        require(isfinite(score) and score > 0)
        selection[p] = score
    require(next(search, None) is None)
    winner = min(selection, key=selection.get)
    require(winner == (0.5, 1, 0.5, 0))
    require(abs(selection[winner] - domains["abalone"]["mae"]["soft"]) < 1e-10)
    return dict(
        criterion_met=domains["penguins"]["threshold_met"],
        settings=len(selection),
        retrospective_only=domains["abalone"],
        external=domains["penguins"],
    )


def verify(root):
    root = Path(root)
    report = _published(root, "scalinglaw")
    require(report["protocol_commit"] == PROTOCOL and report["sources_sha256"] == SOURCES)
    data = recount(
        _read(root / "scalinglaw/trials.csv", report["trials_sha256"]),
        _read(root / "scalinglaw/settings.csv", report["settings_sha256"]),
        _read(root / "adaptation/trials.csv", PRIOR_SHA),
    )
    require(all(report[k] == v for k, v in data.items()), "inconsistent size model report")
    return data
