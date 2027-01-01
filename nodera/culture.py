"""Carry a bounded public S11 catalogue across otherwise independent worlds."""

import re
from collections import Counter, defaultdict

CAPACITY = 8
_FIELDS = {"public_id", "generation", "origin_id", "origin_generation", "parent_id", "transform", "symbols"}


def _require(valid):
    if not valid:
        raise ValueError("invalid public work or lineage")


def _identity(identifier):
    match = isinstance(identifier, str) and re.fullmatch(r"g([1-9][0-9]*)\.w([1-9][0-9]*)", identifier)
    _require(match)
    return tuple(map(int, match.groups()))


def _bar(symbols):
    _require(isinstance(symbols, list) and len(symbols) == 8)
    _require(all(type(symbol) is int and 0 <= symbol <= 3 for symbol in symbols))
    return list(symbols)


def _public(work):
    """Copy only the allowed values, never an actor, event reference or private history."""
    return {**{k: work[k] for k in sorted(_FIELDS - {"symbols"})}, "symbols": _bar(work["symbols"])}


def _validate(heritage, generation):
    _require(type(generation) is int and generation > 0)
    _require(isinstance(heritage, list) and len(heritage) <= CAPACITY)
    unique, bars = {}, set()
    for item in heritage:
        _require(isinstance(item, dict) and set(item) == _FIELDS)
        row = _public(item)
        key, origin = _identity(row["public_id"]), _identity(row["origin_id"])
        _require(type(row["generation"]) is int and key[0] == row["generation"] < generation)
        _require(type(row["origin_generation"]) is int and origin[0] == row["origin_generation"])
        if row["parent_id"] is None:
            _require(row["transform"] is None and origin == key)
        else:
            _require(origin <= _identity(row["parent_id"]) < key)
            _require(row["transform"] in ("reverse", "rotate"))
        bar = tuple(row["symbols"])
        _require(row["public_id"] not in unique and bar not in bars)
        unique[row["public_id"]] = row
        bars.add(bar)
    # A compact catalogue can omit an ancestor. Check every edge that survived.
    for row in unique.values():
        origin = unique.get(row["origin_id"])
        if origin:
            _require(origin["parent_id"] is None)
        parent = unique.get(row["parent_id"])
        if parent:
            _require(parent["origin_id"] == row["origin_id"])
            bar = parent["symbols"]
            expected = bar[::-1] if row["transform"] == "reverse" else bar[1:] + bar[:1]
            _require(row["symbols"] == expected)
    return list(unique.values())


def start(engine, heritage):
    """Register old works on the first decision barrier, before the social index is built."""
    generation = engine.state["civilization"]["generation"]
    catalog = _validate(heritage, generation)
    if not catalog or not engine.config.enabled("S11"):
        return
    _require(engine.turn == 1 and not engine.state["social"].get("works"))
    # The ledger stores the import privately. As with a new work, a listener can
    # select its opaque local ID but cannot inspect the sequence before listening.
    source = engine.emit("engine", "heritage", "S11", {"generation": generation, "works": catalog})
    works = engine.state["social"].setdefault("works", {})
    for item in catalog:
        event = engine.emit(
            "engine", "inherited_work", "S11", {"public_id": item["public_id"]}, sources=[source]
        )
        key = "w" + event
        works[key] = {
            **_public(item),
            "inherited": True,
            "event_id": event,
            "source_event_ids": [source],
            "work_id": key,
            "author": "archive:" + item["public_id"],
            "original_id": None,
            "public_turn": 1,
        }


def _triples(row):
    text = "".join(str(symbol) for symbol in row["symbols"])
    return [text[i : i + 3] for i in range(6)]


def _select(catalog, inherited, remixed, audiences, mastered, responses):
    """Retain an intergenerational remix, then favor reception across distinct lineages."""
    old = {motif for key in inherited for motif in _triples(catalog[key])}

    def rank(key):
        row = catalog[key]
        return (
            -len(audiences[key]),
            -len(responses[key]),
            -len(mastered[key]),
            -len(set(_triples(row)) - old),
            -row["generation"],
            row["public_id"],
        )

    # An unheard inherited work expires. A freshly published work still gets a
    # chance to reach another generation, even if the last turn just ended.
    ranked = sorted((k for k in catalog if k not in inherited or audiences[k]), key=rank)
    chosen = []
    origins = set()
    if remixed:
        best = min(remixed, key=rank)
        chosen.append(best)
        origins.add(catalog[best]["origin_id"])
    for distinct in (True, False):
        for key in ranked:
            if len(chosen) == CAPACITY:
                return chosen
            origin = catalog[key]["origin_id"]
            if key not in chosen and (not distinct or origin not in origins):
                chosen.append(key)
                origins.add(origin)
    return chosen


def collect(engine):
    """Derive the next catalogue from registered works and actual listener state only."""
    generation = engine.state["civilization"]["generation"]
    works = engine.state["social"].get("works", {})
    inherited = {key for key, work in works.items() if work.get("inherited")}
    catalog, remixed = {}, set()
    responses, audiences, mastered = defaultdict(set), defaultdict(set), defaultdict(set)
    ordinal = 0
    # S11 has already verified the eight chronological S13 sends or the listener's
    # permission to reply. Registration order puts a parent before every reply.
    for key, work in works.items():
        if key in inherited:
            catalog[key] = _public(work)
            continue
        ordinal += 1
        public_id = f"g{generation}.w{ordinal}"
        parent = work["original_id"]
        original = catalog.get(parent)
        if parent is not None:
            _require(original is not None)
            if parent in inherited:
                remixed.add(key)
            responses[parent].add(engine.agents[work["author"]]["root_id"])
        catalog[key] = {
            "public_id": public_id,
            "generation": generation,
            "origin_id": original["origin_id"] if original else public_id,
            "origin_generation": original["origin_generation"] if original else generation,
            "parent_id": original["public_id"] if original else None,
            "transform": work["transform"],
            "symbols": _bar(work["symbols"]),
        }

    listeners = pairs = 0
    for agent in engine.agents.values():
        root = agent["root_id"]
        heard = 0
        for key, learning in agent["social"].get("listens", {}).items():
            if key in inherited:
                heard += 1
            elif engine.agents[works[key]["author"]]["root_id"] == root:
                continue  # A branch of the local composer is not an independent audience.
            audiences[key].add(root)
            if learning["mastered"]:
                mastered[key].add(root)
        listeners += int(heard > 0)
        pairs += heard

    selected = _select(catalog, inherited, remixed, audiences, mastered, responses)
    public = _validate([catalog[key] for key in selected], generation + 1)
    motifs = Counter(motif for row in public for motif in _triples(row))
    return {
        "works": public,
        "inherited_works": len(inherited),
        "new_works": ordinal,
        "remixes": len(remixed),
        "inherited_listeners": listeners,
        "listener_pairs": pairs,
        "motifs": sorted(motifs, key=lambda motif: (-motifs[motif], motif))[:5],
    }
