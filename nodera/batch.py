"""Pair conditions by seed. Validate and merge using a bounded in-memory working set."""

import ctypes
import errno
import json
import math
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import fields
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from . import metrics
from .core import SERVICE, Config

CONDITIONS = ("base", "shuffle", "solo")


def seed_range(seeds: int, shard: int = 0, shards: int = 1) -> range:
    """Return 1-based seeds for one 0-based shard. No shared coordinator or RNG."""
    if any(type(v) is not int for v in (seeds, shard, shards)) or not 0 <= shard < shards <= seeds:
        raise ValueError("expected 0 <= shard < shards <= seeds, all integers")
    return range(shard + 1, seeds + 1, shards)


def partition(seeds: int, shard: int = 0, shards: int = 1) -> list[int]:
    """Materialize a partition for callers that need the legacy list API."""
    return list(seed_range(seeds, shard, shards))


def _check(valid, reason):
    if not valid:
        raise ValueError(reason)


def _unique(pairs):
    record = dict(pairs)
    _check(len(record) == len(pairs), "duplicate JSON key")
    return record


def _number(value):
    _check(type(value) in (int, float) and math.isfinite(value), "invalid numeric value")
    return value


def _read(path):
    _check(path.is_file(), f"missing file {path}")
    with path.open(encoding="utf-8") as file:
        data = json.load(
            file,
            object_pairs_hook=_unique,
            parse_constant=_number,
            parse_float=lambda token: _number(float(token)),
        )
    _check(isinstance(data, dict), f"expected a JSON object in {path.name}")
    return data


def _count(value):
    return type(value) is int and value >= 0


def _rate(item):
    hits, n = item["numerator"], item["denominator"]
    _check(_count(hits) and _count(n) and hits <= n, "invalid numerator or denominator")
    _check((_number(item["rate"]) == hits / n) if n else item["rate"] is None, "inconsistent rate")


def _validate_totals(summary, config, population):
    services = summary["services"]
    _check(set(services) == set(metrics.SERVICES), "missing or unknown service")
    choices = summary["choices"]
    _check(set(choices) == {"forced", "random", "policy"}, "incomplete choice counts")
    actions = summary["actions"]
    _check(set(actions) <= SERVICE.keys(), "unknown action")
    for counts in (choices, actions, summary["rejections"]):
        _check(all(map(_count, counts.values())), "invalid action counts")
    decisions = sum(choices.values())
    _check(
        decisions == sum(actions.values()) + sum(summary["rejections"].values()), "inconsistent action counts"
    )
    _check(
        config.agents * summary["last_turn"] <= decisions <= population * summary["last_turn"],
        "inconsistent decision count",
    )
    for sid, item in services.items():
        _check(item["enabled"] is config.enabled(sid), f"unexpected enablement for {sid}")
        for key in ("cost", "uses", "users", "opportunities", "agents_with_opportunity"):
            _check(_count(item[key]), f"invalid totals for {sid}")
        _check(item["users"] <= min(item["uses"], population), f"invalid user count for {sid}")
        _check(
            item["uses"] == sum(n for act, n in actions.items() if SERVICE[act] == sid),
            f"inconsistent action totals for {sid}",
        )
        _check(item["enabled"] or item["uses"] == item["cost"] == 0, f"disabled service used: {sid}")
        _rate(item["reselected"])
    _check(
        _count(summary["base_cost"])
        and summary["base_cost"] + sum(s["cost"] for s in services.values()) == summary["spent"],
        "inconsistent service costs",
    )
    areas = summary["predictions"]
    _check(set(areas) == {"overall", "sky", "river"}, "incomplete predictions")
    for item in areas.values():
        _rate(item)
    for key in ("numerator", "denominator"):
        _check(areas["overall"][key] == areas["sky"][key] + areas["river"][key], "inconsistent region counts")


def _validate_metrics(summary):
    signals = summary["signals"]
    actual, shuffled = signals["actual"], signals["shuffled"]
    _rate(actual)
    _rate(shuffled)
    n = actual["denominator"]
    _check(
        n == shuffled["denominator"] and _count(signals["delivered"]) and n <= signals["delivered"],
        "inconsistent paired signal data",
    )
    delta = signals["delta"]
    expected = (actual["numerator"] - shuffled["numerator"]) / n if n else None
    _check(math.isclose(_number(delta), expected, abs_tol=1e-12) if n else delta is None, "invalid delta")
    works = summary["works"]
    _check(
        _count(works["count"]) and _count(works["listens"]) and works["listens"] == len(works["learning"]),
        "invalid work totals",
    )
    _rate(works["new_variations"])
    _rate(works["repetition"])
    exchange = summary["exchange"]
    _check(
        set(exchange) == {"answered_works", "author_listens", "distinct_roots"}
        and all(map(_count, exchange.values())),
        "invalid exchange totals",
    )
    continuity = summary["continuity"]
    _check(_count(continuity["duplicate_deliveries"]), "invalid duplicate deliveries")
    _rate(continuity["preservation"])
    _rate(continuity["rollback"])
    _check(set(summary["assistance"]) == {"dejavu", "mirror", "instinct"}, "incomplete assistance data")
    for tool in summary["assistance"].values():
        _rate(tool["repeated_failures"])


def validate_summary(run, summary, seeds):
    """Check one exported pair and return its configuration/version comparison key."""
    try:
        return _validate(run, summary, seeds)
    except (KeyError, AttributeError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError(f"invalid run or summary schema: {exc}") from exc


def _validate(run, summary, seeds):
    _check(
        run["status"] == "completed" and run["reason"] in ("turn_limit", "budget_exhausted"),
        "run did not finish normally",
    )
    ident = run["run_id"]
    _check(
        isinstance(ident, str)
        and ident
        and ident.isprintable()
        and ident == ident.strip()
        and ident[0] not in "=+-@"
        and ident not in (".", "..")
        and "/" not in ident
        and "\\" not in ident,
        "invalid run ID",
    )
    raw = run["config"]
    _check(set(raw) == {f.name for f in fields(Config)}, "incomplete or unknown configuration")
    config = Config(**raw)
    _check(_count(seeds) and 1 <= config.seed <= seeds, f"seed {config.seed} outside 1..{seeds}")
    _check(
        config.condition in CONDITIONS
        and isinstance(config.disabled, (tuple, list))
        and not config.disabled
        and config.policy != "t18",
        "expected a three-condition experiment without extra disabled services",
    )
    _number(config.seconds)
    _number(config.epsilon)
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
    _check(summary["disabled"] == list(config.disabled), "disabled services mismatch")
    for record in (run, summary):
        _check(_number(record["elapsed_seconds"]) >= 0, "invalid elapsed time")
        _check(
            _count(record["seed"])
            and _count(record["last_turn"])
            and 1 <= record["last_turn"] <= config.turns,
            "invalid seed or final turn",
        )
        _check(all(map(_count, record["balances"].values())), "invalid balances")
    if run["reason"] == "turn_limit":
        _check(run["last_turn"] == config.turns, "premature turn limit")
    else:
        _check(summary["remaining"] == 0, "budget not exhausted")
    balances = run["balances"]
    _check(config.agents <= len(balances) <= 2 * config.agents, "invalid population")
    _check(
        _count(summary["spent"])
        and _count(summary["remaining"])
        and sum(balances.values()) == summary["remaining"]
        and summary["spent"] + summary["remaining"] == config.agents * config.budget,
        "inconsistent budget",
    )
    _validate_totals(summary, config, len(balances))
    _validate_metrics(summary)
    for key in ("engine_version", "policy_version"):
        _check(isinstance(run[key], str) and run[key].strip(), f"missing {key}")
    common = {k: v for k, v in raw.items() if k not in ("seed", "condition")}
    return common, run["engine_version"], run["policy_version"]


def _manifest(path, seeds):
    if not path.exists() and not path.is_symlink():
        return None  # Original experiment directories had no manifest.
    info = _read(path)
    for key in ("format", "seeds", "shard", "shards", "agents", "turns", "total", "completed"):
        _check(_count(info[key]), f"invalid experiment {key}")
    _check(info["format"] == 1 and info["status"] == "completed", "experiment not complete or unknown format")
    _check(
        info["backend"] in ("sqlite", "postgres") and info["seeds"] == seeds, "wrong backend or seed count"
    )
    _check(re.fullmatch("[0-9a-fA-F]{32}", info["experiment_id"]), "invalid experiment ID")
    assigned = seed_range(seeds, info["shard"], info["shards"])
    _check(info["total"] == info["completed"] == len(assigned) * len(CONDITIONS), "incomplete experiment")
    return info


def _run_paths(part):
    # Path.iterdir() may materialize every directory entry on recent Python versions.
    with os.scandir(part) as entries:
        for entry in entries:
            if entry.name == ".attempts" or not entry.is_dir(follow_symlinks=False):
                continue
            path = Path(entry.path)
            if any((path / name).exists() for name in ("run.json", "summary.json", "world.sqlite")):
                yield path


def _index(db, run):
    pair = (run["seed"], CONDITIONS.index(run["condition"]))
    try:
        db.execute("INSERT INTO seen VALUES(?,?,?)", (*pair, run["run_id"]))
    except sqlite3.IntegrityError as exc:
        if db.execute("SELECT 1 FROM seen WHERE seed=? AND slot=?", pair).fetchone():
            raise ValueError(f"duplicate seed/condition {run['seed']}/{run['condition']}") from exc
        raise ValueError(f"duplicate run ID {run['run_id']}") from exc


def _missing(db, seeds):
    # Walk the ordered on-disk key index once. A large hole costs only the
    # requested number of examples, even if entire machines are missing.
    width, cursor = len(CONDITIONS), 0
    for seed, slot in db.execute("SELECT seed,slot FROM seen ORDER BY seed,slot"):
        position = (seed - 1) * width + slot
        yield from range(cursor, position)
        cursor = position + 1
    yield from range(cursor, seeds * width)


def _summaries(directories, seeds, db):
    db.execute("PRAGMA cache_size=-1024")
    db.execute("PRAGMA temp_store=FILE")
    db.execute(
        "CREATE TABLE seen(seed INTEGER, slot INTEGER, run_id TEXT NOT NULL UNIQUE, "
        "PRIMARY KEY(seed,slot)) WITHOUT ROWID"
    )
    reference = None
    total = 0
    for directory in directories:
        part = Path(directory)
        _check(part.is_dir(), f"experiment directory not found: {part}")
        manifest_path = part / "experiment.json"
        path = manifest_path
        try:
            info = _manifest(manifest_path, seeds)
            count = 0
            for path in _run_paths(part):
                run = _read(path / "run.json")
                summary = _read(path / "summary.json")
                key = validate_summary(run, summary, seeds)
                if info:
                    _check(
                        (run["seed"] - 1) % info["shards"] == info["shard"], "run belongs to another shard"
                    )
                    expected = f"{run['seed']:02}-{run['condition']}-{info['experiment_id']}"
                    _check(path.name == run["run_id"] == expected, "run ID does not match experiment")
                    _check(
                        info["engine_version"] == run["engine_version"]
                        and info["backend"] == run["backend"]
                        and all(info[k] == run["config"][k] for k in ("turns", "agents"))
                        and all(info[k] == run["config"][k] for k in ("seconds", "memory_mib") if k in info),
                        "experiment configuration mismatch",
                    )
                if reference is None:
                    reference = key
                _check(reference == key, "incompatible configuration or version")
                _index(db, run)
                count += 1
                yield summary
            _check(count, f"no runs found in {part}")
            path = manifest_path
            if info:
                _check(count == info["total"], f"missing {info['total'] - count} runs in {part}")
            _check(info == _manifest(manifest_path, seeds), "experiment changed during merge")
            total += count
        except (
            OSError,
            KeyError,
            TypeError,
            AttributeError,
            ValueError,
            OverflowError,
            RecursionError,
        ) as exc:
            raise ValueError(f"{path}: {exc}") from exc
    _check(total, "at least one experiment directory is required")
    if total != seeds * len(CONDITIONS):
        absent = (
            f"{i // len(CONDITIONS) + 1}/{CONDITIONS[i % len(CONDITIONS)]}"
            for i in islice(_missing(db, seeds), 8)
        )
        raise ValueError(f"missing {seeds * len(CONDITIONS) - total} runs: " + ", ".join(absent))


def _publish(staging, output):
    """Linux renameat2 refuses an existing target, including an empty directory."""
    libc = ctypes.CDLL(None, use_errno=True)
    if not hasattr(libc, "renameat2"):
        raise OSError(errno.ENOTSUP, "atomic no-replace directory rename is unavailable", str(output))
    rename = libc.renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    at_fdcwd, rename_noreplace = -100, 1
    if rename(at_fdcwd, os.fsencode(staging), at_fdcwd, os.fsencode(output), rename_noreplace):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(output))


def merge(directories: list[Path], output: Path, seeds: int) -> None:
    """Read immutable metadata and summaries. Publish the comparison as one directory."""
    _check(type(seeds) is int and seeds > 0, "expected a positive seed count")
    _check(directories, "at least one experiment directory is required")
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".nodera-merge-") as scratch:
        staging = Path(scratch) / "comparison"
        try:
            with closing(sqlite3.connect(Path(scratch) / "seen.sqlite")) as db:
                metrics.compare(_summaries(directories, seeds, db), staging)
        except sqlite3.Error as exc:
            raise ValueError(f"merge index failure: {exc}") from exc
        _publish(staging, output)
