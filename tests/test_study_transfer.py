"""Verify the frozen three-series replay independently, without accessing live downloads."""

import contextlib
import csv
import hashlib
import io
import json
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import study_transfer as study

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "reports" / "transfer"


def _rows(name):
    with (PUBLISHED / name).open(encoding="ascii", newline="") as fp:
        return list(csv.DictReader(fp))


def _storm(number, season, statuses, observed_year=None):
    header = f"AL{number:02d}{season}, TEST, {len(statuses)},\n"
    track = "".join(
        ",".join([f"{observed_year or season}0101", f"{hour:02d}35", "", status] + ["0"] * 17) + "\n"
        for hour, status in enumerate(statuses)
    )
    return (header + track).encode()


class TransferTests(unittest.TestCase):
    def test_hurricane_count_uses_unique_ids_header_seasons_and_any_hu_fix(self):
        base = b"".join(_storm(1, y, ["TS"]) for y in range(1880, 2021))
        first = _storm(2, 1921, ["TS", "HU", "HU", "EX"])
        other = _storm(3, 1921, ["HU"], observed_year=1922)
        counts = study._hurricanes(base + first + other)
        self.assertEqual((counts[1921], counts[1922], sum(counts.values())), (2, 0, 2))
        for bad in (
            base.replace(_storm(1, 1921, ["TS"]), b""),
            base + first + first,
            base + other.splitlines(keepends=True)[0],
            base + other.replace(b"HU", b"XX"),
            base + other.replace(b"19220101", b"19220231"),
        ):
            with self.assertRaises(ValueError):
                study._hurricanes(bad)

    def test_hemisphere_and_annual_column_are_explicit(self):
        raw = (
            b"Land-Ocean: Northern Hemispheric Means\nYear,Dec,J-D,D-N\n"
            + b"".join(f"{y},.71,-.01,.90\n".encode() for y in range(1880, 2021))
            + b"2021,***,***,***\n"
        )
        self.assertEqual(
            study._temperature(raw, "Northern"), dict.fromkeys(range(1880, 2021), Fraction(-1, 100))
        )
        for bad in (
            raw.replace(b"Northern", b"Southern"),
            raw.replace(b"D-N", b"J-D"),
            raw.replace(b"-.01", b"***", 1),
            raw.replace(b"1881", b"1880"),
        ):
            with self.assertRaises(ValueError):
                study._temperature(bad, "Northern")

    def test_snapshot_integrity_and_full_offline_reproduction(self):
        protocol = (ROOT / "docs" / "transfer-protocol.md").read_text(encoding="utf-8")
        files = study.generate()
        result = json.loads(files["summary.json"])
        self.assertEqual(result["protocol_commit"], "d3936b71b51efa1a061768ccf8e3f557ee44e49a")
        for series in result["series"].values():
            self.assertIn(series["source"]["sha256"], protocol)
            self.assertIn(series["source"]["url"], protocol)
        for name, raw in files.items():
            self.assertEqual(raw, (PUBLISHED / name).read_bytes().replace(b"\r\n", b"\n"))
            if name.endswith(".csv"):
                self.assertEqual(hashlib.sha256(raw).hexdigest(), result[Path(name).stem + "_sha256"])
        with (
            TemporaryDirectory() as tmp,
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            out = str(Path(tmp) / "generated")
            self.assertEqual(study.main(["--out", out]), 0)
            self.assertEqual(study.main(["--check", out]), 0)
            with self.assertRaises(SystemExit):
                study.main(["--out", out])
            (Path(out) / "summary.json").write_bytes(b"{}")
            with self.assertRaises(SystemExit):
                study.main(["--check", out])
            path = Path(tmp) / "north.csv"
            path.write_bytes(b"changed\n")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                study.generate(Path(tmp))
            with patch.object(study, "BUNDLED", path), self.assertRaisesRegex(ValueError, "SHA-256"):
                study.generate()
        with patch.object(study.history, "LOOKBACK", 11), self.assertRaises(ValueError):
            study.generate()

    def test_independent_integer_replay_including_1971_boundary_and_all_controls(self):
        annual = _rows("annual.csv")
        self.assertEqual([int(r["year"]) for r in annual], list(range(1880, 2021)))
        forecasts = _rows("forecasts.csv")
        self.assertEqual(len(forecasts), 300)
        result = json.loads((PUBLISHED / "summary.json").read_bytes())
        for key, column in (("north", "north_c"), ("south", "south_c"), ("atlantic", "atlantic_hurricanes")):
            rows = [r for r in forecasts if r["series"] == key]
            self.assertEqual([int(r["year"]) for r in rows], list(range(1921, 2021)))
            # Independent integer scale of 1/3000 degree or storm, since each window divides 30.
            cents = {int(r["year"]): int(Fraction(r[column]) * 100) for r in annual}

            def estimate(y, n):
                return sum(cents[t] for t in range(y - n, y)) * (30 // n)

            def loss(y, n):
                return abs(estimate(y, n) - 30 * cents[y])

            series = result["series"][key]
            for first, block in zip((1921, 1971), series["blocks"], strict=True):
                self.assertEqual((block["first_year"], block["last_year"]), (first, first + 49))
                errors = {n: [] for n in (1, 5, 10, 30)}
                choices, selected = [], []
                for y in range(first, first + 50):
                    row = rows[y - 1921]
                    winner = min(errors, key=lambda n: (sum(loss(t, n) for t in range(y - 10, y)), n))
                    self.assertEqual(int(row["choice_years"]), winner)
                    self.assertEqual(Fraction(row["observed"]), Fraction(cents[y], 100))
                    self.assertEqual(Fraction(row["coordinator_exact"]), Fraction(estimate(y, winner), 3000))
                    self.assertEqual(Fraction(row["mean_30_exact"]), Fraction(estimate(y, 30), 3000))
                    self.assertEqual(row["coordinator"], row[f"mean_{winner}"])
                    for n in errors:
                        self.assertAlmostEqual(float(row[f"mean_{n}"]), estimate(y, n) / 3000, places=11)
                        errors[n].append(loss(y, n))
                    choices.append(winner)
                    selected.append(loss(y, winner))
                self.assertEqual(Fraction(block["coordinator_mae_exact"]), Fraction(sum(selected), 150000))
                for n, values in errors.items():
                    fixed = block["fixed_windows"][str(n)]
                    self.assertEqual(Fraction(fixed["mae_exact"]), Fraction(sum(values), 150000))
                    self.assertEqual(fixed["years_selected"], choices.count(n))
                    gaps = [a - b for a, b in zip(selected, values, strict=True)]
                    self.assertEqual(fixed["coordinator_smaller"], sum(g < 0 for g in gaps))
                    self.assertEqual(fixed["equal"], gaps.count(0))
                    self.assertEqual(fixed["coordinator_larger"], sum(g > 0 for g in gaps))
                    self.assertEqual(fixed["coordinator_lower_mae"], sum(gaps) < 0)
                self.assertEqual(block["criterion_met"], all(sum(selected) < sum(errors[n]) for n in (1, 30)))
                self.assertFalse(block["criterion_met"])
            self.assertFalse(series["criterion_met"])
        self.assertFalse(result["criterion_met"])
