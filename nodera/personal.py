"""Personal services. Only the engine supplies scored decisions and real observations."""

from collections import Counter
from copy import deepcopy
from random import Random

from . import models

# All candidate situations and responses are data, never executable policy text.
CONDITIONS = ("missing", "sender_change", "delay", "reversal")
STRATEGIES = ("local", "signal", "hold", "invert")
TRANSFER = ("memory", "history", "frequencies", "learning", "personal", "social", "policy_version")


def _signals(a):
    return [e["data"] for e in a["inbox"] if e["kind"] == "signal"]


def local_prediction(a):
    bits = [m["value"] for m in a["memory"] if m["region"] == a["region"]]
    return models.predict(a["model"], bits)


def signal_prediction(frequencies, signals, fallback):
    """Pool evidence for the received sender/symbol pairs, without a dictionary."""
    low = high = 0
    for s in signals:
        counts = frequencies.get(s["sender"], {}).get(str(s["symbol"]), (0, 0))
        low += counts[0]
        high += counts[1]
    if low + high >= 2 and low != high:
        return int(high > low), "signal"
    return fallback, "local"


def predict(a):
    return signal_prediction(a["frequencies"], _signals(a), local_prediction(a))


def _number(c, n, low, high):
    c.require(type(n) is int and low <= n <= high)
    return n


def _range(c, action, start=1):
    lo, hi = action.get("start", start), action.get("end", c.turn)
    _number(c, lo, -127, c.turn)
    _number(c, hi, lo, c.turn)
    return lo, hi


def _history(c, event_id):
    c.require(isinstance(event_id, str))
    for row in reversed(c.a["history"]):
        if (
            row["event_id"] == event_id
            and row["turn"] < c.turn
            and row.get("origin", "observed") == "observed"
            and row.get("owner", c.id) == c.id
        ):
            return row
    c.require(False, "FORBIDDEN")


def _reference(c, event_id):
    """Resolve references from this actor's read set. Never dereference a global event ID."""
    c.require(isinstance(event_id, str))
    p = c.a["personal"]
    for mapping in (p.get("protected", {}), p.get("notes", {})):
        if event_id in mapping:
            return mapping[event_id]
    for rows in (c.a["memory"], c.a["history"]):
        for row in reversed(rows):
            if row["event_id"] == event_id:
                return row
    c.require(False, "FORBIDDEN")


def _sleep(c, action):
    c.fields(action, optional=("start", "end", "keep"))
    lo, hi = _range(c, action, -127)
    keep = action.get("keep", [])
    c.require(isinstance(keep, list) and all(isinstance(i, str) for i in keep))
    saved = {i: _reference(c, i) for i in keep}
    memory = c.a["memory"]
    updated, by_id = [], {}
    for item in memory:
        if lo <= item["turn"] <= hi:
            if item["event_id"] in by_id:
                continue
            by_id[item["event_id"]] = item
        updated.append(item)
    p = c.a["personal"]
    p.setdefault("protected", {}).update(saved)
    # Keep recent observations in order. Store older groups as counts with
    # ordered provenance, so an equal bit at a different time is never lost.
    older = [m for m in by_id.values() if m["turn"] <= c.turn - 8]
    summary = {
        "summary_id": c.eid,
        "frequencies": dict(Counter(f"{m['region']}:{m['value']}" for m in older)),
        "source_event_ids": [m["event_id"] for m in older],
    }
    p["summary"] = summary
    c.a["memory"] = updated
    return {**summary, "before": len(memory), "after": len(updated), "keep": list(p["protected"])}


def _matches(row, symbol, sender=None):
    if symbol is None:
        return not row["signals"]
    return any(s["symbol"] == symbol and (sender is None or s["sender"] == sender) for s in row["signals"])


def _dejavu(c, action):
    from .core import COST

    c.fields(action, "symbol", "prediction", "plan", optional=("region",))
    symbol, plan = action["symbol"], action["plan"]
    if symbol is not None:
        _number(c, symbol, 0, 3)
    _number(c, action["prediction"], 0, 1)
    c.require(isinstance(plan, str) and plan in COST)
    region = action.get("region", c.a["region"])
    c.require(region in ("sky", "river"))
    rows = [
        r
        for r in c.a["history"]
        if c.turn - 32 <= r["turn"] < c.turn
        and r["region"] == region
        and r["prediction"] == action["prediction"]
        and r["action"] == plan
        and _matches(r, symbol)
    ]
    matches = [r["event_id"] for r in rows if not r["correct"]]
    return {
        "warning": len(matches) >= 2,
        "matches": matches,
        "samples": len(rows),
        "insufficient": len(rows) < 2,
        "source_event_ids": matches,
    }


def _mirror(c, action):
    c.fields(action, "symbol", "expected", optional=("evidence", "region", "sender", "start", "end"))
    lo, hi = _range(c, action)
    expected = _number(c, action["expected"], 0, 1)
    symbol = _number(c, action["symbol"], 0, 3)
    region = action.get("region", c.a["region"])
    c.require(region in ("sky", "river"))
    sender = action.get("sender")
    c.require(sender is None or isinstance(sender, str))
    evidence = action.get("evidence")
    if evidence is None:
        rows = c.a["history"]
    else:
        c.require(isinstance(evidence, list) and all(isinstance(i, str) for i in evidence))
        rows = [_history(c, i) for i in dict.fromkeys(evidence)]
    opens = c.a["social"].get("open_events", {})
    opened = {
        v["turn"]: (opens[letter_id], v["value"])
        for letter_id, v in c.a["social"].get("opened", {}).items()
        if v["region"] == region and letter_id in opens
    }
    checked, counterexamples = [], []
    for r in rows:
        if not lo <= r["turn"] <= hi or not _matches(r, symbol, sender):
            continue
        if r["region"] == region:
            event_id, actual = r["event_id"], r["actual"]
        elif r["turn"] + 1 in opened:
            event_id, actual = opened[r["turn"] + 1]
            checked.append(r["event_id"])
        else:
            continue
        checked.append(event_id)
        if actual != expected:
            counterexamples.append(event_id)
    return {
        "status": "contradicted" if counterexamples else "unverified",
        "counterexamples": counterexamples,
        "source_event_ids": checked,
        "alternative": {"symbol": symbol, "expected": 1 - expected, "region": region},
    }


def _blind_spot(c, action):
    c.fields(action, "plan", "assumptions", optional=("start", "end"))
    c.require(action["plan"] in STRATEGIES)
    lo, hi = _range(c, action)
    assumptions = action["assumptions"]
    c.require(isinstance(assumptions, list) and assumptions and all(x in CONDITIONS for x in assumptions))
    rows = [r for r in c.a["history"] if lo <= r["turn"] <= hi]
    counts = Counter()
    previous = None
    for r in rows:
        senders = {s["sender"] for s in r["signals"]}
        counts["missing"] += not senders
        if previous is not None:
            prior = {s["sender"] for s in previous["signals"]}
            counts["sender_change"] += bool(senders and prior and senders != prior)
            counts["delay"] += r["turn"] > previous["turn"] + 1
            counts["reversal"] += r["actual"] != previous["actual"]
        previous = r
    missing = [x for x in dict.fromkeys(assumptions) if not counts[x]]
    return {
        "missing": missing,
        "evidence": {x: counts[x] for x in assumptions},
        "experiments": [
            {"condition": x, "count": 1, "steps": 2, "strategy": action["plan"]} for x in missing
        ],
        "source_event_ids": [r["event_id"] for r in rows],
    }


def _replay(c, action):
    c.fields(action, "event_id", "alternative", optional=("steps",))
    first = _history(c, action["event_id"])
    steps = _number(c, action.get("steps", 1), 1, 8)
    intervention = action["alternative"]
    skip_action = isinstance(intervention, dict)
    if skip_action:
        c.require(set(intervention) == {"type", "prediction"} and intervention["type"] == "wait")
        intervention = intervention["prediction"]
    alternative = _number(c, intervention, 0, 1)
    rows = [
        r for r in c.a["history"] if first["turn"] <= r["turn"] < first["turn"] + steps and r["turn"] < c.turn
    ]
    # Hold later decisions fixed. At the selected turn the agent can change
    # its prediction and optionally abstain from the original paid action.
    original, alternate, changed = [], [], []
    for index, r in enumerate(rows):
        decision = r["prediction"] if index else alternative
        if decision != r["prediction"] or index == 0 and skip_action and r["action"] != "wait":
            changed.append(r["turn"])
        original.append(int(r["prediction"] == r["actual"]))
        alternate.append(int(decision == r["actual"]))
    cost = sum(r["cost"] for r in rows)
    return {
        "origin": "replay",
        "source_event_ids": [r["event_id"] for r in rows],
        "original": {"accuracy": sum(original) / len(rows), "cost": cost},
        "alternative": {
            "accuracy": sum(alternate) / len(rows),
            "cost": cost - first["cost"] if skip_action else cost,
        },
        "changed": changed,
        "steps": len(rows),
        "limit": 8,
        "peer_response": "not_evaluable",
        "model": c.a["model"],
    }


def _dream(c, action):
    c.fields(action, "condition", optional=("count", "steps", "strategy"))
    condition = action["condition"]
    c.require(condition in CONDITIONS)
    strategy = action.get("strategy", "signal")
    c.require(strategy in STRATEGIES)
    count = _number(c, action.get("count", 8), 1, 8)
    steps = _number(c, action.get("steps", 8), 1, 8)
    seed = f"{c.config.seed}:dream:{c.id}:{c.turn}"
    rng = Random(seed)
    failures = Counter()
    for _ in range(count):
        bits = [rng.randrange(2), rng.randrange(2)]
        table = {}
        for i in range(steps):
            actual = 1 - bits[-1] if condition == "reversal" else rng.randrange(2)
            symbol = bits[-1] if condition == "delay" else actual
            sender = str(i % 2) if condition == "sender_change" else "0"
            signals = [] if condition == "missing" else [{"sender": sender, "symbol": symbol}]
            local = models.predict(c.a["model"], bits)
            decisions = {
                "local": local,
                "hold": bits[-1],
                "invert": 1 - bits[-1],
                "signal": signal_prediction(table, signals, local)[0],
            }
            for name, decision in decisions.items():
                failures[name] += decision != actual
            if signals:
                table.setdefault(sender, {}).setdefault(str(symbol), [0, 0])[actual] += 1
            bits.append(actual)
    rates = {name: fails / (count * steps) for name, fails in failures.items()}
    return {
        "origin": "synthetic",
        "condition": condition,
        "seed": seed,
        "count": count,
        "steps": steps,
        "limit": [8, 8],
        "model": c.a["model"],
        "failure_rates": rates,
        "failure_rate": rates[strategy],
        "vulnerable": [condition] if rates[strategy] >= 0.5 else [],
        "candidate": min((s for s in STRATEGIES if s != strategy), key=rates.get),
    }


def _share_case(c, action):
    c.fields(action, "failure", "response")
    failure = _history(c, action["failure"])
    response = _history(c, action["response"])
    c.require(
        not failure["correct"]
        and failure["turn"] < response["turn"]
        and failure["region"] == response["region"]
    )
    cases = c.state["personal"].setdefault("cases", {})
    if failure["event_id"] in cases:
        return {"duplicate": True, "source_event_ids": [failure["event_id"]]}
    # The private evidence keys, publishing turn and root stay in the engine.
    # Consumers only receive counts from _instinct after the two-root check.
    cases[failure["event_id"]] = {
        "root": c.a["root_id"],
        "published": c.turn,
        "region": failure["region"],
        "prediction": failure["prediction"],
        "response": response["method"],
        "success": response["correct"],
    }
    c.a["personal"].setdefault("shared", {})[failure["event_id"]] = True
    return {"duplicate": False, "source_event_ids": [failure["event_id"], response["event_id"]]}


def _instinct(c, action):
    c.fields(action, "region", "prediction", "response")
    c.require(action["region"] in ("sky", "river") and action["response"] in ("local", "signal"))
    _number(c, action["prediction"], 0, 1)
    # One lazily built index per decision barrier, never updated by same-turn shares.
    stats = getattr(c.peers, "case_stats", None)
    if stats is None:
        stats = {}
        for record in c.state["personal"].get("cases", {}).values():
            if record["published"] >= c.turn:
                continue
            key = (record["region"], record["prediction"], record["response"])
            by_root, totals = stats.setdefault(key, ({}, [0, 0]))
            own = by_root.setdefault(record["root"], [0, 0])
            index = int(record["success"])
            own[index] += 1
            totals[index] += 1
        if hasattr(c.peers, "case_stats"):
            c.peers.case_stats = stats
    group = (action["region"], action["prediction"], action["response"])
    by_root, totals = stats.get(group, ({}, (0, 0)))
    root = c.a["root_id"]
    roots = len(by_root) - (root in by_root)
    if roots < 2:
        return {"insufficient": True}
    excluded = by_root.get(root, (0, 0))
    successes = totals[1] - excluded[1]
    failures = totals[0] - excluded[0]
    return {
        "region": action["region"],
        "prediction": action["prediction"],
        "response": action["response"],
        "roots": roots,
        "insufficient": False,
        "successes": successes,
        "failures": failures,
    }


def _migrate(c, action):
    from .core import COST, SERVICE

    c.fields(action, "target", optional=("policy_version",))
    target = action["target"]
    version = action.get("policy_version", c.a["policy_version"])
    c.require(isinstance(target, str) and (target in models.WINDOWS or target == "incompatible"))
    c.require(version == "v1")
    previous = c.a["model"]
    # A model receives only the portable contract. Money, identity and authority
    # to open a sealed letter remain with the engine.
    contract = {k: c.a[k] for k in TRANSFER}
    contract["allowed"] = {k: v for k, v in COST.items() if c.config.enabled(SERVICE[k])}
    imported = deepcopy(contract)
    if target == "incompatible":
        # Registered negative-control adapter used to exercise rejection/rollback.
        imported.pop("frequencies")
    before = models.validate(previous)
    after = models.validate(target) if target in models.WINDOWS else None
    protected = contract["personal"].get("protected", {})
    retained = imported.get("personal", {}).get("protected", {})
    preserved = sum(retained.get(k) == v for k, v in protected.items())
    if not set(TRANSFER) <= imported.keys():
        reason = "missing_state"
    elif imported != contract or imported["policy_version"] != version:
        reason = "contract_violation"
    elif after is None or (before - after) * 100 > 5 * len(models.VALIDATION):
        reason = "accuracy_drop"
    else:
        reason = None
        # Both adapters use the same portable representation. Only the model
        # selector changes; retiring the old model cannot delete any records.
        c.a["personal"]["pending_model"] = target
    return {
        "switched": reason is None,
        "rollback": reason is not None,
        "reason": reason,
        "required": len(protected),
        "preserved": preserved,
        "previous": previous,
        "model": previous if reason else target,
        "policy_version": version,
        "before_hits": before,
        "after_hits": after,
        "cases": len(models.VALIDATION),
        "effective_turn": None if reason else c.turn + 1,
    }


def _schedule(c, action):
    c.fields(action, "memo", "condition", "expires", optional=("value",))
    earliest = c.session * c.config.session_length + 1
    expires = _number(c, action["expires"], earliest, c.config.turns)
    condition, value = action["condition"], action.get("value")
    if condition == "next_session":
        c.require("value" not in action)
    elif condition == "symbol":
        _number(c, value, 0, 3)
    elif condition == "turn":
        _number(c, value, earliest, expires)
    elif condition == "streak":
        _number(c, value, 1, expires)
    else:
        c.require(False)
    memo = action["memo"]
    snapshot = _reference(c, memo)
    p = c.a["personal"]
    p.setdefault("protected", {})[memo] = snapshot
    item = {
        "schedule_id": c.eid,
        "recipient": c.id,
        "first_session": c.session + 1,
        "condition": condition,
        "value": value,
        "expires": expires,
        "memo": memo,
        "status": "pending",
    }
    p.setdefault("schedules", {})[c.eid] = item
    return {**item, "source_event_ids": [memo]}


def _expire(c, item):
    item["status"] = "expired"
    c.emit("expired", "S10", {"schedule_id": item["schedule_id"]}, sources=[item["schedule_id"]])


def begin(c):
    """Promote validated models and resolve eligible one-shot reservations."""
    p = c.a["personal"]
    if "pending_model" in p:
        c.a["model"] = p.pop("pending_model")
    for item in p.get("schedules", {}).values():
        if item["status"] != "pending" or c.session < item["first_session"]:
            continue
        if c.turn > item["expires"]:
            _expire(c, item)
            continue
        condition, value = item["condition"], item["value"]
        if (
            condition == "next_session"
            or condition == "turn"
            and c.turn >= value
            or condition == "symbol"
            and any(s["symbol"] == value for s in _signals(c.a))
            or condition == "streak"
            and c.a["streak"] >= value
        ):
            data = {k: item[k] for k in ("schedule_id", "memo", "condition")}
            sources = [item["schedule_id"], item["memo"]]
            eid = c.emit("reminder", "S10", data, sources=sources)
            item.update(status="delivered", delivered_at=c.turn)
            c.a["inbox"].append(
                {
                    "event_id": eid,
                    "kind": "reminder",
                    "data": data,
                    "turn": c.turn,
                    "service_id": "S10",
                    "source_event_ids": sources,
                }
            )


def finish(c):
    for item in c.a["personal"].get("schedules", {}).values():
        if item["status"] == "pending":
            _expire(c, item)


_HANDLERS = {
    "sleep": _sleep,
    "dejavu": _dejavu,
    "mirror": _mirror,
    "replay": _replay,
    "migrate": _migrate,
    "dream": _dream,
    "blind_spot": _blind_spot,
    "share_case": _share_case,
    "instinct": _instinct,
    "schedule": _schedule,
}


def handle(c, action):
    result = _HANDLERS[action["type"]](c, action)
    if action["type"] in ("replay", "dream"):
        notes = c.a["personal"].setdefault("notes", {})
        notes[c.eid] = result.copy()
        if len(notes) > 128:
            notes.pop(next(iter(notes)))
    return result


def candidates(c):
    """Construct input examples using only private, already disclosed evidence."""
    a, p = c.a, c.a["personal"]
    rows = a["history"]
    actions = []
    if a["memory"]:
        actions.append({"type": "sleep"})
        if c.session * c.config.session_length < c.config.turns:
            notes = p.get("notes", {})
            memo = next(reversed(notes), a["memory"][-1]["event_id"])
            actions.append(
                {"type": "schedule", "memo": memo, "condition": "next_session", "expires": c.config.turns}
            )
    if c.turn < c.config.turns:
        actions.append({"type": "migrate", "target": "long" if a["model"] == "short" else "short"})
    missing = a["last_result"].get("missing") or CONDITIONS
    actions.append({"type": "dream", "condition": c.rng.choice(missing)})
    if not rows:
        return actions
    actions.append({"type": "blind_spot", "assumptions": list(CONDITIONS), "plan": "signal"})
    decision = c.rng.choice(rows)
    actions.append(
        {"type": "replay", "event_id": decision["event_id"], "alternative": 1 - decision["prediction"]}
    )
    failure = next((r for r in reversed(rows[-32:]) if not r["correct"]), None)
    if failure:
        symbol = failure["signals"][0]["symbol"] if failure["signals"] else None
        actions.append(
            {
                "type": "dejavu",
                "plan": failure["action"],
                "symbol": symbol,
                "prediction": failure["prediction"],
            }
        )
        actions.append(
            {
                "type": "instinct",
                "region": failure["region"],
                "prediction": failure["prediction"],
                "response": "local",
            }
        )
    shared = p.get("shared", {})
    for i in range(len(rows) - 2, -1, -1):
        if not rows[i]["correct"] and rows[i]["event_id"] not in shared:
            actions.append(
                {"type": "share_case", "failure": rows[i]["event_id"], "response": rows[i + 1]["event_id"]}
            )
            break
    signal_row = next((r for r in reversed(rows) if r["signals"]), None)
    if signal_row:
        s = signal_row["signals"][0]
        freq = a["frequencies"].get(s["sender"], {}).get(str(s["symbol"]), [0, 0])
        actions.append({"type": "mirror", "symbol": s["symbol"], "expected": int(freq[1] > freq[0])})
    return actions
