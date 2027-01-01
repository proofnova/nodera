"""Independent village-level checks on a hand-computed case and the held-out release."""

import csv
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import study_protected as study

PUBLISHED = Path(__file__).resolve().parents[1] / "reports" / "evidence"


def read(directory):
    with (directory / "protected.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def fixture():
    """One donor has 30 to spare, then needs that reserve in the very next generation."""
    rows = []
    for g in range(1, 13):
        row = dict(generation=g, drought=g in (6, 7), rules=study._config(1)["charters"][0]["rules"])
        for arm, amount in (("local", 0), ("commons", 22), ("protected", 6)):
            moved = amount if g == 1 else 0
            towns = []
            captures = (100, 40) if g == 1 else (40, 70) if g == 2 else (70, 70)
            for i, captured in enumerate((*captures, 70, 70, 70, 70), 1):
                opening = min(24, 30 - amount) if g == 2 and i == 1 else 0
                received = moved if i == 2 else 0
                sent = moved if i == 1 else 0
                available = opening + captured + received - sent
                towns.append(
                    dict(
                        id=i,
                        need=70,
                        design="private-fixture-name",
                        reviewed=False,
                        reused=False,
                        captured=captured,
                        rain=200,
                        opening=opening,
                        served=min(70, available),
                        sent=sent,
                        received=received,
                        stored=min(24, max(0, available - 70)),
                        spill=max(0, available - 94),
                    )
                )
            served = sum(t["served"] for t in towns)
            row[arm] = dict(
                need=420,
                learned=0,
                reused=0,
                worst=min(100 * t["served"] // 70 for t in towns),
                served=served,
                unmet=420 - served,
                sent=moved,
                villages=towns,
                transfers=[{"from": 1, "to": 2, "amount": moved}] if moved else [],
            )
        rows.append(row)
    return rows


class ProtectedStudyTests(unittest.TestCase):
    def test_one_total_can_hide_two_opposite_changes(self):
        result = study._summarize(fixture())
        base, ordinary, safe = (result[arm] for arm in ("local", "commons", "protected"))
        self.assertEqual((base["spill"], ordinary["sent"], safe["sent"]), (6, 22, 6))
        self.assertEqual((base["served"], ordinary["served"], safe["served"]), (5004, 5010, 5010))
        self.assertEqual((safe["worst_num"], safe["worst_den"]), (23, 35))
        self.assertEqual(safe["drought_served"], 840)
        self.assertEqual((safe["stock_differences"], ordinary["stock_differences"]), (0, 1))
        self.assertEqual((safe["villages_above_commons"], safe["villages_below_commons"]), (1, 1))
        self.assertEqual((safe["observations_above_local"], safe["observations_below_local"]), (1, 0))
        self.assertEqual(ordinary["observations_below_local"], 1)
        with TemporaryDirectory() as tmp, patch.object(study, "_run", return_value=result):
            out = Path(tmp) / "study"
            study.study(1, 1, 1, out)
            self.assertEqual(len(read(out)), 3)
            self.assertNotIn("private-fixture-name", (out / "protected.csv").read_text())
            self.assertEqual({p.name for p in out.iterdir()}, {"protected.csv", "study.md"})
            with self.assertRaises(FileExistsError):
                study.study(1, 1, 1, out)

    def test_refuses_unregistered_rule_even_when_no_one_transfers_water(self):
        rows = fixture()
        rows[-1]["rules"]["minimum"] = 61
        with self.assertRaisesRegex(ValueError, "charter"):
            study._summarize(rows)

    def test_reject_misalignment_and_any_protection_failure_before_publication(self):
        for key in ("captured", "stored", "served", "sent", "opening", "rain"):
            with self.subTest(field=key):
                rows = fixture()
                rows[0]["protected"]["villages"][0][key] += -1 if key in ("stored", "served") else 1
                with self.assertRaises(ValueError):
                    study._summarize(rows)
        with self.assertRaises(ValueError):
            study._summarize(fixture()[:-1])
        with TemporaryDirectory() as tmp, patch.object(study, "_results", return_value=iter(())):
            out = Path(tmp) / "study"
            with self.assertRaises(ValueError):
                study.study(1, 1, 1, out)
            self.assertFalse(list(out.iterdir()))
            with self.assertRaises(ValueError):
                study.study(1, 1, 0, out / "other")

    def test_published_example_matches_independent_per_village_calculation(self):
        from nodera import protection

        seed = 10001
        rows = protection.simulate(study._config(seed), 12)["timeline"]
        for record in read(PUBLISHED)[:3]:
            arm = record["arm"]
            towns = [v for row in rows for v in row[arm]["villages"]]
            worst = min(Fraction(v["served"], v["need"]) for v in towns)
            self.assertEqual(Fraction(int(record["worst_num"]), int(record["worst_den"])), worst)
            self.assertEqual(int(record["served"]), sum(v["served"] for v in towns))
            self.assertEqual(int(record["closing"]), sum(v["stored"] for v in towns[-6:]))
            for base in ("commons", "local"):
                reference = [v for row in rows for v in row[base]["villages"]]
                gaps = [v["served"] - b["served"] for v, b in zip(towns, reference, strict=True)]
                self.assertEqual(int(record["observations_below_" + base]), sum(g < 0 for g in gaps))
                self.assertEqual(
                    int(record["villages_below_" + base]), sum(sum(gaps[i::6]) < 0 for i in range(6))
                )

    def test_all_published_pairs_and_tables(self):
        rows = read(PUBLISHED)
        report = (PUBLISHED / "study.md").read_text(encoding="utf-8")
        self.assertEqual(
            [(int(r["seed"]), r["arm"]) for r in rows],
            [(seed, arm) for seed in range(10001, 10129) for arm in ("local", "commons", "protected")],
        )
        for local, ordinary, safe in zip(rows[::3], rows[1::3], rows[2::3], strict=True):
            self.assertEqual(local["need"], ordinary["need"])
            self.assertEqual(local["need"], safe["need"])
            self.assertEqual(int(safe["served"]) - int(local["served"]), int(safe["sent"]))
            self.assertEqual(int(local["spill"]) - int(safe["spill"]), int(safe["sent"]))
            self.assertEqual(local["closing"], safe["closing"])
            self.assertEqual((safe["stock_differences"], safe["observations_below_local"]), ("0", "0"))
        for a, b in (("protected", "local"), ("protected", "commons"), ("commons", "local")):
            selected = [r for r in rows if r["arm"] == a]
            control = [r for r in rows if r["arm"] == b]
            gaps = [int(x["served"]) - int(y["served"]) for x, y in zip(selected, control, strict=True)]
            self.assertIn(
                f"| {study.ARMS[a]} − {study.ARMS[b]} | 총공급 | {sum(gaps) / 128:+,.2f} "
                f"| {min(gaps):+,.2f} ~ {max(gaps):+,.2f} | {sum(x > 0 for x in gaps)} "
                f"| {gaps.count(0)} | {sum(x < 0 for x in gaps)} |",
                report,
            )
            affected = sum(int(x["villages_below_" + b]) > 0 for x in selected)
            self.assertIn(f"| {affected} / 128 |", report)
