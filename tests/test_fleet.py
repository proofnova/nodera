"""Independent checks for partitions, trusted inputs and cross-host clock accounting."""

import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodera import fleet, fleet_audit
from tools import study_fleet

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def inputs(name):
    return {k: json.loads((REPORTS / name / (k + ".json")).read_bytes()) for k in fleet_audit.FILES}


class WorkshopFleetTests(unittest.TestCase):
    def test_full_three_rotations_disjoint_worlds(self):
        assignments = [list(fleet.schedule(role)) for role in range(8)]
        self.assertEqual(sorted(r for a in assignments for r in a), list(fleet.schedule(-1)))
        for group in assignments:
            self.assertEqual(len(set(s for _, s in group)), 3)
        first = {fleet.task(i) for i in range(2048)}
        second = {fleet.task(i, True) for i in range(24576)}
        self.assertEqual((len(first), len(second)), (2048, 24576))
        self.assertFalse(first & second)
        self.assertEqual(fleet.task(24575, True), ("mixed", 642288))
        for role in (True, -2, 8, "1"):
            with self.assertRaises(ValueError):
                list(fleet.schedule(role))
        for i in (-1, True, 2048):
            with self.assertRaises(ValueError):
                fleet.task(i)

    def test_adjoining_intervals_and_reporting_gaps_are_not_work(self):
        def span(a, b):
            return dict(start_ns=a, finish_ns=b)

        seven = [span(2, 10) for _ in range(7)]
        self.assertEqual(fleet_audit._concurrency([*seven, span(10, 11)]), (7, 0))
        self.assertEqual(fleet_audit._concurrency([*seven, span(1, 4), span(7, 15)]), (8, 5))

    def test_complete_reconciliation_and_failed_overlap_preserved(self):
        short = fleet_audit.verify(REPORTS, "fleet")
        self.assertEqual(short["receipts"], 48)
        self.assertEqual(short["peak_workers"], 6)
        self.assertEqual(short["all_workers_ns"], 0)
        self.assertGreater(short["speedup"], 1)
        self.assertFalse(short["criterion_met"])
        long = fleet_audit.verify(REPORTS, "sustained")
        self.assertEqual(long["executions"], 147456)
        self.assertEqual(long["distinct"]["worlds"], 24576)
        self.assertEqual(long["peak_workers"], 8)
        self.assertGreater(long["all_workers_ns"], 0)
        self.assertEqual([p["repeat"] for p in long["passes"]], [0, 1, 2])

    def test_reject_same_role_replays_wrong_build_and_clock_changes(self):
        original = inputs("fleet")
        for change in (
            lambda r: r["receipts"]["jobs"].pop(),
            lambda r: r["receipts"]["jobs"][1]["records"].pop(),
            lambda r: r["jobs"][2].update(job=r["jobs"][1]["job"]),
            lambda r: r["jobs"][2].update(attempt=2),
            lambda r: r["jobs"][2].update(sha="0" * 40),
            lambda r: r["jobs"][0].update(state="failure"),
            lambda r: r["reference"][2].update(digest="f" * 64),
            lambda r: r["receipts"]["jobs"][6]["records"][0].update(shard=1),
            lambda r: r["receipts"]["jobs"][5]["records"][0].update(elapsed_ns=30),
            lambda r: r["receipts"]["jobs"][3]["records"][0].update(role=True),
        ):
            data = copy.deepcopy(original)
            change(data)
            with self.assertRaises(ValueError):
                fleet_audit.count("fleet", **data)

    def test_solver_reconstruction_and_digest(self):
        with patch.object(fleet, "WIDTH", 3):
            fast = fleet.solve(2)
            self.assertEqual(fast, fleet.solve(2, reference=True))
            self.assertEqual(fast["worlds"], 3)
            self.assertEqual(study_fleet.replay(False, 1)[2], fast)
            self.assertNotEqual(fast["digest"], fleet.solve(3)["digest"])

    def test_stdout_files_must_match_the_reference_even_with_log_prefix(self):
        data = inputs("fleet")
        directory = Path(self.enterContext(TemporaryDirectory()))
        for j in data["receipts"]["jobs"]:
            lines = ["2027-01-01T00:00:00Z " + fleet.LABEL + json.dumps(r) for r in j["records"]]
            (directory / f"role-{j['role']}.log").write_text("\n".join(lines))
        self.assertEqual(study_fleet.compare_logs(directory, data["reference"]), 48)
        path = directory / "role-2.log"
        path.write_text(path.read_text() + "\n" + path.read_text())
        with self.assertRaises(ValueError):
            study_fleet.compare_logs(directory, data["reference"])
