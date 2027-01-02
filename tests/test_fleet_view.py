"""Validate the hosted timeline against all recorded workers and the local TCP control."""

import io
import json
import re
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import build_fleet_view as view
from tools.apprentice_view import _hash

ROOT = Path(__file__).resolve().parents[1] / "reports"
PAGE = ROOT / "sustained" / "explorer.html"


class FleetViewTests(unittest.TestCase):
    def test_time_gaps_and_touching_ranges_are_not_work(self):
        def row(a, b):
            return dict(start=a, end=b, duration=b - a)

        lanes = [[row(0, 10)] for _ in range(7)] + [[row(3, 4), row(8, 12)]]
        result = view.metrics(lanes, [20, 20, 10])
        self.assertEqual(result, dict(start=0, serial=50, span=12, slowest=10, skew=3, peak=8, overlap=3))
        lanes[7] = [row(10, 11)]
        result = view.metrics(lanes, [50])
        self.assertEqual((result["overlap"], result["peak"]), (0, 7))

    def test_exact_intervals_without_machine_or_workflow_identifiers(self):
        page = PAGE.read_text(encoding="utf8")
        self.assertEqual(view.render(ROOT), page.encode())
        (payload,) = re.findall('<div hidden id="data">(.*?)</div>', page)
        data = json.loads(payload)
        self.assertEqual(set(data), {"fleet", "sustained", "tcp"})
        for name in ("fleet", "sustained"):
            jobs = json.loads((ROOT / name / "receipts.json").read_bytes())["jobs"]
            summary = json.loads((ROOT / name / "summary.json").read_bytes())
            group = data[name]
            self.assertEqual(group["worlds"], summary["distinct"]["worlds"])
            self.assertEqual(group["passed"], summary["criterion_met"])
            self.assertEqual(group["job_span"], summary["parallel_job_span_s"])
            self.assertNotIn(str(summary["workflow"]), page)
            workers = [j["records"] for j in jobs if j["role"] >= 0]
            origin = min(w[0]["start_ns"] for w in workers)
            for lane, worker in zip(group["lanes"], workers, strict=True):
                for row, r in zip(lane, worker, strict=True):
                    self.assertEqual(
                        (row["start"] + origin, row["end"] + origin, row["duration"], row["shard"]),
                        (r["start_ns"], r["finish_ns"], r["elapsed_ns"], r["shard"]),
                    )
                    self.assertNotIn(str(r["start_ns"]), payload)
                    self.assertLess(row["end"], 2**53)
            total, *passes = group["views"]
            self.assertEqual(total["peak"], summary["peak_workers"])
            self.assertEqual(total["overlap"], summary["all_workers_ns"])
            self.assertEqual(total["slowest"], summary["slowest_worker_ns"])
            self.assertEqual(total["skew"], summary["start_skew_ns"])
            self.assertEqual(total["serial"] / total["span"], summary["speedup"])
            for p, saved in zip(passes, summary["passes"], strict=True):
                self.assertEqual(
                    (p["span"], p["serial"]), (saved["parallel_span_ns"], saved["serial_work_ns"])
                )
                subset = [w[saved["repeat"]] for w in workers]
                self.assertEqual(
                    p["overlap"],
                    max(0, min(r["finish_ns"] for r in subset) - max(r["start_ns"] for r in subset)),
                )
        self.assertFalse(data["fleet"]["passed"])
        tcp = json.loads((ROOT / "socketpool/summary.json").read_bytes())
        for k, v in data["tcp"].items():
            if k == "rates":
                self.assertEqual(
                    v, [tcp["conditions"][c]["jobs_per_second"] for c in ("1", "2", "4", "8", "F")]
                )
            else:
                self.assertEqual(v, tcp[k])

    def test_offline_filters_and_integrity(self):
        page = PAGE.read_text(encoding="utf8")
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r"\bsrc=|\bhref=|\bfetch\(|\beval\(|localStorage|XMLHttpRequest")
        self.assertIn('role="status"', page)
        self.assertIn('aria-live="polite"', page)
        for kind in ("script", "style"):
            (content,) = re.findall(f"<{kind}>(.*?)</{kind}>", page, re.S)
            self.assertIn(f"{kind}-src 'sha256-{_hash(content)}'", page)
        for key in ("fleet", "sustained"):
            self.assertIn(f'data-study="{key}"', page)
        for i in range(4):
            self.assertIn(f'data-pass="{i}"', page)

    def test_tampering_and_overwrite_rejected(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        for name in ("fleet", "sustained", "socketpool"):
            (root / name).mkdir()
            for source in (ROOT / name).iterdir():
                if source.suffix in (".json", ".csv"):
                    shutil.copyfile(source, root / name / source.name)
        self.assertEqual(view.render(root), PAGE.read_bytes().replace(b"\r\n", b"\n"))
        for filename in ("fleet/receipts.json", "sustained/reference.json", "socketpool/trials.csv"):
            path = root / filename
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaises(ValueError):
                view.render(root)
            path.write_bytes(original)
        out = root / "view.html"
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            view.main(["--out", str(out)])
            with self.assertRaises(SystemExit):
                view.main(["--out", str(out)])
            out.write_bytes(out.read_bytes() + b" ")
            with self.assertRaises(SystemExit):
                view.main(["--check", str(out)])
