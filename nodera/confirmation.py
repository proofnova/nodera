"""Fixed-size replication of relay speed on fresh seeds with a frozen simulator."""

import hashlib
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path
from tempfile import TemporaryDirectory

from . import academy, relay, research
from .academy import require

PROTOCOL = "14230e0658c671497e1c349affa9921158017fb0"
ENGINE = "47fdee278d11d60a8dc542e385849cb56c4fbc0de42cf5fd896abdec615bd877"
BLOCKS = (("layered", 110001), ("layered", 120001), ("mixed", 130001), ("mixed", 140001))
SIZE = 256
FAMILY_SIZE = 16


def _engine_check():
    source = Path(relay.__file__).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(source).hexdigest() == ENGINE, "relay source differs from the frozen study")


def _block(family, start, rows):
    require([r["seed"] for r in rows] == list(range(start, start + SIZE)), "missing or reordered seed")
    for r in rows:
        require(r.keys() == {"seed", *relay.PRIMARY})
        require(len({r[a]["solved"][0] for a in relay.PRIMARY}) == 1, "unequal starting scores")
        for a in relay.PRIMARY:
            d = r[a]
            solved = d["solved"]
            require(len(solved) == 12 and sorted(solved) == solved and 0 <= solved[0] <= solved[-1] <= 64)
            require(
                d["wait"] == next((g for g, n in enumerate(solved) if n >= 32), 12), "inconsistent milestone"
            )
            require(0 <= d["repeats"] <= 4608 - solved[-1])
    arms = {}
    for arm in relay.PRIMARY:
        waits = [r[arm]["wait"] for r in rows]
        arms[arm] = dict(
            mean_wait=sum(waits) / SIZE,
            misses=waits.count(12),
            mean_final_solved=sum(r[arm]["solved"][-1] for r in rows) / SIZE,
            mean_repeats=sum(r[arm]["repeats"] for r in rows) / SIZE,
        )
    comparisons = {}
    for control in relay.CONTROLS:
        pairs = [(r[control]["wait"], r["relay"]["wait"]) for r in rows]
        metrics = research.paired(pairs, "lower", FAMILY_SIZE)
        # Keep the 0.10 generation decision exact, including ties and misses.
        enough = 10 * sum(c - r for c, r in pairs) >= SIZE
        misses_ok = arms["relay"]["misses"] <= arms[control]["misses"]
        comparisons[control] = dict(
            **metrics,
            minimum_gain_met=enough,
            misses_not_increased=misses_ok,
            passes=metrics["result"] == "supports" and enough and misses_ok,
        )
    return dict(
        family=family,
        first_seed=start,
        arms=arms,
        comparisons=comparisons,
        criterion_met=all(x["passes"] for x in comparisons.values()),
        observations=rows,
    )


def summarize(batches):
    require(tuple((family, start) for family, start, _ in batches) == BLOCKS, "incorrect holdout blocks")
    cohorts = [_block(*batch) for batch in batches]
    return dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        engine_sha256=ENGINE,
        threshold=0.05 / FAMILY_SIZE,
        minimum_mean_gain=0.1,
        criterion_met=all(c["criterion_met"] for c in cohorts),
        cohorts=cohorts,
    )


def _bytes(report):
    return relay._table(report, relay.PRIMARY)


def summary(report):
    return dict(
        report,
        trials_sha256=hashlib.sha256(_bytes(report)).hexdigest(),
        cohorts=[{k: v for k, v in c.items() if k != "observations"} for c in report["cohorts"]],
    )


def load(directory):
    """Recompute decisions and binding to the published records. Does not rerun the simulator."""
    path = Path(directory)
    raw, batches = relay.read_trials(path, BLOCKS, SIZE, relay.PRIMARY)
    report = summarize(batches)
    require(_bytes(report) == raw, "noncanonical holdout rows")
    require(
        research.digest(summary(report)) == research.digest(academy.read(path / "summary.json")),
        "holdout observations or decisions changed",
    )
    return report


def publish(report, directory):
    _engine_check()
    path = Path(directory)
    require(not path.exists() and not path.is_symlink(), "choose a new confirmation directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / "confirmation"
        stage.mkdir()
        (stage / "trials.csv").write_bytes(_bytes(report))
        academy.save(stage / "summary.json", summary(report))
        require(research.digest(load(stage)) == research.digest(report), "inconsistent holdout")
        stage.rename(path)


def run(jobs, out=None, check=None):
    require(type(jobs) is int and 1 <= jobs <= 16, "expected 1..16 workers")
    require((out is None) != (check is None))
    _engine_check()
    if out is not None:
        require(not Path(out).exists(), "choose a new confirmation directory")
    expected = load(check) if check is not None else None
    batches = []
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for family, start in BLOCKS:
            trials = pool.map(
                relay.simulate, repeat(family, SIZE), range(start, start + SIZE), repeat(True, SIZE)
            )
            batches.append((family, start, list(trials)))
    report = summarize(batches)
    if expected is not None:
        require(research.digest(expected) == research.digest(report), "holdout differs from a fresh replay")
    else:
        publish(report, out)
    return summary(report)
