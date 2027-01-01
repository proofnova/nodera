"""Measure the registered incremental policy, or replay it with the original public renderer."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from time import perf_counter_ns

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import frontierclock as audit
from nodera import loom, quick_relay, relay
from nodera.academy import require
from nodera.comparison import _read
from tools import study_elapsed as previous


def check_sources():
    previous.check_sources()
    _read(Path(quick_relay.__file__), audit.POLICY)


def trial(family, seed, arm, *, reference=False):
    if arm == "ledger":
        original = previous.trial(family, seed, "ledger")
        return dict(original, batch_sizes="|".join(["384"] * (original["proposals"] // 384)))
    require(arm == "frontier")
    start = perf_counter_ns()
    ws, judge = relay.world(family, seed)
    books, counts, sizes = quick_relay.run(ws, judge, seed, reference=reference)
    loom.replay(books, judge)
    ns = perf_counter_ns() - start
    digest = hashlib.sha256(json.dumps(books, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(
        elapsed_ns=ns,
        **audit.score(arm, ns, counts, sizes),
        cumulative="|".join(map(str, counts)),
        batch_sizes="|".join(map(str, sizes)),
        catalogue_sha256=digest,
    )


def measure():
    check_sources()
    host = previous.environment()
    for family, seed in (("layered", 110001), ("mixed", 130001)):
        for arm in audit.ARMS:
            trial(family, seed, arm)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=audit.COLUMNS, lineterminator="\n")
    writer.writeheader()
    for i, item in enumerate(audit.schedule(), 1):
        family, seed, pair, position, arm = item
        result = trial(family, seed, arm)
        writer.writerow(
            dict(run=i, family=family, seed=seed, pair=pair, position=position, arm=arm, **result)
        )
    text = buffer.getvalue()
    return text, audit.report(text, host)


def replay(root):
    check_sources()
    published = audit.verify(root)
    text = _read(root / "frontierclock" / "trials.csv", published["trials_sha256"])
    for row in audit.parse(text):
        if row["pair"] == 1:
            fresh = trial(row["family"], row["seed"], row["arm"], reference=True)
            for key in ("cumulative", "batch_sizes", "catalogue_sha256", "reached", "wait", "proposals"):
                require(row[key] == fresh[key], "policy outcome changed with the reference renderer")
    return published


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new directory for fresh timings")
    mode.add_argument("--check", type=Path, help="published reports/frontierclock directory")
    args = parser.parse_args(argv)
    try:
        if args.check:
            require(args.check.name == "frontierclock", "pass the published frontierclock directory")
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
