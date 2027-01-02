"""Real loopback workers plus offline negative controls for the scheduled study."""

import csv
import io
import multiprocessing
import socket
import unittest
from pathlib import Path
from unittest.mock import patch

from nodera import research, socketpool, sprint
from nodera import socketstudy as study
from tools import study_socketpool as runner

ROOT = Path(__file__).resolve().parents[1] / "reports"


class SocketPoolTests(unittest.TestCase):
    def test_loopback_disconnect_exit_and_duplicate_do_not_change_results(self):
        tasks = [("mixed", 1000 + i) for i in range(8)]
        original = {p.pid for p in multiprocessing.active_children()}
        expected = research.digest([research.digest(sprint.build(f, s, reference=True)) for f, s in tasks])
        for faults in (False, True):
            r = socketpool.execute(tasks, 2, faults)
            self.assertEqual(r["result_sha256"], expected)
            self.assertEqual(r["executions"], 10 if faults else 8)
            self.assertEqual((r["dropped"], r["restarts"], r["duplicates"]), (int(faults),) * 3)
            self.assertEqual(r["unique"], 8)
            self.assertGreater(r["elapsed_ns"], 0)
            self.assertLessEqual({p.pid for p in multiprocessing.active_children()}, original)

    def test_clean_shutdown_after_client_failure(self):
        addresses = []

        def fail(lane, *args):
            addresses.append(lane.address)
            raise ValueError("stopped by test")

        with patch.object(socketpool._Lane, "drain", fail):
            with self.assertRaisesRegex(ValueError, "stopped by test"):
                socketpool.execute([("layered", 50)], 1)
        self.assertEqual(len(addresses), 1)
        self.assertEqual(addresses[0][0], "127.0.0.1")
        with self.assertRaises(OSError):
            socket.create_connection(addresses[0], timeout=1).close()

    def test_bounded_protocol_and_validated_inputs(self):
        for tasks, workers in [
            ([], 1),
            ([("mixed", 1)], 9),
            ([("mixed", True)], 1),
            ([("layered", 1)] * 129, 2),
        ]:
            with self.assertRaises(ValueError):
                socketpool.execute(tasks, workers)
        for raw in (b"{}", b"X" * 65537 + b"\n", b'{"a":1,"a":2}\n'):
            with self.assertRaises(ValueError):
                socketpool._receive(io.BytesIO(raw))
        with self.assertRaises(EOFError):
            socketpool._receive(io.BytesIO(b""))

    def test_only_identical_duplicates_are_accepted(self):
        replies = [(1, {"seed": 9}), (0, {"seed": 2}), (0, {"seed": 2})]
        self.assertEqual(
            socketpool.merge(replies, 2), ([research.digest({"seed": 2}), research.digest({"seed": 9})], 1)
        )
        for bad in (replies[1:], replies + [(0, {"seed": 3})], replies + [(2, {})], [(True, {}), (0, {})]):
            with self.assertRaises(ValueError):
                socketpool.merge(bad, 2)

    def test_unaltered_registered_results(self):
        runner.check_sources()
        report = study.verify(ROOT)
        self.assertEqual(len(set(study.TASKS)), 128)
        self.assertEqual(report["executions"], 1968)
        self.assertEqual((report["logical_jobs"], report["replacements"]), (1920, 6))
        self.assertEqual(
            report["criterion_met"], all(report["conditions"][name]["speedup"] > 1 for name in ("8", "F"))
        )

    def test_reject_missing_rows_wrong_order_or_incorrect_traces(self):
        ref = (ROOT / "socketpool/reference.csv").read_text()
        text = (ROOT / "socketpool/trials.csv").read_text()
        rows = list(csv.reader(io.StringIO(text)))

        def changed(i, k, v):
            copy = [r.copy() for r in rows]
            copy[i][study.COLUMNS.index(k)] = v
            return "".join(",".join(row) + "\n" for row in copy)

        for example in (
            text.rsplit("\n", 2)[0],
            text + text,
            changed(1, "round", "2"),
            changed(1, "elapsed_ns", "0"),
            changed(5, "restarts", "1"),
            changed(5, "duplicates", "7"),
            changed(5, "dropped", "9"),
            changed(5, "result_sha256", "0" * 64),
            changed(1, "trace_sha256", rows[5][-1]),
        ):
            with self.assertRaises(ValueError):
                study.report(example, ref, {})
        with self.assertRaises(ValueError):
            study.report(text, ref.replace("410001", "410002"), {})

    def test_speedup_requires_both_eight_worker_conditions(self):
        ref = (ROOT / "socketpool/reference.csv").read_text()
        text = (ROOT / "socketpool/trials.csv").read_text()
        for slow in ("8", "F", "4", None):
            rows = list(csv.reader(io.StringIO(text)))
            for row in rows[1:]:
                row[3] = "10" if row[2] in ("1", slow) else "5"
            result = study.report("".join(",".join(row) + "\n" for row in rows), ref, {})
            self.assertIs(result["criterion_met"], slow not in ("8", "F"))
