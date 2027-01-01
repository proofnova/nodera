"""Joint S06 simulations, prospective S13 tests and revocable public knowledge.

Only the sender uses its encoding. River agents propose interpretations from
their own past scores. Real predictions are sealed before their outcomes exist.
"""

import re
from copy import deepcopy

from .core import stream

PROTOCOL = "inquiry-v1"
WINDOW = 12
QUORUM = 2
PASS = 10
RETIRE = 5
EARLY = 24
RULE_FIELDS = ("id", "word", "meaning", "support", "trials", "roots", "state")


def found(seed, generation, condition, heritage, *, shifted=False):
    """Create a fresh cohort. Only certified interpretations and public works cross over."""
    if condition not in ("inherit", "reset") or generation < 1:
        raise ValueError("invalid generation")
    if (generation == 1 or condition == "reset") and any(heritage.values()):
        raise ValueError("founders and reset controls must start without heritage")
    glyphs = list("0123")
    stream(seed, "founders:sky", 0).shuffle(glyphs)
    # Sky communities receive distinct two-symbol alphabets. The benchmark
    # holds the same sender convention fixed in both arms, never its translation.
    alphabets = ["".join(glyphs[:2]), "".join(glyphs[2:])]
    if shifted:
        alphabets = [p[::-1] for p in alphabets]
    words = ["".join(sorted(pair)) for pair in alphabets]
    active = {}
    for item in heritage["rules"]:
        if not isinstance(item, dict) or item.keys() != set(RULE_FIELDS):
            raise ValueError("invalid public rule fields")
        key = item["id"]
        identity = isinstance(key, str) and re.fullmatch(r"g([1-9][0-9]*)[.]h[1-9][0-9]*", key)
        if (
            not identity
            or int(identity[1]) >= generation
            or any(type(item[k]) is not int for k in ("meaning", "support", "trials", "roots"))
        ):
            raise ValueError("invalid public rule origin")
        word = item["word"]
        if (
            word not in words
            or word in active
            or item["meaning"] not in (0, 1)
            or item["state"] != "accepted"
            or not QUORUM <= item["roots"] <= WINDOW
            or item["trials"] != WINDOW
            or not PASS <= item["support"] <= WINDOW
        ):
            raise ValueError("uncertified inherited interpretation")
        active[word] = _claim(dict(item), [], 0, None)
    return dict(
        protocol=PROTOCOL,
        condition=condition,
        generation=generation,
        alphabets=alphabets,
        words=words,
        works=deepcopy(heritage["works"]),
        inherited=len(active),
        active=active,
        offers={},
        pending={},
        reviews=[],
        discoveries=[],
        stats=dict.fromkeys(
            (
                "dreams",
                "proposals",
                "accepted",
                "rejected",
                "retired",
                "signals",
                "hits",
                "trials",
                "early_hits",
                "early_trials",
                "used",
                "correct",
                "without_rule_hits",
            ),
            0,
        ),
    )


def _claim(rule, authors, turn, event_id):
    return dict(rule=rule, authors=authors, made=turn, event_id=event_id, window=[])


def specialize(engine, contexts, options):
    """Construct local choices. Only sky senders use the private order of their alphabet."""
    society = engine.state["civilization"]
    river = [actor for actor, c in contexts.items() if c.a["region"] == "river"]
    priorities = {}
    sender = 0
    for actor, c in contexts.items():
        menu = options[actor]
        if c.a["region"] == "sky" and river:
            if "signal" in menu:
                pair = society["alphabets"][sender % 2]
                bit = c.a["memory"][-1]["value"]
                menu["signal"] = dict(
                    type="signal", to=river[(sender + c.turn) % len(river)], symbol=int(pair[bit])
                )
            sender += 1
            priorities[actor] = {"signal": 44, "publish": 4}
        else:
            # The channel under study is sky -> river. Other social tools remain available.
            menu.pop("signal", None)
            priorities[actor] = {"dream": 4, "listen": 2, "reply": 2}
    return priorities


def _readings(c, words):
    """At most one reading per dialect for a shared target. No private sender state."""
    seen = set()
    for event in c.a["inbox"]:
        if event["kind"] != "signal" or event["origin"] != "observed":
            continue
        symbol = str(event["data"]["symbol"])
        for word in words:
            if word not in seen and symbol in word:
                seen.add(word)
                yield word, word.index(symbol), event["event_id"]


def _evidence(c, word, since):
    # Scored, real messages only. Forked agents start with an empty score history.
    samples = []
    for score in reversed(c.a["history"]):
        if score["turn"] <= since:
            break
        for signal in score["signals"]:
            glyph = str(signal["symbol"])
            if glyph in word:
                samples.append(word.index(glyph) ^ score["actual"])
                break
        if len(samples) == 16:
            break
    return samples


def _imagine(c, word, samples):
    """Rehearse competing readings of hypothetical messages using a smoothed local model."""
    rng = stream(c.config.seed, "dream:" + c.id + ":" + word, c.turn)
    # Sample a hypothetical relative meaning from this actor's local experience.
    # Two symmetric pseudo-observations keep the less familiar alternative possible.
    urn = samples + [0, 1]
    errors = [0, 0]
    for _ in range(32):
        glyph = rng.randrange(2)
        imagined = glyph ^ rng.choice(urn)
        for meaning in (0, 1):
            errors[meaning] += int((glyph ^ meaning) != imagined)
    return errors


def _dream(c, society, word, event_id):
    """Respond to an earlier invitation, or leave a proposal for a later dreamer."""
    offer = society["offers"].get(word)
    root = c.a["root_id"]
    if offer and (offer["turn"] >= c.turn or offer["root"] == root):
        return
    since = society.get("reconsider", {}).get(word, 0)
    samples = _evidence(c, word, since)
    if len(samples) < 3:
        return
    errors = _imagine(c, word, samples)
    if not offer:
        if abs(errors[0] - errors[1]) < 6:
            return
        ref = c.emit(
            "dream_invitation",
            "S06",
            dict(word=word, errors=errors, root=root),
            origin="synthetic",
            sources=[event_id],
        )
        society["offers"][word] = dict(turn=c.turn, errors=errors, root=root, event_id=ref)
        return
    # Each coauthor contributes a separate imagined distribution. Compare the
    # joint loss for both interpretations; a challenge can undo the first choice.
    combined = [left + right for left, right in zip(offer["errors"], errors, strict=True)]
    active = society["active"].get(word)
    authors = [offer["root"], root]
    debate = c.emit(
        "joint_dream",
        "S06",
        dict(
            word=word,
            authors=authors,
            errors=errors,
            combined=combined,
            reviewing=active["rule"]["id"] if active else None,
            disagreement=(errors[0] < errors[1]) != (offer["errors"][0] < offer["errors"][1]),
        ),
        origin="synthetic",
        sources=[offer["event_id"], event_id],
    )
    del society["offers"][word]
    stats = society["stats"]
    stats["dreams"] += 1
    if active:
        # A surprise in an imagined world can request a fresh check by other
        # observers. Only real observations can change or retire a translation.
        meaning = active["rule"]["meaning"]
        challenged = combined[meaning] > combined[1 - meaning]
        ref = c.emit(
            "dream_audit",
            "S06",
            dict(id=active["rule"]["id"], challenged=challenged),
            origin="synthetic",
            sources=[active["event_id"], debate],
        )
        if challenged:
            active["challenge"] = {"critics": authors, "event_id": ref}
        return
    if abs(combined[0] - combined[1]) < 16:
        return
    stats["proposals"] += 1
    rule = dict(
        id=f"g{society['generation']}.h{stats['proposals']}",
        word=word,
        meaning=int(combined[1] < combined[0]),
    )
    ref = c.emit(
        "hypothesis", "S06", dict(**rule, authors=authors, trials=0), origin="synthetic", sources=[debate]
    )
    society["pending"][word] = _claim(rule, authors, c.turn, ref)


def exchange(engine, contexts, decisions, responses):
    """A paid dream can contribute to one joint investigation after settlement."""
    society = engine.state["civilization"]
    unexplored = [w for w in society["words"] if w not in society["active"] and w not in society["pending"]]
    available = unexplored or list(society["active"])
    for actor, c in contexts.items():
        if (
            c.a["region"] != "river"
            or responses[actor]["status"] != "accepted"
            or decisions[actor]["action"].get("type") != "dream"
        ):
            continue
        if available:
            word = c.rng.choice(available)
            if word not in society["pending"]:
                _dream(c, society, word, responses[actor]["event_id"])


def predict(engine, contexts, decisions, explicit):
    """Freeze live decisions and independent shadow forecasts before settlement."""
    society = engine.state["civilization"]
    eligible = {}
    for actor, c in contexts.items():
        if c.a["region"] != "river":
            continue
        applied = False
        for word, glyph, source in _readings(c, society["words"]):
            claim = society["active"].get(word) or society["pending"].get(word)
            if not claim or claim["made"] >= c.turn:
                continue
            rule = claim["rule"]
            forecast = glyph ^ rule["meaning"]
            # Human-supplied fixture predictions are part of the retry key.
            # A separate shadow forecast can still test the rule.
            if actor not in explicit and not applied and word in society["active"]:
                d = decisions[actor]
                d.update(
                    rule=rule["id"], without_rule=d["prediction"], prediction=forecast, method="community"
                )
                applied = True
            root = c.a["root_id"]
            if root not in claim["authors"] and c.turn < c.config.turns:
                eligible.setdefault(word, []).append((actor, root, forecast, glyph, source))
    for word, candidates in eligible.items():
        # All observers see the same river. One vote per word and target turn.
        claim = society["active"].get(word) or society["pending"][word]
        challenge = claim.get("challenge")
        if challenge:
            independent = [row for row in candidates if row[1] not in challenge["critics"]]
            if independent:
                candidates = independent
                del claim["challenge"]
            else:
                challenge = None
        actor, root, forecast, glyph, source = candidates[engine.turn % len(candidates)]
        record = dict(
            id=claim["rule"]["id"], word=word, root=root, turn=engine.turn, prediction=forecast, glyph=glyph
        )
        origins = [claim["event_id"], source]
        if challenge:
            origins.append(challenge["event_id"])
        ref = contexts[actor].emit("rule_forecast", "S09", record, sources=origins)
        society["reviews"].append(dict(**record, actor=actor, event_id=ref))


def _assess(c, society, review, score):
    word = review["word"]
    active = word in society["active"]
    claim = society["active"].get(word) or society["pending"][word]
    if (
        claim["rule"]["id"] != review["id"]
        or score["turn"] != review["turn"]
        or review["turn"] <= claim["made"]
        or score["turn"] != c.turn - 1
        or review["root"] in claim["authors"]
        or review["root"] != c.a["root_id"]
        or score.get("origin", "observed") != "observed"
        or type(score["actual"]) is not int
        or score["actual"] not in (0, 1)
    ):
        raise ValueError("invalid witness or prediction time")
    hit = review["prediction"] == score["actual"]
    ref = c.emit(
        "rule_evidence",
        "S09",
        dict(id=review["id"], root=review["root"], hit=hit, forecast_turn=score["turn"]),
        origin="observed",
        sources=[review["event_id"], score["event_id"]],
    )
    window = claim["window"]
    if window and window[-1]["turn"] >= c.turn:
        raise ValueError("duplicate target turn")
    window.append(dict(root=review["root"], glyph=review["glyph"], hit=hit, event_id=ref, turn=c.turn))
    del window[:-WINDOW]
    roots = len({vote["root"] for vote in window})
    if len(window) < WINDOW or roots < QUORUM or len({v["glyph"] for v in window}) < 2:
        return
    hits = sum(v["hit"] for v in window)
    if active and hits > RETIRE:
        return
    state = "retired" if active else ("accepted" if hits >= PASS else "rejected")
    verdict = dict(claim["rule"], support=hits, trials=WINDOW, roots=roots, state=state)
    ref = c.emit("rule_" + state, "S09", verdict, sources=[v["event_id"] for v in window])
    society["discoveries"].append(verdict)
    society["stats"][state] += 1
    if not active:
        del society["pending"][word]
    if state == "accepted":
        society["active"][word] = _claim(verdict, claim["authors"], c.turn, ref)
    else:
        society["active"].pop(word, None)
        society["offers"].pop(word, None)
        society.setdefault("reconsider", {})[word] = c.turn


def observe(engine, contexts):
    society = engine.state["civilization"]
    if engine.turn == 1:
        for claim in society["active"].values():
            claim["event_id"] = engine.emit("archive", "rule_inherited", "S09", claim["rule"], "derived", [])
    stats = society["stats"]
    for c in contexts.values():
        if c.a["region"] != "river":
            continue
        stats["signals"] += sum(e["kind"] == "signal" for e in c.a["inbox"])
        if not c.a["history"]:
            continue
        score = c.a["history"][-1]
        if score["turn"] != engine.turn - 1:
            continue
        stats["trials"] += 1
        stats["hits"] += int(score["correct"])
        if score["turn"] <= EARLY:
            stats["early_trials"] += 1
            stats["early_hits"] += int(score["correct"])
        if "rule" in score:
            stats["used"] += 1
            stats["correct"] += int(score["correct"])
            stats["without_rule_hits"] += int(score["without_rule"] == score["actual"])
    for review in society["reviews"]:
        c = contexts[review["actor"]]
        _assess(c, society, review, c.a["history"][-1])
    society["reviews"] = []
