"""Reconcile hosted job metadata, monotonic timings and independent workshop digests."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from . import academy, fleet, research
from .academy import require
from .comparison import _published, _read

RUNS = {
    "fleet": (fleet.PLAN, "3c4d754c7b48badcb38c123995a586665e5a706e", 53233399815, fleet.WIDTH),
    "sustained": (
        fleet.SUSTAINED_PLAN,
        "e64eb3e75627a95027f74c00bc24c6e6bf42c305",
        53233708212,
        fleet.LONG_WIDTH,
    ),
}
FILES = ("receipts", "jobs", "reference")
COUNTS = ("worlds", "attempts", "solved", "cross_society", "reached")


def _stamp(text):
    require(isinstance(text, str) and text.endswith("Z"), "UTC job timestamp required")
    return datetime.fromisoformat(text).timestamp()


def _span(rows):
    return max(r["finish_ns"] for r in rows) - min(r["start_ns"] for r in rows)


def _concurrency(rows):
    """Integrate actual work intervals only, excluding any pauses between shards."""
    events = sorted((r[k], d) for r in rows for k, d in (("start_ns", 1), ("finish_ns", -1)))
    previous = events[0][0]
    active = peak = common = 0
    for t, delta in events:
        if t > previous:
            peak = max(peak, active)
            if active == fleet.HOSTS:
                common += t - previous
        active += delta
        previous = t
    require(active == 0 and peak <= fleet.HOSTS)
    return peak, common


def _reference(rows, width):
    require(len(rows) == fleet.HOSTS)
    for i, r in enumerate(rows):
        require(set(r) == {"shard", "digest", *COUNTS})
        require(type(r["shard"]) is int and r["shard"] == i)
        require(all(type(r[k]) is int for k in COUNTS))
        require(re.fullmatch("[0-9a-f]{64}", r["digest"]))
        require(r["worlds"] == width and 384 * width <= r["attempts"] <= 4608 * width)
        require(0 <= r["reached"] <= width and 0 <= r["cross_society"] <= r["solved"] <= 64 * width)
        require(32 * r["reached"] <= r["solved"] <= 31 * width + 33 * r["reached"])


def _check_job(job, meta, role, sha, reference):
    require(type(job["role"]) is int and job["role"] == role and meta["name"] == f"Workshop {role}")
    require(type(meta["job"]) is int and meta["job"] > 0 and job["job"] == meta["job"])
    require(meta["sha"] == sha and meta["attempt"] == 1 and meta["state"] == job["status"] == "success")
    start, finish = _stamp(meta["start"]), _stamp(meta["finish"])
    # Job timestamps have second precision. The runner clock is finer.
    require(start < finish and start - 2 <= _stamp(job["first_log"]) < _stamp(job["last_log"]) <= finish + 2)
    previous = 0
    rows = job["records"]
    for r, (p, shard) in zip(rows, fleet.schedule(role), strict=True):
        require(
            all(type(r[k]) is int for k in ("role", "repeat", "shard", "start_ns", "finish_ns", "elapsed_ns"))
        )
        require((r["role"], r["repeat"], r["shard"]) == (role, p, shard), "invalid partition assignment")
        require(re.fullmatch(r"3\.14\.\d+", r["python"]))
        require(previous <= r["start_ns"] < r["finish_ns"] and r["elapsed_ns"] > 0)
        require(start - 2 <= r["start_ns"] / 1e9 < r["finish_ns"] / 1e9 <= finish + 2)
        require(abs(r["finish_ns"] - r["start_ns"] - r["elapsed_ns"]) < 100_000_000, "time sources disagree")
        previous = r["finish_ns"]
        baseline = reference[shard]
        require(
            all(type(r[k]) is type(v) and r[k] == v for k, v in baseline.items()),
            "independent replay mismatch",
        )
    return rows


def count(name, receipts, jobs, reference):
    plan, sha, run, width = RUNS[name]
    require(receipts["commit"] == sha and receipts["workflow"] == run)
    _reference(reference, width)
    require(len({j["job"] for j in jobs}) == fleet.HOSTS + 1)
    by_role = [
        _check_job(j, m, role, sha, reference)
        for role, (j, m) in enumerate(zip(receipts["jobs"], jobs, strict=True), -1)
    ]
    require(len(by_role) == fleet.HOSTS + 1)
    serial, workers = by_role[0], by_role[1:]
    parallel = [r for job in workers for r in job]
    require(len({r["python"] for r in serial + parallel}) == 1)
    work = sum(r["elapsed_ns"] for r in serial)
    span = _span(parallel)
    peak, overlap = _concurrency(parallel)
    passes = []
    for p in range(fleet.PASSES):
        batch = [r for r in parallel if r["repeat"] == p]
        require(sorted(r["shard"] for r in batch) == list(range(fleet.HOSTS)))
        serial_ns = sum(r["elapsed_ns"] for r in serial if r["repeat"] == p)
        passes.append(
            dict(
                repeat=p,
                serial_work_ns=serial_ns,
                parallel_span_ns=_span(batch),
                speedup=serial_ns / _span(batch),
            )
        )
    totals = {k: sum(r[k] for r in reference) for k in COUNTS}
    return dict(
        protocol_commit=plan,
        execution_commit=sha,
        workflow=run,
        python=serial[0]["python"],
        shard_digest=research.digest(reference),
        distinct=totals,
        passes=passes,
        roles=len(workers),
        executions=totals["worlds"] * 2 * fleet.PASSES,
        receipts=len(serial) + len(parallel),
        serial_work_ns=work,
        parallel_span_ns=span,
        peak_workers=peak,
        all_workers_ns=overlap,
        slowest_worker_ns=max(sum(r["elapsed_ns"] for r in w) for w in workers),
        start_skew_ns=max(w[0]["start_ns"] for w in workers) - min(w[0]["start_ns"] for w in workers),
        serial_job_s=int(_stamp(jobs[0]["finish"]) - _stamp(jobs[0]["start"])),
        parallel_job_span_s=int(
            max(_stamp(j["finish"]) for j in jobs[1:]) - min(_stamp(j["start"]) for j in jobs[1:])
        ),
        speedup=work / span,
        criterion_met=overlap > 0 and work > span,
    )


def report(name, raw):
    require(set(raw) == set(FILES))
    data = {k: academy.loads(raw[k]) for k in FILES}
    return dict(
        count(name, **data), sha256={k: hashlib.sha256(raw[k].encode("utf8")).hexdigest() for k in FILES}
    )


def verify(root, name):
    require(name in RUNS)
    folder = Path(root) / name
    published = _published(Path(root), name)
    raw = {k: _read(folder / (k + ".json"), published["sha256"][k]) for k in FILES}
    result = report(name, raw)
    require(
        json.dumps(result, sort_keys=True) == json.dumps(published, sort_keys=True), "invalid hosted summary"
    )
    return result
