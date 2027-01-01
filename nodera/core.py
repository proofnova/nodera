"""The engine owns time, identities, randomness, balances and the event ledger."""

from copy import deepcopy
from dataclasses import dataclass
from random import Random

_ACTIONS = {
    "wait": ("base", 0),
    "explore": ("base", 1),
    "sleep": ("S01", 1),
    "dejavu": ("S02", 1),
    "mirror": ("S03", 1),
    "replay": ("S04", 3),
    "migrate": ("S05", 4),
    "dream": ("S06", 3),
    "handshake": ("S07", 1),
    "blind_spot": ("S08", 1),
    "share_case": ("S09", 1),
    "instinct": ("S09", 1),
    "schedule": ("S10", 1),
    "publish": ("S11", 2),
    "listen": ("S11", 2),
    "reply": ("S11", 2),
    "fork": ("S12", 5),
    "post": ("S12", 1),
    "open": ("S12", 1),
    "signal": ("S13", 1),
}
COST = {k: v[1] for k, v in _ACTIONS.items()}
SERVICE = {k: v[0] for k, v in _ACTIONS.items()}
SOCIAL = frozenset({"S07", "S11", "S12", "S13"})
SOLO_OFF = SOCIAL | {"S09"}


@dataclass(frozen=True)
class Config:
    seed: int = 42
    turns: int = 500
    session_length: int = 125
    agents: int = 8
    budget: int = 300
    condition: str = "base"
    disabled: tuple[str, ...] = ()
    policy: str = "adaptive"
    epsilon: float = 0.1
    seconds: float = 600
    memory_mib: int = 1024

    def __post_init__(self):
        if self.condition not in ("base", "shuffle", "solo"):
            raise ValueError("unknown experiment condition")
        if self.policy not in ("adaptive", "idle", "t18"):
            raise ValueError("unreviewed policy")
        if not 0 <= self.epsilon <= 1 or not 1 <= self.agents <= 1024:
            raise ValueError("invalid exploration rate or population")
        if not all(
            type(n) is int
            for n in (self.seed, self.turns, self.session_length, self.agents, self.budget, self.memory_mib)
        ):
            raise ValueError("expected integer world parameters")
        if min(self.turns, self.session_length, self.memory_mib) < 1 or self.budget < 0:
            raise ValueError("invalid duration, memory limit or budget")
        if not 0 < self.seconds < float("inf"):
            raise ValueError("invalid time limit")
        if not set(self.disabled) <= set(SERVICE.values()) - {"base"}:
            raise ValueError("unknown service")
        if self.policy == "t18" and (
            self.agents,
            self.turns,
            self.session_length,
            self.budget,
            self.condition,
            tuple(self.disabled),
        ) != (8, 131, 125, 300, "base", ()):
            raise ValueError("use the dedicated T18 configuration")

    def enabled(self, service):
        return service not in self.disabled and not (self.condition == "solo" and service in SOLO_OFF)


class Reject(ValueError):
    """A deliberate, public validation failure without any private detail."""


def agent(agent_id, region, balance):
    return dict(
        agent_id=agent_id,
        region=region,
        balance=balance,
        root_id=agent_id,
        parent_id=None,
        fork_turn=None,
        sibling=None,
        memory=[],
        history=[],
        inbox=[],
        model="short",
        policy_version="v1",
        frequencies={},
        learning={},
        social={},
        personal={},
        last_result={},
        streak=0,
    )


def stream(seed, label, turn):
    """Counter-addressed streams. The next state is exactly (seed, label, turn + 1)."""
    return Random(f"nodera-v1:{seed}:{label}:{turn}")


class Context:
    """Capability for trusted services; never passed to the action selector."""

    def __init__(self, engine, actor, peers):
        self._engine = engine
        self.config = engine.config
        self.turn = engine.turn
        self.session = (self.turn - 1) // self.config.session_length + 1
        self.state = engine.state
        self.agents = engine.agents
        self.peers = peers
        self.id = actor
        self.a = self.agents[actor]
        self.rng = stream(self.config.seed, actor, self.turn)
        self.eid = None

    @staticmethod
    def require(condition, code="INVALID_ACTION"):
        if not condition:
            raise Reject(code)

    @classmethod
    def fields(cls, action, *required, optional=()):
        keys = set(action) - {"type"}
        cls.require(set(required) <= keys <= set(required).union(optional))

    def emit(self, kind, service_id, data, *, origin="derived", sources=(), readers=None):
        return self._engine.emit(self.id, kind, service_id, data, origin, sources, readers)

    def deliver(self, to, kind, service_id, data, *, sources=(), origin="observed"):
        self.require(to in self.peers)
        if kind == "signal" and self.config.condition == "shuffle":
            shuffled = stream(self.config.seed, "control:" + self.id, self.turn)
            data = {**data, "symbol": shuffled.randrange(4)}
        self.state["queue"].append(
            dict(
                to=to,
                kind=kind,
                service_id=service_id,
                data=data,
                sources=list(sources or [self.eid]),
                origin=origin,
                deliver_at=self.turn + 1,
            )
        )

    def fork(self):
        self.require(not self.a["sibling"] and self.a["balance"] >= 2)
        self.require(len(self.agents) < self.config.agents * 2)
        child_id = f"a{len(self.agents) + 1:02}"
        region = "river" if self.a["region"] == "sky" else "sky"
        child = agent(child_id, region, self.a["balance"] // 2)
        self.a["balance"] -= child["balance"]
        self.a.update(sibling=child_id, fork_turn=self.turn)
        child.update(parent_id=self.id, sibling=self.id, root_id=self.a["root_id"], fork_turn=self.turn)
        for key in ("memory", "frequencies", "learning", "model", "policy_version"):
            child[key] = deepcopy(self.a[key])
        self.agents[child_id] = child
        return child
