"""Replay the registered measurement study from locally supplied, digest-checked data."""

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from html.parser import HTMLParser
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import measurements as study
from nodera.academy import require


def _source(path, digest):
    require(path.is_file() and not path.is_symlink(), f"expected a regular file at {path}")
    with path.open("rb") as stream:
        data = stream.read(4 * 1024 * 1024 + 1)
    require(hashlib.sha256(data).hexdigest() == digest, f"{path.name} SHA-256 mismatch")
    return data.decode("utf-8")


class _SatelliteTable(HTMLParser):
    """Collect cells only from JPL's main table in source order."""

    def __init__(self):
        super().__init__()
        self.active = self.in_cell = False
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.active = dict(attrs).get("id") == "sat_elem"
        if self.active and tag == "tr":
            self.row = []
        if self.active and tag == "td":
            self.in_cell = True
            self.row.append("")

    def handle_data(self, text):
        if self.in_cell:
            self.row[-1] += text

    def handle_endtag(self, tag):
        if tag == "td":
            self.in_cell = False
        if tag == "table":
            self.active = False
        if self.active and tag == "tr" and self.row:
            require(len(self.row) == 20, "unexpected satellite columns")
            planet, code, axis, period = (self.row[i].strip() for i in (1, 3, 7, 13))
            if planet in study.PLANETS:
                self.rows.append((planet, code, axis, period))


def project(html):
    parser = _SatelliteTable()
    parser.feed(html)
    parser.close()
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(study.SATELLITE_COLUMNS)
    writer.writerows(parser.rows)
    return buf.getvalue()


def observations(name, text):
    """Keep all observed targets, including repeated inputs and positive outliers."""
    require(name in study.DOMAINS)
    for row in csv.DictReader(io.StringIO(text), strict=True):
        if name == "trees":
            a, b, target = (float(row[k]) for k in ("Girth", "Height", "Volume"))
        else:
            x, y, b, target = (float(row[k]) for k in ("x", "y", "z", "carat"))
            if min(x, y, b) <= 0:
                continue
            # Coordinates have at most two decimal places. Normalize the half-sum
            # before grouping so equal decimal values map to exactly one float.
            a = round((x + y) / 2, 3)
        require(all(math.isfinite(v) and v > 0 for v in (a, b, target)))
        yield (a, b), target


def partition(rows):
    """Hash the two displayed coordinates only. Never split a repeated pair."""

    def digest(x):
        return hashlib.sha256(f"{x[0]:.3f},{x[1]:.3f}".encode("ascii")).digest()

    inputs = sorted({x for x, _ in rows}, key=digest)
    assignment = {x: i % 5 for i, x in enumerate(inputs)}
    folds = [[] for _ in range(5)]
    for x, y in rows:
        folds[assignment[x]].append((x, y))
    return folds


def regression(rows, *, logarithmic):
    """Fit a plane with an intercept by solving the two centered normal equations."""
    transform = math.log if logarithmic else float
    n = len(rows)
    values = [(transform(a), transform(b), transform(y)) for (a, b), y in rows]
    ma, mb, my = (math.fsum(col) / n for col in zip(*values))
    centered = [(a - ma, b - mb, y - my) for a, b, y in values]

    def dot(i, j):
        return math.fsum(r[i] * r[j] for r in centered)

    aa, ab, bb, ay, by = dot(0, 0), dot(0, 1), dot(1, 1), dot(0, 2), dot(1, 2)
    det = aa * bb - ab * ab
    require(det > 0, "rank deficient training inputs")
    u, v = (ay * bb - by * ab) / det, (by * aa - ay * ab) / det

    def predict(x):
        value = my + u * (transform(x[0]) - ma) + v * (transform(x[1]) - mb)
        return math.exp(value) if logarithmic else value

    return predict


def evaluate(samples):
    """Select rules in both training folds before making either held-out prediction."""
    from nodera import laws

    folds = {name: partition(samples[name]) for name in study.DOMAINS}
    results = []
    for i in range(5):
        train = {k: [row for j, f in enumerate(group) if j != i for row in f] for k, group in folds.items()}
        learned = {name: laws.best(rows) for name, rows in train.items()}
        for name, peer in (study.DOMAINS, study.DOMAINS[::-1]):
            test = folds[name][i]
            local, scale = learned[name]
            borrowed = learned[peer][0]
            refit = laws.calibrate(train[name], borrowed)
            linear = regression(train[name], logarithmic=False)
            continuous = regression(train[name], logarithmic=True)
            errors = dict(
                local=math.fsum(abs(laws.predict(local, scale, x) - y) for x, y in test),
                transfer=math.fsum(abs(laws.predict(borrowed, refit, x) - y) for x, y in test),
                linear=math.fsum(abs(linear(x) - y) for x, y in test),
                continuous=math.fsum(abs(continuous(x) - y) for x, y in test),
            )
            results.append(
                dict(
                    domain=name,
                    fold=i,
                    train=len(train[name]),
                    test=len(test),
                    groups=len({x for x, _ in test}),
                    a=local[0] / 2,
                    b=local[1] / 2,
                    peer_a=borrowed[0] / 2,
                    peer_b=borrowed[1] / 2,
                    **{f"{k}_sum": v for k, v in errors.items()},
                    **{f"{k}_mae": v / len(test) for k, v in errors.items()},
                )
            )
    return results


def generate(raw, projection_path=None):
    """Export ten fold aggregates and four columns from the pinned JPL table."""
    samples = {}
    for domain in study.DOMAINS:
        name = domain + ".csv"
        samples[domain] = list(observations(domain, _source(raw / name, study.SOURCES[name])))
    if projection_path is None:
        projection = project(_source(raw / "satellites.html", study.SOURCES["satellites.html"]))
    else:
        projection = _source(projection_path, study.PROJECTION)
    require(hashlib.sha256(projection.encode()).hexdigest() == study.PROJECTION, "projection changed")

    rows = evaluate(samples)
    unrounded = study.summarize(rows)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=study.COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: format(v, ".12g") if isinstance(v, float) else v for k, v in row.items()})
    trials = buf.getvalue()
    summary = study.report(trials, projection, hashlib.sha256(trials.encode()).hexdigest())
    for name in study.DOMAINS:
        for key in ("criterion_met", "transfer_met"):
            require(
                summary["domains"][name][key] == unrounded["domains"][name][key], "rounding changed decision"
            )
    return {
        "summary.json": (json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(),
        "trials.csv": trials.encode(),
        "satellites.csv": projection.encode(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--raw", required=True, type=Path, help="folder with trees.csv, diamonds.csv and satellites.html"
    )
    parser.add_argument("--projection", type=Path, help="use the pinned satellites.csv in place of JPL HTML")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, help="compare to an existing report directory")
    mode.add_argument("--out", type=Path, help="create a new report directory")
    args = parser.parse_args(argv)
    try:
        files = generate(args.raw, args.projection)
        if args.check:
            for name, content in files.items():
                _source(args.check / name, hashlib.sha256(content).hexdigest())
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, content in files.items():
                with (args.out / name).open("xb") as handle:
                    handle.write(content)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    summary = json.loads(files["summary.json"])
    print(json.dumps({k: summary[k] for k in ("criterion_met", "transfer_met", "kepler_met")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
