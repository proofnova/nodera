"""Pair all three conditions on one worker group and join only completed runs."""

import json
import math
from dataclasses import fields
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from . import metrics
from .core import Config

CONDITIONS = ("base", "shuffle", "solo")


def partition(seeds: int, shard: int = 0, shards: int = 1) -> list[int]:
    """Return 1-based seeds for one 0-based shard. No shared coordinator or RNG."""
    if any(type(v) is not int for v in (seeds, shard, shards)) or not 0 <= shard < shards <= seeds:
        raise ValueError("expected 0 <= shard < shards <= seeds, all integers")
    return list(range(shard + 1, seeds + 1, shards))


def _check(valid, reason):
    if not valid:
        raise ValueError(reason)


def _read(path):
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    _check(isinstance(data, dict), f"expected a JSON object in {path.name}")
    return data


def _count(value):
    return type(value) is int and value >= 0


def _rate(item):
    hits, n = item["numerator"], item["denominator"]
    _check(_count(hits) and _count(n) and hits <= n, "invalid numerator or denominator")
    _check(item["rate"] == (hits / n if n else None), "inconsistent rate")


def _validate(run, summary, seeds):
    _check(
        run["status"] == "completed" and run["reason"] in ("turn_limit", "budget_exhausted"),
        "run did not finish normally",
    )
    _check(isinstance(run["run_id"], str) and run["run_id"], "missing run ID")
    raw = run["config"]
    _check(set(raw) == {f.name for f in fields(Config)}, "incomplete or unknown configuration")
    config = Config(**raw)
    _check(1 <= config.seed <= seeds, f"seed {config.seed} outside 1..{seeds}")
    _check(
        config.condition in CONDITIONS and not config.disabled and config.policy != "t18",
        "expected a three-condition experiment without extra disabled services",
    )
    for key in ("seed", "condition", "policy"):
        _check(raw[key] == run[key], f"run/config mismatch for {key}")
    for key in (
        "run_id",
        "seed",
        "condition",
        "policy",
        "reason",
        "last_turn",
        "elapsed_seconds",
        "balances",
    ):
        _check(run[key] == summary[key], f"run/summary mismatch for {key}")
    _check(summary["disabled"] == raw["disabled"], "disabled services mismatch")
    _check(math.isfinite(run["elapsed_seconds"]) and run["elapsed_seconds"] >= 0, "invalid elapsed time")
    _check(_count(run["last_turn"]) and 1 <= run["last_turn"] <= config.turns, "invalid final turn")
    if run["reason"] == "turn_limit":
        _check(run["last_turn"] == config.turns, "premature turn limit")
    else:
        _check(summary["remaining"] == 0, "budget not exhausted")

    balances = run["balances"]
    _check(
        config.agents <= len(balances) <= 2 * config.agents and all(map(_count, balances.values())),
        "invalid population or balances",
    )
    _check(
        _count(summary["spent"])
        and sum(balances.values()) == summary["remaining"]
        and summary["spent"] + summary["remaining"] == config.agents * config.budget,
        "inconsistent budget",
    )
    services = summary["services"]
    _check(set(services) == set(metrics.SERVICES), "missing or unknown service")
    for sid, item in services.items():
        _check(item["enabled"] == config.enabled(sid), f"unexpected enablement for {sid}")
        _check(_count(item["cost"]) and _count(item["uses"]), f"invalid totals for {sid}")
        _rate(item["reselected"])
    _check(
        _count(summary["base_cost"])
        and summary["base_cost"] + sum(s["cost"] for s in services.values()) == summary["spent"],
        "inconsistent service costs",
    )
    _check(set(summary["choices"]) == {"forced", "random", "policy"}, "incomplete choice counts")
    _check(set(summary["predictions"]) == {"overall", "sky", "river"}, "incomplete predictions")
    for item in summary["predictions"].values():
        _rate(item)
    for key in ("numerator", "denominator"):
        areas = summary["predictions"]
        _check(areas["overall"][key] == areas["sky"][key] + areas["river"][key], "inconsistent region counts")
    for key in ("engine_version", "policy_version"):
        _check(isinstance(run[key], str) and run[key], f"missing {key}")
    common = {k: v for k, v in raw.items() if k not in ("seed", "condition")}
    return common, run["engine_version"], run["policy_version"]


def _summaries(directories, seeds):
    seen, ids = set(), set()
    reference = None
    for directory in directories:
        part = Path(directory)
        _check(part.is_dir(), f"experiment directory not found: {part}")
        runs = sorted(
            path
            for path in part.iterdir()
            if path.is_dir()
            and any((path / name).exists() for name in ("run.json", "summary.json", "world.sqlite"))
        )
        _check(runs, f"no runs found in {part}")
        for path in runs:
            try:
                run = _read(path / "run.json")
                summary = _read(path / "summary.json")
                config = _validate(run, summary, seeds)
                pair = (run["seed"], run["condition"])
                _check(pair not in seen, f"duplicate seed/condition {pair}")
                _check(run["run_id"] not in ids, f"duplicate run ID {run['run_id']}")
                if reference is None:
                    reference = config
                _check(reference == config, "incompatible configuration or version")
                seen.add(pair)
                ids.add(run["run_id"])
            except (OSError, KeyError, TypeError, AttributeError, ValueError) as exc:
                raise ValueError(f"{path}: {exc}") from exc
            yield summary
    if len(seen) != seeds * len(CONDITIONS):
        absent = (f"{i}/{k}" for i in range(1, seeds + 1) for k in CONDITIONS if (i, k) not in seen)
        raise ValueError(
            f"missing {seeds * len(CONDITIONS) - len(seen)} runs: " + ", ".join(islice(absent, 8))
        )


def merge(directories: list[Path], output: Path, seeds: int) -> None:
    """Read only run metadata and summaries. Publish the comparison as one directory."""
    _check(type(seeds) is int and seeds > 0, "expected a positive seed count")
    _check(directories, "at least one experiment directory is required")
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".nodera-merge-") as scratch:
        # Keep one input summary at a time. The evaluator materializes only CSV rows.
        staging = Path(scratch) / "comparison"
        try:
            metrics.compare(_summaries(directories, seeds), staging)
        except (KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError(f"invalid summary schema: {exc}") from exc
        staging.rename(output)
