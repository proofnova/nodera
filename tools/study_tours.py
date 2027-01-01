"""Generate closed tours from coordinates and compare against the frozen PathGame panel."""

import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from itertools import combinations, pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from nodera import refinement, tours  # noqa: E402
from nodera.academy import require  # noqa: E402
from tools import study_refinement as prior  # noqa: E402

PROTOCOL = "ec5d8bc848e92ba2e75a63405c36ce49f7ab6877"
VERSIONS = {"numpy": "2.4.2", "scipy": "1.17.1", "ortools": "9.15.6755"}


def _cuts(n, edges, values):
    import numpy as np
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import breadth_first_order, connected_components, maximum_flow

    weights = np.rint(values * tours.SCALE).astype(np.int64)
    graph = csr_matrix((weights, tuple(edges.T)), shape=(n, n))
    graph = graph + graph.T
    graph.eliminate_zeros()
    count, labels = connected_components(graph, directed=False)
    sets = []
    if count > 1:
        sets = [set(np.flatnonzero(labels == i).tolist()) for i in range(count)]
    else:
        for i in range(1, n):
            flow = maximum_flow(graph, 0, i)
            if flow.flow_value < 2 * tours.SCALE:
                residual = graph - flow.flow
                residual.eliminate_zeros()
                side = breadth_first_order(residual, 0, directed=True, return_predecessors=False)
                sets.append(set(side.tolist()))
    all_ids = set(range(n))
    return {
        min((tuple(sorted(s)), tuple(sorted(all_ids - s))), key=lambda t: (len(t), t))
        for s in sets
        if 2 <= len(s) <= n - 2
    }


def relaxation(points):
    """Keep a checkable certificate. The floating-point objective never certifies a route."""
    import numpy as np
    from scipy.optimize import linprog
    from scipy.sparse import csr_matrix

    n = len(points)
    pairs = list(combinations(range(n), 2))
    edges = np.array(pairs)
    costs = [tours.distance(points[i], points[j]) for i, j in pairs]
    cols = {edge: i for i, edge in enumerate(pairs)}
    m = len(pairs)
    degrees = csr_matrix((np.ones(2 * m), (edges.ravel(), np.repeat(np.arange(m), 2))), shape=(n, m))
    cuts, best = [], None
    for _ in range(16):
        constraints = limits = None
        if cuts:
            indices = [cols[e] for s in cuts for e in combinations(s, 2)]
            sizes = [len(s) * (len(s) - 1) // 2 for s in cuts]
            constraints = csr_matrix((np.ones(len(indices)), indices, np.cumsum([0, *sizes])), (len(cuts), m))
            limits = [len(s) - 1 for s in cuts]
        lp = linprog(costs, constraints, limits, degrees, [2] * n, bounds=(0, 1), method="highs-ds")
        require(lp.success, "LP solve failed")
        cert = dict(
            degrees=[round(float(y) * tours.SCALE) for y in lp.eqlin.marginals],
            subtours=[
                [list(s), z]
                for s, marginal in zip(cuts, lp.ineqlin.marginals, strict=True)
                if (z := round(-float(marginal) * tours.SCALE)) > 0
            ],
        )
        bound = tours.lower_bound(points, cert)
        if best is None or bound > best[0]:
            best = bound, cert
        new = _cuts(n, edges, lp.x) - set(cuts)
        if not new:
            break
        cuts = sorted(set(cuts) | new)
    return best


def circuit(points, initial, target=None):
    """Solve a restricted directed circuit, never treating restricted optimality as global."""
    from ortools.sat.python import cp_model

    model = cp_model.CpModel()
    n = len(points)
    threshold = 3 * min(tours.distance(a, b) for a, b in combinations(points, 2))
    hint = set(pairwise(initial))
    arcs, terms = [], []
    for i, a in enumerate(points):
        for j, b in enumerate(points):
            d = tours.distance(a, b)
            if i == j or (d > threshold and (i, j) not in hint and (j, i) not in hint):
                continue
            flag = model.new_bool_var(f"e{i}_{j}")
            arcs.append((i, j, flag))
            terms.append(d * flag)
            if target is None:
                model.add_hint(flag, int((i, j) in hint))
    model.add_circuit(arcs)
    total = sum(terms)
    if target is None:
        model.minimize(total)
    else:
        model.add(total == target)
    solver = cp_model.CpSolver()
    p = solver.parameters
    p.num_search_workers = 1
    p.random_seed = 42
    p.linearization_level = 2
    p.max_deterministic_time = 20
    status = solver.solve(model)
    if status in (cp_model.INFEASIBLE, cp_model.UNKNOWN):
        return None
    require(status in (cp_model.OPTIMAL, cp_model.FEASIBLE), "invalid circuit model")
    successor = {i: j for i, j, flag in arcs if solver.value(flag)}
    order = [0]
    for _ in range(n):
        order.append(successor[order[-1]])
    length = tours.cost(points, order)
    require(length == solver.value(total) and (target is None or target == length))
    return order


def optimize(sites):
    points = (tours.DEPOT, *sites)
    ids = {p: i for i, p in enumerate(points)}
    start = refinement.plan(tours.DEPOT, sites)
    order = [ids[p] for p in start["route"]]
    length = tours.cost(points, order)
    bound, cert = relaxation(points)
    require(start["length"] == length >= bound)
    if length > bound:
        candidate = circuit(points, order, bound)
        if candidate is None:
            candidate = circuit(points, order)
        if candidate is not None:
            d = tours.cost(points, candidate)
            require(d >= bound)
            if d < length:
                order, length = candidate, d
    return dict(
        layout_sha256=tours.fingerprint(sites),
        sites=sites,
        order=order,
        length=length,
        refined=start["length"],
        certificate=cert,
        lower_bound=bound,
        gap=length - bound,
    )


def _encode(data, *, compact=False):
    options = dict(separators=(",", ":")) if compact else dict(indent=2)
    return (json.dumps(data, sort_keys=True, allow_nan=False, **options) + "\n").encode("ascii")


def generate(path, programs, jobs):
    require(re.fullmatch("[0-9a-f]{40}", programs), "expected the frozen source commit")
    layouts, old = prior._baseline(path)
    require(all(version(k) == v for k, v in VERSIONS.items()), "check the pinned solver versions")
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(optimize, layouts))
    for row, sites, o in zip(rows, layouts, old, strict=True):
        require(tours.check_route(row) == tours.fingerprint(sites))
        require(prior.routes.cost([((tours.DEPOT, *sites))[i] for i in row["order"]]) == row["length"])
        require(o.human >= row["lower_bound"] >= o.bound)
    original = (ROOT / "reports/refinement/summary.json").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(original).hexdigest() == tours.REFINEMENT)
    require(prior.aggregate(old, [r["refined"] for r in rows]) == json.loads(original))
    raw = _encode(rows, compact=True)
    observations = [
        dict(r, best_recorded=o.human, identifiers=o.identifiers, attempts=o.attempts)
        for r, o in zip(rows, old, strict=True)
    ]
    report = dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        programs_commit=programs,
        retrospective=True,
        archive_sha256=tours.ARCHIVE,
        panel_sha256=tours.PANEL,
        refinement_sha256=tours.REFINEMENT,
        solver_versions=VERSIONS,
        routes_sha256=hashlib.sha256(raw).hexdigest(),
        **tours.summarize(observations),
    )
    tours.check_summary(
        rows, report, json.loads(prior.PANEL_PATH.read_bytes()), json.loads(original)["vs_human"]
    )
    return {"summary.json": _encode(report), "routes.json": raw}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--programs-commit", required=True)
    parser.add_argument("--jobs", type=int, default=1, choices=range(1, 7))
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path)
    target.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.out and (args.out.exists() or args.out.is_symlink()):
            raise ValueError("expected a new output directory")
        files = generate(args.zip, args.programs_commit, args.jobs)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                require((args.check / name).read_bytes().replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (args.out / name).open("xb") as f:
                    f.write(raw)
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))
    print(files["summary.json"].decode("ascii"), end="")


if __name__ == "__main__":
    main()
