"""Measure the two registered discovery policies, or replay outcomes without comparing clocks."""

import argparse
import csv
import hashlib
import io
import json
import platform
import sys
from pathlib import Path
from time import get_clock_info, perf_counter_ns

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import elapsed, ledger, loom, relay
from nodera.academy import require
from nodera.comparison import _read


def check_sources():
    for name, digest in elapsed.SOURCES.items():
        _read(Path(relay.__file__).with_name(name), digest)


def trial(family, seed, arm):
    """Run one independent world. No first-generation work is shared between timers."""
    require(arm in elapsed.ARMS)
    start = perf_counter_ns()
    ws, judge = relay.world(family, seed)
    books, initial = ledger._original(ws, judge, seed, 1, [])
    require(len(initial) == 4 and all(len(batch) == 96 for batch in initial))
    logs = list(map(set, initial))
    counts = [len(books)]
    for g in range(2, 13):
        if len(books) >= 32:
            break
        if arm == "relay":
            relay._rounds(ws, judge, seed, g, books, logs, True, True)
        else:
            books, attempts = ledger._scheduled(ws, judge, seed, g, books, logs, True)
            for seen, batch in zip(logs, attempts, strict=True):
                require(len(batch) == 96)
                seen.update(batch)
        counts.append(len(books))
    loom.replay(books, judge)
    elapsed_ns = perf_counter_ns() - start
    # Only reporting and reproducibility checks occur outside the timed interval.
    digest = hashlib.sha256(json.dumps(books, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(
        elapsed_ns=elapsed_ns,
        **elapsed.score(elapsed_ns, counts),
        cumulative="|".join(map(str, counts)),
        catalogue_sha256=digest,
    )


def environment():
    clock = get_clock_info("perf_counter")
    cpu = platform.processor() or "unreported"
    path = Path("/proc/cpuinfo")
    if path.is_file():
        cpu = next(
            (s.split(":", 1)[1].strip() for s in path.read_text().splitlines() if s.startswith("model name")),
            cpu,
        )
    return dict(
        os=platform.system(),
        machine=platform.machine(),
        cpu=cpu,
        python=platform.python_implementation() + " " + platform.python_version(),
        timer=clock.implementation,
        resolution_ns=round(clock.resolution * 1e9),
        workers=1,
    )


def measure():
    check_sources()
    host = environment()
    for family, seed in (("layered", 110001), ("mixed", 130001)):
        for arm in elapsed.ARMS:
            trial(family, seed, arm)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=elapsed.COLUMNS, lineterminator="\n")
    writer.writeheader()
    for i, item in enumerate(elapsed.schedule(), 1):
        family, seed, pair, position, arm = item
        result = trial(family, seed, arm)
        writer.writerow(
            dict(run=i, family=family, seed=seed, pair=pair, position=position, arm=arm, **result)
        )
    text = buffer.getvalue()
    return text, elapsed.report(text, host)


def replay(root):
    """The second occurrence has identical outcomes, already checked by elapsed.parse."""
    check_sources()
    published = elapsed.verify(root)
    text = _read(root / "elapsed" / "trials.csv", published["trials_sha256"])
    for row in elapsed.parse(text):
        if row["pair"] == 1:
            fresh = trial(row["family"], row["seed"], row["arm"])
            for key in ("cumulative", "catalogue_sha256", "reached", "wait", "proposals"):
                require(row[key] == fresh[key], "policy outcome changed")
    return published


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new directory for fresh timings")
    mode.add_argument("--check", type=Path, help="published reports/elapsed directory")
    args = parser.parse_args(argv)
    try:
        if args.check:
            require(args.check.name == "elapsed", "pass the published elapsed directory")
            summary = replay(args.check.parent)
        else:
            require(not args.out.exists() and not args.out.is_symlink(), "choose a new output directory")
            text, summary = measure()
            args.out.mkdir(parents=True, exist_ok=False)
            (args.out / "trials.csv").write_bytes(text.encode())
            (args.out / "summary.json").write_bytes(
                (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode()
            )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
