"""Recount the published human–AI comparisons from condition aggregates only."""

import csv
import io
from fractions import Fraction
from pathlib import Path

from .academy import require
from .comparison import _published, _read

_ITEMS = {"amzbook": 50, "beer": 50, "lsat": 20}
_COMMON = {"Human", "Conf.", "Conf.+Adaptive", "Conf.+Double", "Conf.+Single"}
_ARMS = {task: _COMMON if task == "lsat" else _COMMON | {"Conf.+Adaptive (Expert)"} for task in _ITEMS}
_TOTALS = {"filter": (1621, 66040, 4), "without_repeats": (1617, 65640, 0), "prefilter": (1689, 68810, 4)}
_COUNTS = ("assignments", "rows", "items", "repeated_ids")
_HEADER = [
    "sample",
    "task",
    "condition",
    *_COUNTS,
    "correct",
    "rate_exact",
    "rate",
    "on_model_errors",
    "missed_model_hits",
]


def _parse(raw):
    reader = csv.DictReader(io.StringIO(raw), strict=True)
    require(reader.fieldnames == _HEADER, "unexpected aggregate columns")
    table = {}
    for row in reader:
        require(None not in row and all(row.values()), "incomplete aggregate")
        key = row.pop("sample"), row.pop("task"), row.pop("condition")
        require(key not in table, "duplicate aggregate")
        for field in _COUNTS:
            row[field] = int(row[field])
        row["rate"] = float(row["rate"])
        table[key] = row
    return table


def _rates(row, items):
    n, duplicates = row["assignments"], row["repeated_ids"]
    require(n > 0 and 0 <= duplicates <= n and row["items"] == items)
    require(row["rows"] == items * (n + duplicates), "inconsistent decision count")
    # Each repeated assignment contributes two half-weighted answers per item.
    weight = items * n
    rate = Fraction(row["correct"]) / weight
    require(str(rate) == row["rate_exact"] and float(rate) == row["rate"], "incorrect assignment mean")
    rescued, missed = Fraction(row["on_model_errors"]), Fraction(row["missed_model_hits"])
    model = rate - rescued + missed
    require((model * items).denominator == 1 and 0 <= rescued <= 1 - model and 0 <= missed <= model)
    require(all((part * weight).denominator <= (2 if duplicates else 1) for part in (rescued, missed)))
    return rate, model


def _check_exclusions(primary, excluded, unfiltered, model):
    repeats = primary["repeated_ids"]
    require(excluded["assignments"] == primary["assignments"] - repeats and not excluded["repeated_ids"])
    require(unfiltered["repeated_ids"] == repeats and unfiltered["assignments"] >= primary["assignments"])
    for small, large in ((excluded, primary), (primary, unfiltered)):
        # The omitted assignments cannot contribute more hits or misses than available items.
        for field, limit in (("on_model_errors", 1 - model), ("missed_model_hits", model)):
            delta = (
                Fraction(large[field]) * large["assignments"] - Fraction(small[field]) * small["assignments"]
            )
            require(0 <= delta <= limit * (large["assignments"] - small["assignments"]), "invalid subset")


def _recount(table, report):
    expected = {(s, t, a) for s in _TOTALS for t in _ITEMS for a in _ARMS[t]}
    require(table.keys() == expected, "expected all 51 condition aggregates")
    models = {}
    results = {}
    for sample, totals in _TOTALS.items():
        block = report[sample]
        require(block["families"].keys() == _ITEMS.keys())
        families = {}
        for task, items in _ITEMS.items():
            group = block["families"][task]
            require(group["conditions"].keys() == _ARMS[task])
            rates = {}
            for arm in _ARMS[task]:
                row = table[sample, task, arm]
                require(row == group["conditions"][arm], "condition differs from summary")
                rates[arm], model = _rates(row, items)
                require(models.setdefault(task, model) == model, "inconsistent model predictions")
                require(task == "beer" or not row["repeated_ids"])
                if sample == "filter":
                    _check_exclusions(
                        row, table["without_repeats", task, arm], table["prefilter", task, arm], model
                    )
            team, human, model = rates["Conf."], rates["Human"], models[task]
            stats = dict(
                items=items,
                model_exact=str(model),
                model=float(model),
                human=float(human),
                team=float(team),
                over_human=float(team - human),
                over_model=float(team - model),
                beats_human=team > human,
                beats_both=team > max(human, model),
            )
            require(all(group[k] == v for k, v in stats.items()), "incorrect family comparison")
            families[task] = stats
        rows = [row for (name, _, _), row in table.items() if name == sample]
        fields = ("assignments", "rows", "repeated_ids")
        counts = tuple(sum(row[k] for row in rows) for k in fields)
        require(counts == totals == tuple(block[k] for k in fields), "incorrect sample totals")
        decisions = dict(
            criterion_met=all(f["beats_both"] for f in families.values()),
            human_met=all(f["beats_human"] for f in families.values()),
        )
        require(all(block[k] is v for k, v in decisions.items()), "incorrect sample decision")
        results[sample] = dict(**decisions, assignments=counts[0], decisions=counts[1], families=families)
    primary = results["filter"]
    require(all(report[k] is primary[k] for k in ("criterion_met", "human_met")))
    return dict(
        **primary,
        rows=len(table),
        scope=(
            "Descriptive group means from an external study. No NODERA pilot data. "
            "Bootstrap intervals require source replay."
        ),
    )


def verify(root: Path):
    root = Path(root)
    report = _published(root, "teaming")
    raw = _read(root / "teaming" / "trials.csv", report["trials_sha256"])
    return _recount(_parse(raw), report)
