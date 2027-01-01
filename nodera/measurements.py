"""Check fold aggregates and refit the one-coordinate JPL calculation offline."""

import csv
import io
import json
import math
from pathlib import Path

from .academy import require
from .comparison import _published, _read

PROTOCOL = "17de897e954f59bc26a3311a17425a4fbb059dd8"
PROGRAM = "e69aaf45c244fde192bb9b77ae0f900a0367dc57"
SOURCES = {
    "trees.csv": "7547a8a919872cf39d2e77db7a2945e1abe258e0c40e3f2482586103fa2f7948",
    "diamonds.csv": "974c2ce1c1ce245508bd357ca11a7fba2b37813ecf0f1158808a9249ebff67a1",
    "satellites.html": "52c7f383c284bc9300fd151758d1df80c43993e3d1b1a1143554430c80032ed5",
}
PLANETS = {"Jupiter": 115, "Saturn": 292, "Uranus": 30, "Neptune": 16}
SATELLITE_COLUMNS = ("planet", "code", "a_km", "P_days")
DOMAINS = ("trees", "diamonds")
MODELS = ("local", "transfer", "linear", "continuous")
COLUMNS = (
    "domain",
    "fold",
    "train",
    "test",
    "groups",
    "a",
    "b",
    "peer_a",
    "peer_b",
    *(f"{k}_sum" for k in MODELS),
    *(f"{k}_mae" for k in MODELS),
)
PROJECTION = "70b420d6813889115e600f9d6f7d80eb9d0366b223c1d94aadc7fb885ef11822"
# Counts come from the registered input-only partition, before fitting.
COVERAGE = {
    "trees": (31, 29, (6, 6, 7, 6, 6)),
    "diamonds": (53940, 18136, (10641, 10902, 11060, 10778, 10539)),
}


def summarize(rows):
    """Weight each held-out row once. Require each comparison in both domains."""
    domains = {}
    for name in DOMAINS:
        group = [row for row in rows if row["domain"] == name]
        count = sum(r["test"] for r in group)
        mae = {k: math.fsum(r[k + "_sum"] for r in group) / count for k in MODELS}
        domains[name] = dict(
            rows=count,
            excluded=COVERAGE[name][0] - count,
            groups=sum(r["groups"] for r in group),
            mae=mae,
            criterion_met=mae["local"] < mae["linear"],
            transfer_met=mae["transfer"] < mae["linear"] and mae["transfer"] <= 1.10 * mae["local"],
        )
    return dict(
        domains=domains,
        criterion_met=all(r["criterion_met"] for r in domains.values()),
        transfer_met=all(r["transfer_met"] for r in domains.values()),
    )


def recount(text):
    """Validate held-out coverage and the paired direction of transfer in every fold."""
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS, "wrong measurement columns")
    rows = []
    for i in range(5):
        for name in DOMAINS:
            row = next(reader, None)
            require(row and tuple(row) == COLUMNS and all(row.values()), "missing fold data")
            for key in COLUMNS[1:]:
                row[key] = int(row[key]) if key in COLUMNS[1:5] else float(row[key])
            _, groups, sizes = COVERAGE[name]
            require(row["domain"] == name and row["fold"] == i)
            require(row["test"] == sizes[i] and row["train"] == sum(sizes) - sizes[i], "wrong fold size")
            require(row["groups"] == len(range(i, groups, 5)), "wrong group coverage")
            a, b = row["a"], row["b"]
            require((a or b) and all(2 * v in range(-6, 7) for v in (a, b)), "non-grid powers")
            for key in MODELS:
                total = row[key + "_sum"]
                require(math.isfinite(total) and total >= 0)
                require(math.isclose(row[key + "_mae"], total / sizes[i], rel_tol=1e-11), "wrong MAE")
            rows.append(row)
        for current, peer in ((rows[-1], rows[-2]), (rows[-2], rows[-1])):
            require((current["peer_a"], current["peer_b"]) == (peer["a"], peer["b"]), "wrong peer rule")
    require(next(reader, None) is None, "extra fold data")
    return summarize(rows)


def orbital_check(text):
    """Check the known relation in fitted mean elements, preserving repeated codes."""
    from . import laws

    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == SATELLITE_COLUMNS)
    rows = {planet: [] for planet in PLANETS}
    codes = {planet: set() for planet in PLANETS}
    for row in reader:
        planet = row["planet"]
        require(planet in rows and row["code"].isdecimal())
        a, p = float(row["a_km"]), abs(float(row["P_days"]))
        require(all(math.isfinite(v) and v > 0 for v in (a, p)))
        rows[planet].append(((a,), p))
        codes[planet].add(row["code"])
    result = {}
    for planet, sample in rows.items():
        require(len(sample) == PLANETS[planet], "missing orbital elements")
        powers, offset = laws.best(sample)
        mae = math.fsum(abs(laws.predict(powers, offset, x) - y) for x, y in sample) / len(sample)
        result[planet] = dict(
            rows=len(sample),
            distinct_codes=len(codes[planet]),
            exponent=powers[0] / 2,
            fit_mae_days=float(f"{mae:.10g}"),
        )
    return dict(kepler_met=all(r["exponent"] == 1.5 for r in result.values()), planets=result)


def report(trials, projection, trials_hash):
    return dict(
        protocol_commit=PROTOCOL,
        programs_commit=PROGRAM,
        sources_sha256=SOURCES,
        trials_sha256=trials_hash,
        projection_sha256=PROJECTION,
        **recount(trials),
        **orbital_check(projection),
    )


def verify(root):
    """Recount public aggregates. Full cross-validation additionally requires the two source CSVs."""
    root = Path(root)
    published = _published(root, "measurements")
    folder = root / "measurements"
    trials = _read(folder / "trials.csv", published["trials_sha256"])
    projection = _read(folder / "satellites.csv", PROJECTION)
    expected = report(trials, projection, published["trials_sha256"])
    require(json.dumps(expected, sort_keys=True) == json.dumps(published, sort_keys=True), "changed study")
    return expected
