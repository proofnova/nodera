"""Build a self-contained Korean explorer of hosted shard clocks and local TCP recovery."""

import argparse
import html
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import fleet, fleet_audit, socketstudy
from nodera.academy import loads, require
from nodera.comparison import _read
from tools.apprentice_view import _hash

ROOT = Path(__file__).resolve().parents[1] / "reports"


def metrics(lanes, serial):
    """Use relative integer nanoseconds to avoid rounding UTC timestamps in the browser."""
    events = []
    for lane in lanes:
        for r in lane:
            events.extend(((r["start"], 1), (r["end"], -1)))
    active = peak = overlap = previous = 0
    for t, step in sorted(events):
        if active == 8:
            overlap += t - previous
        active += step
        peak = max(peak, active)
        previous = t
    start = min(lane[0]["start"] for lane in lanes)
    end = max(lane[-1]["end"] for lane in lanes)
    last_start = max(lane[0]["start"] for lane in lanes)
    return dict(
        start=start,
        span=end - start,
        serial=sum(serial),
        slowest=max(sum(r["duration"] for r in lane) for lane in lanes),
        skew=last_start - start,
        peak=peak,
        overlap=overlap,
    )


def extract(jobs, width):
    require(sorted(j["role"] for j in jobs) == list(range(-1, 8)), "missing hosted role")
    jobs = sorted(jobs, key=lambda j: j["role"])
    origin = min(r["start_ns"] for j in jobs[1:] for r in j["records"])
    canonical = {}
    lanes = []
    serial = [0, 0, 0]
    for j in jobs:
        require(j["status"] == "success")
        role = j["role"]
        lane = []
        end = 0
        for row, (repeat, shard) in zip(j["records"], fleet.schedule(role), strict=True):
            require(
                (row["role"], row["repeat"], row["shard"]) == (role, repeat, shard), "unexpected assignment"
            )
            require(
                row["worlds"] == width and row["elapsed_ns"] > 0 and end <= row["start_ns"] < row["finish_ns"]
            )
            end = row["finish_ns"]
            key = tuple(row[k] for k in ("digest", "solved", "attempts", "reached", "cross_society"))
            require(canonical.setdefault(shard, key) == key, "different shard output")
            if role == -1:
                serial[repeat] += row["elapsed_ns"]
            else:
                lane.append(
                    dict(
                        start=row["start_ns"] - origin,
                        end=end - origin,
                        duration=row["elapsed_ns"],
                        shard=shard,
                        reached=row["reached"],
                    )
                )
        if lane:
            lanes.append(lane)
    total = metrics(lanes, serial)
    passes = [metrics([[lane[p]] for lane in lanes], [serial[p]]) for p in range(3)]
    return dict(worlds=width * 8, lanes=lanes, views=[total, *passes])


def collect(root=ROOT):
    root = Path(root)
    groups = {}
    for name in ("fleet", "sustained"):
        report = fleet_audit.verify(root, name)
        digest = report["sha256"]["receipts"]
        data = loads(_read(root / name / "receipts.json", digest))
        groups[name] = extract(data["jobs"], fleet.WIDTH if name == "fleet" else fleet.LONG_WIDTH)
        total = groups[name]["views"][0]
        for output, k in (
            ("span", "parallel_span_ns"),
            ("serial", "serial_work_ns"),
            ("slowest", "slowest_worker_ns"),
            ("skew", "start_skew_ns"),
            ("peak", "peak_workers"),
            ("overlap", "all_workers_ns"),
        ):
            require(total[output] == report[k], "clock reconstruction differs")
        groups[name].update(passed=report["criterion_met"], job_span=report["parallel_job_span_s"])
    tcp = socketstudy.verify(root)
    groups["tcp"] = {
        k: tcp[k] for k in ("logical_jobs", "executions", "lost_replies", "replacements", "duplicate_replies")
    }
    groups["tcp"]["rates"] = [tcp["conditions"][k]["jobs_per_second"] for k in ("1", "2", "4", "8", "F")]
    return groups


def render(root=ROOT):
    template = Path(__file__).with_name("fleet_view.html").read_text(encoding="utf-8")
    for kind in ("script", "style"):
        content = template.split("<" + kind + ">")[1].split("</" + kind + ">")[0]
        template = template.replace("@" + kind + "@", _hash(content))
    payload = html.escape(json.dumps(collect(root), separators=(",", ":"), allow_nan=False), quote=False)
    return template.replace("@records@", payload).encode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        raw = render()
        if args.out:
            with args.out.open("xb") as stream:
                stream.write(raw)
        else:
            require(args.check.read_bytes().replace(b"\r\n", b"\n") == raw, "fleet explorer changed")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("created" if args.out else "verified", len(raw))


if __name__ == "__main__":
    main()
