"""Retrospective search redesign on the frozen six-layout panel. Publish only aggregate scores."""

import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter
from dataclasses import replace
from itertools import islice
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from nodera import refinement  # noqa: E402
from tools import study_panel as panel  # noqa: E402
from tools import study_routes as routes  # noqa: E402

PROTOCOL = "34f81b96938747f07d2a2e64c4dc4b21ddb770a8"
PANEL_SHA = "f4155220ce0c0d8f54a282c510d7f1d091e6375999752a5ed3ba32288247a698"
PANEL_PATH = ROOT / "reports" / "panel" / "summary.json"


def _baseline(path):
    """Check the archive and reproduce the published comparisons before the new search."""
    panel.check_code()
    published = PANEL_PATH.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(published).hexdigest() != PANEL_SHA:
        raise ValueError("expected the published six-layout comparison")
    expected = json.loads(published)
    with Path(path).open("rb") as source:
        raw = source.read(16 * 1024 * 1024 + 1)
    if hashlib.sha256(raw).hexdigest() != routes.ARCHIVE:
        raise ValueError("expected the pinned PathGame archive")
    excluded = Counter(skipped_prefix=64, open=0, invalid_destinations=0, incomplete=0)
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as archive,
        archive.open("game_16103.csv") as entry,
        io.TextIOWrapper(entry, encoding="utf-8", newline="") as stream,
    ):
        layouts = panel.collect(islice(csv.DictReader(stream), 64, None), excluded)
    frequencies = Counter(str(len(item.identifiers)) for item in layouts.values())
    if (
        dict(excluded) != expected["excluded"]
        or frequencies != expected["layout_frequencies"]
        or sum(item.count for item in layouts.values()) != expected["eligible_attempts"]
    ):
        raise ValueError("panel census changed")
    observations = panel.compare(layouts)
    if dict(expected, **panel.aggregate(observations)) != expected:
        raise ValueError("panel outcomes changed")
    ordered = sorted(
        (hashlib.sha256(key).hexdigest(), tuple(map(tuple, json.loads(key))))
        for key, item in layouts.items()
        if len(item.identifiers) >= 2
    )
    return [sites for _, sites in ordered], observations


def score(sites, old):
    result = refinement.plan(routes.DEPOT, sites)
    route = result["route"]
    if (
        not route
        or route[0] != routes.DEPOT
        or route[-1] != routes.DEPOT
        or tuple(sorted(route[1:-1])) != sites
        or routes.cost(route) != result["length"]
        or result["baseline"] != old.planner
        or not old.bound <= result["length"] <= old.planner
        or result["candidates"] != 24
        or result["waves"] != 6
    ):
        raise ValueError("inconsistent refinement result")
    return result["length"]


def _comparison(observations, against_planner):
    report = panel.aggregate(observations)
    for group in [report["overall"], *report["halves"].values()]:
        for name in ("distance", "at_bound"):
            group["reference_" + name] = group.pop("human_" + name)
            group["refined_" + name] = group.pop("planner_" + name)
        if against_planner:
            # Only the whole-panel test of four improvements and zero regressions was registered.
            group.pop("criterion_met")
    if against_planner:
        report["criterion_met"] = report["overall"]["shorter"] >= 4 and report["overall"]["longer"] == 0
    return report


def aggregate(previous, refined):
    pairs = list(zip(previous, refined, strict=True))
    vs_human = _comparison([replace(o, planner=r) for o, r in pairs], False)
    vs_planner = _comparison([replace(o, human=o.planner, planner=r) for o, r in pairs], True)
    return dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        archive_sha256=routes.ARCHIVE,
        panel_sha256=PANEL_SHA,
        prior_criterion_met=False,
        exploratory=True,
        candidates_per_layout=24,
        waves=6,
        vs_human=vs_human,
        vs_planner=vs_planner,
        criterion_met=vs_human["criterion_met"] and vs_planner["criterion_met"],
    )


def study(path):
    layouts, previous = _baseline(path)
    refined = [score(sites, old) for sites, old in zip(layouts, previous, strict=True)]
    return aggregate(previous, refined)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path, help="pinned PathGame game_data.zip")
    parser.add_argument("--out", type=Path, required=True, help="new aggregate JSON file")
    args = parser.parse_args(argv)
    try:
        if args.out.exists() or args.out.is_symlink():
            raise ValueError("choose a new output file")
        report = study(args.zip)
        output = json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as file:
            file.write(output)
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile) as error:
        parser.error(str(error))
    print(output, end="")


if __name__ == "__main__":
    main()
