"""Check published plans and decisions independently of the raw-data replays."""

import re
from pathlib import Path

from . import (
    academy,
    adaptation,
    advice,
    batches,
    circuit_bounds,
    circuits,
    concepts_audit,
    decisions,
    deliberate_audit,
    elapsed,
    ensemble,
    fleet_audit,
    frontierclock,
    inheritance_audit,
    measurements,
    optimality,
    outlook,
    reasoning,
    reconsider,
    remaining,
    replication,
    scalinglaw,
    socketstudy,
    strings_audit,
    tours,
    transmission,
    tutoring,
    vintage_bounds,
    vintages,
    workers,
)
from .academy import require
from .comparison import _read

BASE = "https://github.com/proofnova/nodera/blob/"


def index(root):
    """Check both files per registered study. A failed study is a valid record."""
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), "expected the reports directory")
    plans = root.parent / "docs"
    require(plans.is_dir() and not plans.is_symlink(), "expected docs alongside reports")
    decisions = {}
    for item in academy.findings()["items"]:
        name = item["id"]
        require(re.fullmatch("[a-z]+", name) and name not in decisions)
        require(item["follows"] is None or item["follows"] in decisions, "unknown predecessor")
        prefix = BASE + "main/reports/"
        path = item["evidence"].removeprefix(prefix)
        require(item["evidence"].startswith(prefix) and re.fullmatch(r"[a-z]+/[a-z-]+\.json", path))
        require(not (root / Path(path).parent).is_symlink())
        report = academy.loads(_read(root / path, item["evidence_sha256"]))
        require(type(report["criterion_met"]) is bool and item["criterion_met"] is report["criterion_met"])
        commit = report["protocol_commit"]
        filename = name + "-protocol.md"
        require(
            re.fullmatch("[a-f0-9]{40}", commit) and item["protocol"] == BASE + commit + "/docs/" + filename
        )
        _read(plans / filename, item["protocol_sha256"])
        decisions[name] = report["criterion_met"]
    return dict(
        studies=len(decisions),
        passed=sum(decisions.values()),
        missed=[k for k, passed in decisions.items() if not passed],
        scope="Verified registered report and protocol digests, predecessors and decisions. This index does not replay raw data.",
    )


def verify(root):
    result = dict(index=index(root))
    result.update(inheritance_audit.verify(root))
    forecast = ensemble.verify(root)
    result["ensemble"] = {
        key: forecast[key] for key in ("rows", "primary_cells", "passed_cells", "criterion_met")
    }
    result["tours"] = tours.verify(root)
    result["geometry"] = optimality.verify(root)
    result["remaining"] = remaining.verify(root)
    result["reconsider"] = reconsider.verify(root)
    result["advice"] = advice.verify(root)
    result["strings"] = strings_audit.verify(root)
    result["concepts"] = concepts_audit.verify(root)
    result["deliberate"] = deliberate_audit.verify(root)
    result["tutoring"] = tutoring.verify(root)
    result["transmission"] = transmission.verify(root)
    result["measurements"] = measurements.verify(root)
    result["adaptation"] = adaptation.verify(root)
    result["elapsed"] = elapsed.verify(root)
    result["vintages"] = vintages.verify(root)
    result["vintage_bounds"] = vintage_bounds.verify(root)
    result["scalinglaw"] = scalinglaw.verify(root)
    result["frontierclock"] = frontierclock.verify(root)
    result["outlook"] = outlook.verify(root)
    result["workers"] = workers.verify(root)
    result["replication"] = replication.verify(root)
    result["batches"] = batches.verify(root)
    result["circuits"] = circuits.verify(root)
    result["circuit_bounds"] = circuit_bounds.verify(root)
    result["socketpool"] = socketstudy.verify(root)
    result["decisions"] = decisions.verify(root)
    result["reasoning"] = reasoning.verify(root)
    result["fleet"] = fleet_audit.verify(root, "fleet")
    result["sustained"] = fleet_audit.verify(root, "sustained")
    return result
