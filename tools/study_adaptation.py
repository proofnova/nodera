"""Replay the eight-label recipient study from three digest-checked local files."""

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import adaptation as audit
from nodera import adaptive, laws, measurements
from nodera.academy import require
from tools import study_measurements as prior


def grouped(text):
    """Group by dimensions alone, retaining input order inside each group."""
    groups = {}
    for row in csv.reader(io.StringIO(text), strict=True):
        length, diameter, height, weight = map(float, row[1:5])
        if height == 0:
            continue
        require(all(math.isfinite(v) and v > 0 for v in (length, diameter, height, weight)))
        x = round((length + diameter) / 2, 4), height
        pair = f"{x[0]:.4f},{x[1]:.4f}"
        groups.setdefault(pair, []).append((x, weight))
    return groups


def splits(groups):
    def digest(key):
        return hashlib.sha256(key.encode("ascii")).digest()

    order = sorted(groups, key=digest)
    for fold in range(5):
        held = order[fold::5]
        test = [row for key in held for row in groups[key]]
        available = groups.keys() - set(held)
        for repeat in range(20):
            selected = sorted(available, key=lambda key: digest(f"{repeat}|{key}"))[:8]
            yield fold, repeat, [groups[k][0] for k in selected], test


def score(name, fold, repeat, train, test, peer):
    choice = adaptive.choose(train, peer)
    local = choice["local"]

    def error(predict):
        return math.fsum(abs(predict(x) - y) for x, y in test)

    local_sum = error(lambda x: laws.predict(local, choice["local_scale"], x))
    transfer_sum = error(lambda x: laws.predict(peer, choice["peer_scale"], x))
    linear = continuous = ""
    if name == "abalone":
        try:
            model = prior.regression(train, logarithmic=True)
        except ValueError:
            continuous = "singular"
        else:
            continuous = error(model)
    else:
        linear = error(prior.regression(train, logarithmic=False))
    return dict(
        domain=name,
        fold=fold,
        repeat=repeat,
        train=len(train),
        test=len(test),
        a=local[0] / 2,
        b=local[1] / 2,
        peer_a=peer[0] / 2,
        peer_b=peer[1] / 2,
        penalty=choice["penalty"],
        accepted=int(choice["accepted"]),
        local_sum=local_sum,
        transfer_sum=transfer_sum,
        selected_sum=transfer_sum if choice["accepted"] else local_sum,
        linear_sum=linear,
        continuous_sum=continuous,
    )


def evaluate(raw):
    def read(name):
        return prior._source(raw / name, audit.SOURCES[name])

    samples = {name: list(prior.observations(name, read(name + ".csv"))) for name in measurements.DOMAINS}
    groups = grouped(read("abalone.data"))
    require(len(groups) == 1754 and sum(map(len, groups.values())) == 4175)
    donor = laws.best(samples["trees"])[0]
    for fold, repeat, train, test in splits(groups):
        yield score("abalone", fold, repeat, train, test, donor)

    # Recreate the original folds from inputs, before consulting any published errors.
    folds = {k: prior.partition(v) for k, v in samples.items()}
    for i in range(5):
        train = {k: [row for j, f in enumerate(v) if j != i for row in f] for k, v in folds.items()}
        for name, peer in (measurements.DOMAINS, measurements.DOMAINS[::-1]):
            yield score(name, i, -1, train[name], folds[name][i], laws.best(train[peer])[0])


def generate(raw):
    rows = list(evaluate(raw))
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=audit.COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: format(v, ".12g") if isinstance(v, float) else v for k, v in row.items()})
    text = stream.getvalue()
    summary = audit.report(text, Path(__file__).resolve().parents[1] / "reports")
    full = audit.summarize(rows)
    for key in ("criterion_met", "repair_met"):
        require(summary[key] == full[key], "rounding changed decision")
    return {
        "trials.csv": text.encode(),
        "summary.json": (json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--raw", required=True, type=Path, help="folder with abalone.data, trees.csv, diamonds.csv"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path)
    mode.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(args.raw)
        if args.check:
            for name, data in files.items():
                prior._source(args.check / name, hashlib.sha256(data).hexdigest())
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, data in files.items():
                with (args.out / name).open("xb") as handle:
                    handle.write(data)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    summary = json.loads(files["summary.json"])
    print(json.dumps({k: summary[k] for k in ("criterion_met", "repair_met")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
