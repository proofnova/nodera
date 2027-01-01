"""Communication, branch mail, private interpretation checks and symbolic works."""

from collections import Counter


def benchmark(bar: list[int], order: int) -> list[float]:
    """T04 only. Freeze counts within each bar and provide circular test context."""
    if len(bar) != 8 or not 1 <= order < 8:
        raise ValueError("expected eight symbols and a context of length 1 to 7")
    table = {}
    scores = []
    for _ in range(8):
        correct = 0
        samples = []
        for i, actual in enumerate(bar):
            key = tuple(bar[j] for j in range(i - order, i))
            counts = table.setdefault(key, Counter())
            best = max(counts.values(), default=0)
            winners = [k for k, n in counts.items() if n == best]
            correct += 0.5 if len(winners) != 1 else int(actual == winners[0])
            samples.append((key, actual))
        for key, actual in samples:
            table[key][actual] += 1
        scores.append(correct / 8)
    return scores


def _play(symbols, history):
    """Predict, then reveal one symbol at a time. No circular primer in normal play."""
    table = history.setdefault("table", {})
    context = history.get("context", "")
    hits = []
    for _ in range(8):
        correct = 0
        for index in range(8):
            counts = table.setdefault(context, [0] * 4)
            prediction = counts.index(max(counts))
            actual = symbols[index]
            correct += prediction == actual
            counts[actual] += 1
            context = (context + str(actual))[-3:]
        hits.append(correct)
    history.update(context=context, hits=hits, mastered=min(hits[-2:]) >= 7)
    return hits


def _pair(left, right):
    return "/".join(sorted((left, right)))


class Directory(dict):
    """Turn-local indexes shared by trusted handlers. They are never policy input."""

    def __init__(self, agents, shared, turn):
        super().__init__((k, a["region"]) for k, a in sorted(agents.items()))
        self.ids = tuple(self)
        self.position = {k: i for i, k in enumerate(self.ids)}
        self.contacts = {}
        self.pending = {}
        for pair in shared.get("contacts", {}):
            self.link(*pair.split("/"))
        for pair, check in shared.get("checks", {}).items():
            for actor in (check["from"], check["to"]):
                self.pending.setdefault(actor, []).append(pair)
        works = shared.get("works", {})
        self.visible = [w for w in works.values() if w["public_turn"] <= turn]
        self.works_by_symbols = {tuple(w["symbols"]): wid for wid, w in works.items()}
        self.case_stats = None

    def link(self, first, second):
        self.contacts.setdefault(first, set()).add(second)
        self.contacts.setdefault(second, set()).add(first)

    def choose_other(self, actor, rng):
        index = rng.randrange(len(self.ids) - 1)
        return self.ids[index + (index >= self.position[actor])]


def _peer(c, peer):
    c.require(isinstance(peer, str) and peer in c.peers and peer != c.id)


def _signal(c, action):
    c.fields(action, "to", "symbol")
    to, symbol = action["to"], action["symbol"]
    _peer(c, to)
    c.require(type(symbol) is int and 0 <= symbol < 4)
    sent = {"event_id": c.eid, "turn": c.turn, "to": to, "symbol": symbol}
    c.a["social"].setdefault("sent", []).append(sent)
    current = c.a["memory"][-1]["value"]
    by_peer = c.a["social"].setdefault("usage", {}).setdefault(to, {})
    by_peer.setdefault(str(current), [0] * 4)[symbol] += 1
    c.deliver(to, "signal", "S13", {"sender": c.id, "symbol": symbol})
    return {"deliver_at": c.turn + 1, "origin": "observed"}


def _fork(c, action):
    c.fields(action)
    c.require(c.a["sibling"] is None and len(c.agents) < c.config.agents * 2)
    c.require(c.a["balance"] >= 2, "NO_BUDGET")  # engine has reserved 5
    child = c.fork()
    return {"child_id": child["agent_id"], "child_balance": child["balance"]}


def _postable(a, turn):
    if not a["sibling"] or turn < a["fork_turn"] + 100 or "posted" in a["social"]:
        return []
    # Protected direct observations may outlive the 128-entry window. Scores,
    # simulations and explored archive items are not branch observations.
    protected = a["personal"].get("protected", {}).values()
    eligible = {}
    for m in (*a["memory"], *protected):
        if (
            "value" in m
            and m.get("region") == a["region"]
            and m["turn"] > a["fork_turn"]
            and not m.get("explored", False)
        ):
            eligible[m["event_id"]] = m
    return list(eligible.values())


def _post(c, action):
    c.fields(action, "observation_id")
    c.require(c.a["sibling"] and c.turn >= c.a["fork_turn"] + 100)
    c.require("posted" not in c.a["social"])
    candidates = _postable(c.a, c.turn)
    ref = action["observation_id"]
    observation = next((m for m in candidates if m["event_id"] == ref), None)
    c.require(observation is not None, "FORBIDDEN")
    to, letter_id = c.a["sibling"], "l" + c.eid
    c.state["social"].setdefault("letters", {})[letter_id] = {
        "sender": c.id,
        "to": to,
        "posted": c.turn,
        "event_id": c.eid,
        "observation": {k: observation[k] for k in ("turn", "region", "value")},
    }
    c.a["social"]["posted"] = letter_id
    # The sealed observation stays in the engine until a paid open action succeeds.
    c.deliver(to, "letter", "S12", {"sender": c.id, "letter_id": letter_id})
    return {"letter_id": letter_id, "to": to, "deliver_at": c.turn + 1, "source_event_ids": [ref]}


def _open(c, action):
    c.fields(action, "letter_id")
    key = action["letter_id"]
    own = c.a["social"]
    c.require(isinstance(key, str) and key in own.get("unopened", []), "FORBIDDEN")
    letter = c.state["social"]["letters"][key]
    c.require(letter["to"] == c.id and letter["posted"] < c.turn, "FORBIDDEN")
    own["unopened"].remove(key)
    own.setdefault("opened", {})[key] = dict(letter["observation"])
    own.setdefault("open_events", {})[key] = c.eid
    return {
        "letter_id": key,
        "sender": letter["sender"],
        "observation": dict(letter["observation"]),
        "origin": "observed",
        "source_event_ids": [letter["event_id"]],
    }


def _visible(c, work_id):
    works = c.state["social"].get("works", {})
    c.require(
        isinstance(work_id, str) and work_id in works and works[work_id]["public_turn"] <= c.turn, "FORBIDDEN"
    )
    return works[work_id]


def _publish(c, action):
    own = c.a["social"]
    original_id = transform = None
    if action["type"] == "publish":
        c.fields(action, "source_event_ids")
        refs = action["source_event_ids"]
        c.require(
            isinstance(refs, list)
            and len(refs) == 8
            and all(isinstance(r, str) for r in refs)
            and len(set(refs)) == 8
        )
        sent = {s["event_id"]: s for s in own.get("sent", [])}
        c.require(all(r in sent for r in refs), "FORBIDDEN")
        turns = [sent[r]["turn"] for r in refs]
        c.require(turns == sorted(turns) and turns[-1] < c.turn)
        symbols = [sent[r]["symbol"] for r in refs]
        own["last_publication"] = refs[-1]
    else:
        c.fields(action, "work_id", "transform")
        original_id, transform = action["work_id"], action["transform"]
        c.require(transform in ("reverse", "rotate"))
        work = _visible(c, original_id)
        c.require(original_id in own.get("listens", {}), "FORBIDDEN")
        bar = work["symbols"]
        symbols = bar[::-1] if transform == "reverse" else bar[1:] + bar[:1]
        refs = [work["event_id"]]
        prior = own.setdefault("replies", {}).setdefault(original_id, [])
        if transform not in prior:
            prior.append(transform)
    works = c.state["social"].setdefault("works", {})
    # Call order is the engine's stable agent-ID order. Do not modify existing
    # lineage when a transformation collides with any previous work.
    duplicate = c.peers.works_by_symbols.get(tuple(symbols))
    work_id = duplicate or "w" + c.eid
    if not duplicate:
        c.peers.works_by_symbols[tuple(symbols)] = work_id
        works[work_id] = {
            "event_id": c.eid,
            "work_id": work_id,
            "author": c.id,
            "symbols": symbols,
            "source_event_ids": list(refs),
            "original_id": original_id,
            "transform": transform,
            "public_turn": c.turn + 1,
        }
    return {
        "work_id": work_id,
        "duplicate": duplicate is not None,
        "original_id": original_id,
        "transform": transform,
        "source_event_ids": refs,
    }


def _listen(c, action):
    c.fields(action, "work_id", optional=("selection",))
    key = action["work_id"]
    work = _visible(c, key)
    selection = action.get("selection", "direct")
    c.require(selection in ("recommended", "direct"))
    own = c.a["social"]
    previous = own.get("listens", {}).get(key)
    already = bool(previous and previous["mastered"])
    c.require(selection != "recommended" or not already)
    history = own.setdefault("listens", {}).setdefault(key, {})
    hits = _play(work["symbols"], history)
    gain = (hits[-1] - hits[0]) / 8
    author = work["author"]
    total = own.setdefault("gains", {}).setdefault(author, [0.0, 0])
    total[0] += gain / 2  # prediction improvement per point spent listening
    total[1] += 1
    if author in c.peers:
        c.deliver(author, "feedback", "S11", {"work_id": key, "gain": gain}, origin="derived")
    return {
        "work_id": key,
        "author": author,
        "hits": hits,
        "mastered": history["mastered"],
        "already_mastered": already,
        "first_listen": previous is None,
        "original_id": work["original_id"],
        "selection": selection,
        "gain": gain,
        "source_event_ids": [work["event_id"]],
    }


def _handshake(c, action):
    stage = action.get("stage")
    c.require(stage in ("propose", "accept", "judge"))
    c.fields(action, "stage", "to", *(("answer",) if stage == "judge" else ()))
    other = action["to"]
    _peer(c, other)
    pair = _pair(c.id, other)
    shared = c.state["social"]
    pending = shared.get("checks", {})
    check = pending.get(pair)
    if stage == "propose":
        c.require(check is None)
        contact = shared.get("contacts", {}).get(pair)
        c.require(contact is not None)
        key = "h" + c.eid
        shared.setdefault("checks", {})[pair] = {
            "handshake_id": key,
            "from": c.id,
            "to": other,
            "turn": c.turn,
            "expires": c.turn + 5,
            "symbol": contact["symbol"],
            "answers": {},
        }
        c.deliver(
            other,
            "proposal",
            "S07",
            {"sender": c.id, "handshake_id": key, "expires": c.turn + 5},
            origin="derived",
        )
        return {"handshake_id": key, "expires": c.turn + 5, "source_event_ids": [contact["event_id"]]}
    c.require(check is not None and check["turn"] < c.turn, "FORBIDDEN")
    key = check["handshake_id"]
    if stage == "accept":
        c.require(check["to"] == c.id and "accepted" not in check and c.turn < check["expires"], "FORBIDDEN")
        check.update(accepted=c.turn, expires=c.turn + 2)
        for agent_id in (c.id, other):
            c.deliver(
                agent_id,
                "handshake_case",
                "S07",
                {"handshake_id": key, "symbol": check["symbol"]},
                origin="synthetic",
            )
    else:
        c.require(check.get("accepted") == c.turn - 1 and c.id not in check["answers"])
        answer = action["answer"]
        c.require(type(answer) is int and answer in (0, 1))
        check["answers"][c.id] = {"answer": answer, "event_id": c.eid}
        if len(check["answers"]) == 2:
            answers = list(check["answers"].values())
            outcome = "match" if answers[0]["answer"] == answers[1]["answer"] else "mismatch"
            for agent_id in (c.id, other):
                c.deliver(
                    agent_id,
                    "handshake_result",
                    "S07",
                    {"handshake_id": key, "outcome": outcome},
                    sources=[a["event_id"] for a in answers],
                    origin="derived",
                )
            del pending[pair]
    # Both parties get an identical acknowledgement, even on the final vote.
    return {"handshake_id": key}


def _expire(c, *, closing=False):
    checks = c.state["social"].get("checks", {})
    for pair in c.peers.pending.get(c.id, ()):
        check = checks[pair]
        if closing or c.turn >= check["expires"]:
            notified = check.setdefault("notified", [])
            if c.id not in notified:
                data = {"handshake_id": check["handshake_id"], "outcome": "deferred"}
                eid = c.emit("handshake_result", "S07", data)
                if not closing:
                    c.a["inbox"].append(
                        {
                            "kind": "handshake_result",
                            "event_id": eid,
                            "data": data,
                            "turn": c.turn,
                            "service_id": "S07",
                        }
                    )
                notified.append(c.id)
            if len(notified) == 2:
                del checks[pair]


def begin(c):
    """Prepare read permissions and expire unfinished comparisons before a choice."""
    for event in c.a["inbox"]:
        data = event["data"]
        if event["kind"] == "letter":
            c.a["social"].setdefault("unopened", []).append(data["letter_id"])
        elif event["kind"] == "signal":
            pair = _pair(c.id, data["sender"])
            c.peers.link(c.id, data["sender"])
            c.state["social"].setdefault("contacts", {})[pair] = {
                "symbol": data["symbol"],
                "event_id": event["event_id"],
                "turn": c.turn,
            }
    _expire(c)


def finish(c):
    _expire(c, closing=True)


_HANDLERS = {
    "signal": _signal,
    "fork": _fork,
    "post": _post,
    "open": _open,
    "publish": _publish,
    "reply": _publish,
    "listen": _listen,
    "handshake": _handshake,
}


def handle(c, action):
    return _HANDLERS[action["type"]](c, action)


def _check_candidate(c, peers):
    checks = c.state["social"].get("checks", {})
    contacts = c.state["social"].get("contacts", {})
    choices = []
    for peer in peers:
        pair = _pair(c.id, peer)
        check = checks.get(pair)
        if check is None:
            if pair in contacts:
                choices.append((2, {"stage": "propose", "to": peer}))
        elif check.get("accepted") == c.turn - 1 and c.id not in check["answers"]:
            counts = c.a["frequencies"].get(peer, {}).get(str(check["symbol"]), [0, 0])
            answer = int(counts[1] > counts[0]) if counts[0] != counts[1] else c.rng.randrange(2)
            choices.append((0, {"stage": "judge", "to": peer, "answer": answer}))
        elif "accepted" not in check and check["to"] == c.id and check["turn"] < c.turn < check["expires"]:
            choices.append((1, {"stage": "accept", "to": peer}))
    if choices:
        best = min(rank for rank, _ in choices)
        return {"type": "handshake", **c.rng.choice([a for rank, a in choices if rank == best])}
    return None


def _work_candidates(c):
    own = c.a["social"]
    listens, gains = own.get("listens", {}), own.get("gains", {})
    sent = own.get("sent", [])
    if len(sent) >= 8 and sent[-1]["event_id"] != own.get("last_publication"):
        yield {"type": "publish", "source_event_ids": [s["event_id"] for s in sent[-8:]]}
    visible = c.peers.visible
    unseen = [w for w in visible if not listens.get(w["work_id"], {}).get("mastered")]
    if visible:
        # Equal priors. Only per-author, per-cost listening gains influence the tie.
        ranked = []
        for work in unseen or visible:
            total, count = gains.get(work["author"], (0, 0))
            ranked.append((total / max(count, 1), work["work_id"]))
        best = max(score for score, _ in ranked)
        key = c.rng.choice([key for score, key in ranked if score == best])
        yield {"type": "listen", "work_id": key, "selection": "recommended" if unseen else "direct"}
    replies = [
        (key, transform)
        for key in listens
        for transform in ("reverse", "rotate")
        if transform not in own.get("replies", {}).get(key, [])
    ]
    if replies:
        key, transform = c.rng.choice(replies)
        yield {"type": "reply", "work_id": key, "transform": transform}


def candidates(c):
    """At most one valid candidate of each type. Selection belongs to the policy."""
    own = c.a["social"]
    actions = []
    if len(c.peers) > 1:
        to = c.peers.choose_other(c.id, c.rng)
        current = str(c.a["memory"][-1]["value"])
        counts = own.get("usage", {}).get(to, {}).get(current, [0] * 4)
        symbol = c.rng.choices(range(4), weights=[n + 1 for n in counts])[0]
        actions.append({"type": "signal", "to": to, "symbol": symbol})
        check = _check_candidate(c, sorted(c.peers.contacts.get(c.id, ())))
        if check:
            actions.append(check)
    if c.a["sibling"] is None and len(c.peers) < c.config.agents * 2 and c.a["balance"] >= 7:
        actions.append({"type": "fork"})
    postable = _postable(c.a, c.turn)
    if postable:
        actions.append({"type": "post", "observation_id": c.rng.choice(postable)["event_id"]})
    if own.get("unopened"):
        actions.append({"type": "open", "letter_id": own["unopened"][0]})
    actions.extend(_work_candidates(c))
    return actions
