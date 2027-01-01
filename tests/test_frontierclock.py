"""Check ordered-pair coverage, renderer equivalence, stop rules and timing evidence."""

import csv
import io
import shutil
import unittest
from collections import defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from nodera import frontierclock as audit
from nodera import loom, quick_relay, relay
from tools import study_frontierclock as study

ROOT = Path(__file__).resolve().parents[1] / "reports"
TRIALS = ROOT / "frontierclock" / "trials.csv"


class FrontierClockTests(unittest.TestCase):
    def test_pairs_generated_once_across_arrivals_and_earlier_attempts(self):
        attempted = {("x", "x"), ("y", "x")}
        q = quick_relay.Frontier(attempted)
        q.add("x", 1)
        q.add("y", 2)
        self.assertEqual(q.batch(), [("y", "y"), ("x", "y")])
        q.add("z", 2)
        self.assertEqual(q.batch(), [("z", "y"), ("z", "x"), ("y", "z"), ("x", "z"), ("z", "z")])
        q.add("huge", loom.MAX_STEPS)
        self.assertEqual(q.batch(), [])
        with self.assertRaises(ValueError):
            q.add("x", 1)

    def test_wave_capacity_and_budget(self):
        q = quick_relay.Frontier(set())
        for i in range(11):
            q.add(str(i), i + 1)
        a, b = q.batch(), q.batch()
        self.assertEqual((len(a), len(b)), (96, 25))
        self.assertCountEqual(a + b, product(q.lengths, repeat=2))
        ns = 250_000_000
        early = audit.score("frontier", ns, [16, 32], [384, 96])
        self.assertEqual((early["miss"], early["proposals"], early["wait"]), (0, 480, 1))
        self.assertEqual(audit.score("frontier", ns + 1, [16, 32], [384, 96])["miss"], 1)
        self.assertEqual(audit.score("frontier", 1, [15, 15], [384, 5])["scored_ns"], ns)
        for counts, batches in (
            ([17, 32], [384, 97]),
            ([17, 33, 34], [384, 96, 96]),
            ([12, 12, 32], [384, 12, 96]),
            ([12, 32], [384, 5]),
            ([12] * 46, [384] + [96] * 45),
        ):
            with self.subTest(batches=batches), self.assertRaises(ValueError):
                audit.score("frontier", 1, counts, batches)

    def test_public_byte_rendering_equals_reference_for_all_legal_pairs_in_a_catalogue(self):
        for family, seed in (("layered", 110001), ("mixed", 130001)):
            ws, judge = relay.world(family, seed)
            books, counts, sizes = quick_relay.run(ws, judge, seed)
            library, lengths = loom.replay(books, judge)
            display = quick_relay.Renderer(ws)
            for key, order in library.items():
                display.add(key, order)
            for a, b in product(library, repeat=2):
                if lengths[a] + lengths[b] <= loom.MAX_STEPS:
                    self.assertEqual(display.matches(a, b), ws.imagine(a, b, library).matches)
            self.assertEqual(
                (books, counts, sizes), quick_relay.run(*relay.world(family, seed), seed, reference=True)
            )

    def test_reject_changes_to_allocation_order_counts_or_outcome(self):
        text = TRIALS.read_text(encoding="ascii")
        for key, value in (
            ("position", "1"),
            ("proposals", "1"),
            ("miss", "1"),
            ("scored_ns", "1"),
            ("batch_sizes", "384|97"),
            ("cumulative", "11|33"),
            ("catalogue_sha256", "0" * 64),
        ):
            rows = list(csv.DictReader(io.StringIO(text)))
            rows[1][key] = value
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=audit.COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.parse(buf.getvalue())

    def test_published_decision_and_times(self):
        study.check_sources()
        report = audit.verify(ROOT)
        self.assertTrue(report["criterion_met"])
        with TRIALS.open(encoding="ascii", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 512)
        for family, expected_wins in (("layered", 62), ("mixed", 63)):
            group = report["families"][family]
            gains = defaultdict(int)
            for arm in ("ledger", "frontier"):
                selected = [r for r in rows if r["family"] == family and r["arm"] == arm]
                self.assertEqual(len(selected), 128)
                self.assertTrue(
                    all(
                        int(r["elapsed_ns"]) <= 250_000_000 and int(r["cumulative"].split("|")[-1]) >= 32
                        for r in selected
                    )
                )
                total = sum(int(r["elapsed_ns"]) for r in selected)
                self.assertEqual(group["arms"][arm]["mean_ms"], total / 128_000_000)
                self.assertEqual(
                    group["arms"][arm]["mean_proposals"], sum(int(r["proposals"]) for r in selected) / 128
                )
                for r in selected:
                    gains[r["seed"]] += (1 if arm == "ledger" else -1) * int(r["elapsed_ns"])
            self.assertEqual(sum(d > 0 for d in gains.values()), expected_wins)
            self.assertEqual(group["wins"], expected_wins)
            self.assertGreater(group["mean_saved_ms"], 0)
        root = Path(self.enterContext(TemporaryDirectory()))
        folder = root / "frontierclock"
        shutil.copytree(ROOT / "frontierclock", folder)
        for name in ("trials.csv", "summary.json"):
            path = folder / name
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                audit.verify(root)
            path.write_bytes(data)
