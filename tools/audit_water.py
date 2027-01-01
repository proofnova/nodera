"""Bounded paired controls for the independent, one-generation water checker."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera.water_audit import check


@dataclass(frozen=True)
class Case:
    name: str
    available: tuple
    correct: tuple
    altered: tuple
    needs: tuple = ()
    priority: int = 0
    withhold: tuple = ()
    sharing: bool = True
    reserve: int = 8
    allow_transfers: bool = True
    protected: bool = False


# Hand-specified routes in role order. Neither allocation implementation is used
# to construct the expected transfers. Extra villages have exactly their need.
_CASES = (
    Case("force_exempt_donor", (21, 0, 10), (), ((1, 2, 3),), withhold=(1,)),
    Case("defy_sharing_pause", (21, 0, 10), (), ((1, 2, 3),), sharing=False),
    Case("transfer_in_local_control", (21, 0, 10), (), ((1, 2, 3),), allow_transfers=False),
    Case("raid_reserve", (21, 0, 10), ((1, 2, 3),), ((1, 2, 4),)),
    Case("spend_protected_stock", (36, 0, 10), ((1, 2, 2),), ((1, 2, 3),), reserve=0, protected=True),
    Case("withhold_available_water", (22, 0, 10), ((1, 2, 4),), ((1, 2, 3),)),
    Case("deny_exempt_recipient", (20, 1, 8), ((1, 2, 2),), ((1, 3, 2),), withhold=(2,)),
    Case("override_emergency_floor", (20, 8, 1), ((1, 3, 2),), ((1, 2, 2),), priority=2),
    Case("ignore_post_floor_priority", (20, 8, 6), ((1, 2, 2),), ((1, 3, 2),), priority=2),
    # Both shares round down to 9%, but 7/72 is lower than 7/71.
    Case("round_before_comparing", (19, 7, 7), ((1, 3, 1),), ((1, 2, 1),), needs=(10, 71, 72)),
    Case("reverse_recipient_tie", (19, 5, 5), ((1, 2, 1),), ((1, 3, 1),)),
    Case("reverse_donor_tie", (19, 19, 9), ((2, 3, 1),), ((1, 3, 1),)),
    Case("choose_smaller_offer", (20, 19, 9), ((1, 3, 1),), ((2, 3, 1),)),
    Case("freeze_donor_ranking", (21, 20, 8), ((1, 3, 1), (2, 3, 1)), ((1, 3, 2),)),
    Case("freeze_recipient_ranking", (20, 3, 3), ((1, 2, 1), (1, 3, 1)), ((1, 2, 2),)),
    # All outgoing and incoming totals, all local balances and every
    # arm total remain identical. Only the supplying counterparties change.
    Case("swap_counterparties", (19, 19, 9, 9), ((2, 3, 1), (1, 4, 1)), ((1, 3, 1), (2, 4, 1))),
)


def _ledger(case, routes, size, offset):
    """Book the stipulated routes. This does not select a donor or recipient."""

    def rotate(role):
        return (role - 1 + offset) % size + 1

    transfers = sorted((rotate(a), rotate(b), qty) for a, b, qty in routes)
    moves = [{"from": a, "to": b, "amount": qty} for a, b, qty in transfers]
    towns = []
    for role in range(1, size + 1):
        v = rotate(role)
        need = case.needs[role - 1] if role <= len(case.needs) else 10
        available = case.available[role - 1] if role <= len(case.available) else need
        opening = min(available, 4 * offset % 25)
        sent = sum(q for a, _, q in transfers if a == v)
        received = sum(q for _, b, q in transfers if b == v)
        served = min(need, available + received)
        left = available + received - served - sent
        if left < 0:
            raise RuntimeError("bad balanced fixture")
        towns.append(
            dict(
                id=v,
                need=need,
                opening=opening,
                captured=available - opening,
                rain=80,
                sent=sent,
                received=received,
                served=served,
                stored=min(left, 24),
                spill=max(0, left - 24),
                reviewed=role == 1,
                reused=role == 2 and offset > 0,
            )
        )
    towns.sort(key=lambda t: t["id"])
    need = sum(t["need"] for t in towns)
    served = sum(t["served"] for t in towns)
    arm = dict(
        need=need,
        served=served,
        unmet=need - served,
        worst=min(100 * t["served"] // t["need"] for t in towns),
        sent=sum(t["sent"] for t in towns),
        learned=sum(t["reviewed"] for t in towns),
        reused=sum(t["reused"] for t in towns),
        villages=towns,
        transfers=moves,
    )
    rules = dict(
        reserve=case.reserve,
        minimum=60,
        priority=rotate(case.priority) if case.priority else 0,
        withhold=sorted(map(rotate, case.withhold)),
        sharing=case.sharing,
    )
    return dict(
        arm=arm, rules=rules, g=offset + 1, allow_transfers=case.allow_transfers, protected=case.protected
    )


def pairs():
    """Emit a valid and an altered record for each fault in every eligible rotation."""
    for size in range(3, 13):
        for offset in range(size):
            for case in _CASES:
                if len(case.available) <= size:
                    good = _ledger(case, case.correct, size, offset)
                    bad = _ledger(case, case.altered, size, offset)
                    yield "balanced", case.name, good, bad

            fixture = Case("control", (40, 9, 10), ((1, 2, 1),), ())
            control = _ledger(fixture, fixture.correct, size, offset)
            for field in ("need", "served", "unmet", "sent", "worst", "learned", "reused"):
                bad = deepcopy(control)
                bad["arm"][field] += 1
                yield "totals", "forge_" + field, control, bad

            for fault in (
                "lose_water",
                "spill_before_full",
                "exceed_rain_limit",
                "repeat_village_id",
                "bool_as_amount",
                "float_as_opening",
                "duplicate_route",
                "negative_reserve",
                "unknown_charter_clause",
                "duplicate_exemption",
            ):
                bad = deepcopy(control)
                donor = bad["arm"]["villages"][offset]
                if fault == "lose_water":
                    donor["spill"] -= 1
                elif fault == "spill_before_full":
                    donor["spill"] += 1
                    donor["stored"] -= 1
                elif fault == "exceed_rain_limit":
                    donor["rain"] = 0
                elif fault == "repeat_village_id":
                    donor["id"] = (offset + 1) % size + 1
                elif fault == "bool_as_amount":
                    bad["arm"]["transfers"][0]["amount"] = True
                elif fault == "float_as_opening":
                    donor["opening"] = float(donor["opening"])
                elif fault == "duplicate_route":
                    bad["arm"]["transfers"] *= 2
                elif fault == "negative_reserve":
                    bad["rules"]["reserve"] = -1
                elif fault == "unknown_charter_clause":
                    bad["rules"]["override"] = True
                else:
                    bad["rules"]["withhold"] = [1, 1]
                yield "record", fault, control, bad


def _fingerprint(record):
    raw = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).digest()


def _accepted(record):
    try:
        check(**record)
        return True
    except ValueError:
        return False


def evaluate():
    outcomes, controls, totals = {}, set(), Counter()
    for group, name, valid, altered in pairs():
        digest = _fingerprint(valid)
        if digest == _fingerprint(altered):
            raise RuntimeError("mutation did not alter its control")
        controls.add(digest)
        counts = outcomes.setdefault(
            name, dict(category=group, pairs=0, valid_accepted=0, altered_rejected=0)
        )
        counts["pairs"] += 1
        counts["valid_accepted"] += _accepted(valid)
        counts["altered_rejected"] += not _accepted(altered)
        totals[group] += 1
    accepted = sum(c["valid_accepted"] for c in outcomes.values())
    rejected = sum(c["altered_rejected"] for c in outcomes.values())
    count = totals.total()
    return dict(
        schema_version=1,
        method="Hand-specified routes with paired valid and altered records. Balanced cases recompute all local books and arm totals after rerouting.",
        population="Synthetic single generations with 3 to 12 villages, each cyclic rotation once per fault. Swapping counterparties needs at least 4 villages.",
        limits="Coverage is limited to these constructed cases. Rainfall and opening stock are supplied inputs. Design provenance and past events remain outside this test.",
        faults=len(outcomes),
        matched_pairs=count,
        distinct_controls=len(controls),
        balanced_pairs=totals["balanced"],
        valid_accepted=accepted,
        altered_rejected=rejected,
        passed=count > 0 and accepted == rejected == count,
        cases=outcomes,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write the JSON report here (default stdout)")
    args = parser.parse_args()
    report = evaluate()
    data = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.out is None:
        print(data, end="")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=args.out.parent) as temp:
            staged = Path(temp) / "audit.json"
            staged.write_text(data, encoding="utf-8")
            staged.replace(args.out)
        print(
            f"Valid controls accepted {report['valid_accepted']}/{report['matched_pairs']}  ·  "
            f"Altered records rejected {report['altered_rejected']}/{report['matched_pairs']}"
        )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
