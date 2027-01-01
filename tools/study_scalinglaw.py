"""Reproduce the model selection table and independent external comparison."""

import argparse
import csv
import hashlib
import io
import json
import sys
from math import exp, fsum, isfinite, log, sqrt
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import laws, size_model
from nodera import scalinglaw as audit
from nodera.academy import require
from nodera.comparison import _read
from tools import study_adaptation as earlier
from tools import study_measurements as sources

ROOT = Path(__file__).resolve().parents[1]


def penguins(text):
    groups = {}
    for row in csv.DictReader(io.StringIO(text), strict=True):
        values = [row[k] for k in ("flipper_length_mm", "bill_length_mm", "bill_depth_mm", "body_mass_g")]
        if "NA" in values:
            continue
        x, a, b, y = map(float, values)
        require(all(v > 0 and isfinite(v) for v in (x, a, b, y)))
        h = round(sqrt(a * b), 8)
        groups.setdefault(f"{x:.8f},{h:.8f}", []).append(((x, h), y))
    return groups


def measure(name, groups, donor):
    powers = tuple(v / 2 for v in donor)
    statistics = {setting: [] for setting in audit.GRID}
    results = []
    for fold, repeat, train, test in earlier.splits(groups):
        base = earlier.score("abalone", fold, repeat, train, test, donor)
        require(base["continuous_sum"] != "singular", "singular fit requires separate matched-run reporting")
        row = dict(domain=name, fold=fold, repeat=repeat, test=len(test))
        for method in audit.METHODS[:4]:
            row[method] = base[method + "_sum"]
        logged = [(log(x), log(h / x), y) for (x, h), y in test]

        def total(model):
            size, shape, scale = model
            return fsum(abs(exp(scale + size * u + shape * v) - y) for u, v, y in logged)

        fixed = laws.calibrate(train, (5, 1))
        row["fixed"] = total((3, 0.5, fixed))
        row["soft"] = total(size_model.fit(train, powers))
        if name == "abalone":
            for setting, errors in statistics.items():
                center, a, b, trim = setting
                prior = (3 - 2 * center, 2 * center)
                errors.append(total(size_model.fit(train, prior, shrink=(a, b), trim=trim)))
        results.append(row)
    return results, statistics


def dump(columns, rows):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([format(v, ".12g") if type(v) is float else v for v in row])
    return stream.getvalue()


def generate(raw):
    def source(name):
        return sources._source(raw / name, audit.SOURCES[name])

    donor = laws.best(list(sources.observations("trees", source("trees.csv"))))[0]
    require(donor == (4, 2), "changed donor")
    development, grid = measure("abalone", earlier.grouped(source("abalone.data")), donor)
    external, _ = measure("penguins", penguins(source("penguins.csv")), donor)
    trials = dump(audit.COLUMNS, ([row[k] for k in audit.COLUMNS] for row in development + external))
    settings = dump(
        ["shape", "size_penalty", "shape_penalty", "trim", "mae"],
        [(*p, fsum(values) / 83500) for p, values in grid.items()],
    )
    calculated = audit.recount(
        trials, settings, _read(ROOT / "reports/adaptation/trials.csv", audit.PRIOR_SHA)
    )
    for rows, key in ((development, "retrospective_only"), (external, "external")):
        full = audit.summarize(rows)
        require(full["threshold_met"] == calculated[key]["threshold_met"], "rounding changed a decision")
        for name, comp in full["comparisons"].items():
            match = calculated[key]["comparisons"][name]
            require(
                all(comp[k] == match[k] for k in ("wins", "losses", "ties", "winning_folds")),
                "rounding changed a comparison",
            )
    report = dict(
        protocol_commit=audit.PROTOCOL,
        sources_sha256=audit.SOURCES,
        trials_sha256=hashlib.sha256(trials.encode()).hexdigest(),
        settings_sha256=hashlib.sha256(settings.encode()).hexdigest(),
        **calculated,
    )
    return {
        "trials.csv": trials,
        "settings.csv": settings,
        "summary.json": json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args()
    files = generate(args.raw)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for name, text in files.items():
        if args.out:
            with (args.out / name).open("x", encoding="ascii", newline="") as f:
                f.write(text)
        else:
            require(not args.check.is_symlink())
            _read(args.check / name, hashlib.sha256(text.encode()).hexdigest())
    print(json.dumps({"criterion_met": json.loads(files["summary.json"])["criterion_met"]}))


if __name__ == "__main__":
    main()
