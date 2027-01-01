"""Simultaneous decisions, ordered settlement, isolated run state and recovery."""

import hashlib
import json
import time
import uuid
from dataclasses import asdict

from . import WORLD_VERSION, personal, policy, scenario, social
from .core import COST, SERVICE, SOCIAL, Config, Context, Reject, agent, stream
from .store import encode, open_store


class Environment:
    """Two bytes per generated turn, generated only as observations become due."""

    def __init__(self, config):
        self.rng = stream(config.seed, "world", 0)
        self.scripted = config.policy == "t18"
        self.data = {"sky": bytearray(), "river": bytearray()}

    def read(self, region, turn):
        if turn < -127:
            raise ValueError("observation before world history")
        sky, river = self.data["sky"], self.data["river"]
        while len(sky) <= turn + 127:
            t = len(sky) - 127
            sky.append(self.rng.randrange(2))
            bit = self.rng.randrange(2) if t in (-127, -126, 1, 2) else sky[-3] ^ (self.rng.random() < 0.1)
            river.append(scenario.overrides(t, "river", bit) if self.scripted else bit)
        return self.data[region][turn + 127]


def unexplored_turn(rng, turn, known):
    """Sample the same ordered complement without constructing the entire past."""
    excluded = sorted(t for t in known if -127 <= t < turn)
    rank = rng.randrange(turn + 127 - len(excluded)) - 127
    for t in excluded:
        if t > rank:
            break
        rank += 1
    return rank


def _request_key(request):
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


class Engine:
    def __init__(self, config=Config(), directory=None, *, run_id=None, backend="sqlite", civilization=None):
        run_id = run_id or uuid.uuid4().hex
        self.store = open_store(directory, backend=backend, run_id=run_id)
        population = {}
        for i in range(1, config.agents + 1):
            name = f"a{i:02}"
            region = "sky" if i <= (config.agents + 1) // 2 else "river"
            population[name] = agent(name, region, config.budget)
        self.state = dict(
            config=asdict(config),
            version=WORLD_VERSION,
            turn=0,
            agents=population,
            run_id=run_id,
            status="running",
            reason=None,
            social={},
            personal={},
            queue=[],
            serial=0,
            spent=0,
            elapsed=0.0,
        )
        if civilization is not None:
            self.state["civilization"] = civilization
        try:
            self._attach(config)
            self.store.commit(self.state, [], [])
        except BaseException:
            self.store.close()
            raise

    def _attach(self, config):
        self.config = config
        self.world = Environment(config)
        self.selector = None
        self._batch = []
        self._receipts = []
        self._start = time.monotonic()
        self._prior = self.state["elapsed"]

    @classmethod
    def resume(cls, directory):
        obj = cls.__new__(cls)
        obj.store = open_store(directory, resume=True)
        try:
            obj.state = obj.store.load()
            if obj.state.get("kind") in ("frontier", "commons"):
                raise ValueError(f"use resume-{obj.state['kind']} on this directory")
            if obj.state["version"] not in {"0.2.0", "0.3.0", WORLD_VERSION}:
                raise ValueError("checkpoint engine version mismatch")
            obj._attach(Config(**obj.state["config"]))
        except BaseException:
            obj.store.close()
            raise
        return obj

    @property
    def turn(self):
        return self.state["turn"]

    @property
    def agents(self):
        return self.state["agents"]

    @property
    def run_id(self):
        return self.state["run_id"]

    @property
    def session(self):
        return (max(1, self.turn) - 1) // self.config.session_length + 1

    @property
    def active(self):
        return self.state["status"] == "running"

    def events(self):
        return map(json.loads, self.store.lines())

    def close(self):
        if self.selector:
            self.selector.close()
            self.selector = None
        self.store.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _id(self):
        self.state["serial"] += 1
        return f"e{self.state['serial']:07}"

    def emit(
        self, owner, kind, service_id, data, origin="derived", sources=(), readers=None, *, event_id=None
    ):
        eid = event_id or self._id()
        self._batch.append(
            dict(
                event_id=eid,
                run_id=self.run_id,
                turn=self.turn,
                session_id=self.session,
                owner=owner,
                kind=kind,
                service_id=service_id,
                origin=origin,
                data=data,
                readers=[owner] if readers is None else readers,
                source_event_ids=list(sources),
            )
        )
        return eid

    def _observe(self, c):
        a = c.a
        value = self.world.read(a["region"], self.turn)
        obs = {"region": a["region"], "value": value}
        oid = c.emit("observation", "base", obs, origin="observed")
        a["memory"].append(dict(obs, event_id=oid, turn=self.turn))
        del a["memory"][:-128]
        previous = a.pop("pending", None)
        if previous:
            decision_id = previous.pop("event_id")
            correct = previous["prediction"] == value
            score = dict(previous, region=a["region"], actual=value, correct=correct)
            score_id = c.emit("score", "base", score, origin="observed", sources=[decision_id, oid])
            a["history"].append(dict(score, event_id=score_id))
            del a["history"][:-128]
            a["streak"] = 0 if correct else a["streak"] + 1
            for signal in previous["signals"]:
                counts = a["frequencies"].setdefault(signal["sender"], {})
                counts.setdefault(str(signal["symbol"]), [0, 0])[value] += 1
            policy.learn(a)
        social.begin(c)
        personal.begin(c)

    def _start_turn(self):
        self.state["turn"] += 1
        if (self.turn - 1) % self.config.session_length == 0:
            self.emit("engine", "session_start", "base", {"session_id": self.session})
        if self.turn == 1 and "civilization" in self.state:
            from . import culture

            culture.start(self, self.state["civilization"]["works"])
        peers = social.Directory(self.agents, self.state["social"], self.turn)
        contexts = {key: Context(self, key, peers) for key in peers}
        for a in self.agents.values():
            a["inbox"] = []
        for item in self.state["queue"]:
            assert item["deliver_at"] == self.turn
            self.emit(
                item["to"], item["kind"], item["service_id"], item["data"], item["origin"], item["sources"]
            )
            self.agents[item["to"]]["inbox"].append(self._batch[-1])
        self.state["queue"] = []
        for c in contexts.values():
            self._observe(c)
        if self.community:
            from . import inquiry

            inquiry.observe(self, contexts)
        return contexts

    @property
    def community(self):
        return self.state.get("civilization", {}).get("protocol")

    def _options(self, c):
        available = {"wait": {"type": "wait"}}
        if c.a["balance"]:
            available["explore"] = {"type": "explore"}
            for item in personal.candidates(c) + social.candidates(c):
                name = item["type"]
                if COST[name] <= c.a["balance"] and self.config.enabled(SERVICE[name]):
                    available[name] = item
        return available

    def _decisions(self, contexts, actions, predictions):
        options = {key: self._options(c) for key, c in contexts.items()}
        if self.community:
            from . import inquiry

            priorities = inquiry.specialize(self, contexts, options)
        automatic = [k for k in contexts if k not in actions and self.config.policy == "adaptive"]
        selected = {}
        if automatic:
            if self.selector is None:
                self.selector = policy.Selector()
            packet = [
                [
                    list(options[k]),
                    self.agents[k]["learning"].get("scores", {}),
                    self.config.epsilon,
                    contexts[k].rng.getrandbits(64),
                    *([priorities[k]] if self.community else []),
                ]
                for k in automatic
            ]
            selected = dict(zip(automatic, self.selector.select(packet), strict=True))
        decisions = {}
        for key, c in contexts.items():
            local = personal.local_prediction(c.a)
            signals = [e["data"] for e in c.a["inbox"] if e["kind"] == "signal"]
            prediction, method = personal.signal_prediction(c.a["frequencies"], signals, local)
            reason = "forced"
            if key in actions:
                action = actions[key]
            elif self.config.policy == "t18":
                action, prediction = scenario.script(c)
                method = "signal" if key == scenario.B and c.turn in (114, 116) else "local"
            elif key in selected:
                name, reason = selected[key]
                action = options[key][name]
            else:
                action = {"type": "wait"}
            decisions[key] = dict(
                action=action,
                reason=reason,
                available=list(options[key]),
                prediction=predictions.get(key, prediction),
                method=method,
                local_prediction=local,
                model=c.a["model"],
                remaining_turns=self.config.turns - self.turn,
            )
        if self.community:
            inquiry.predict(self, contexts, decisions, predictions)
        return decisions

    def _basic(self, c, action):
        c.fields(action)
        if action["type"] == "wait":
            return {}
        region = c.a["region"]
        known = {r["turn"] for r in c.a["memory"] if r["region"] == region}
        turn = unexplored_turn(c.rng, self.turn, known)
        row = dict(
            turn=turn, region=region, value=self.world.read(region, turn), event_id=c.eid, explored=True
        )
        c.a["memory"].append(row)
        del c.a["memory"][:-128]
        return {"observation": row, "origin": "observed"}

    def _settle(self, c, d, request_id):
        a = c.a
        action = d["action"]
        name = action.get("type") if isinstance(action, dict) else None
        if not isinstance(name, str):
            name = None
        service = SERVICE.get(name, "base")
        c.eid = self._id()
        before = a["balance"]
        cost = COST.get(name, 0)
        result, code = {}, None
        try:
            c.require(name in COST and self.config.enabled(service))
            c.require(before >= cost, "NO_BUDGET")
            a["balance"] -= cost
            if service == "base":
                result = self._basic(c, action)
            elif service in SOCIAL:
                result = social.handle(c, action)
            else:
                result = personal.handle(c, action)
            if service == "S11" and result.get("duplicate"):
                cost = 0
                a["balance"] = before
        except Reject as exc:
            code = str(exc)
            cost = 0
            a["balance"] = before
        self.state["spent"] += cost
        response = dict(
            status="rejected" if code else "accepted",
            code=code,
            service_id=service,
            request_id=request_id,
            event_id=c.eid,
            cost=cost,
            balance_after=a["balance"],
            result=result,
        )
        if "deliver_at" in result:
            response["deliver_at"] = result["deliver_at"]
        a["last_result"] = result
        if name == "replay" and not code and self.config.policy == "t18":
            a["learning"]["t18_replay"] = c.eid
        a["pending"] = dict(
            event_id=c.eid,
            turn=self.turn,
            prediction=d["prediction"],
            method=d["method"],
            action=name if not code else "wait",
            cost=cost,
            signals=[e["data"] for e in a["inbox"] if e["kind"] == "signal"],
        )
        if "rule" in d:
            a["pending"].update(rule=d["rule"], without_rule=d["without_rule"])
        # Never echo unvalidated fields or rejected payloads into the exported audit log.
        data = {**d, **response}
        if code:
            data["action"] = {"type": name if name in COST else "invalid"}
        self.emit(
            c.id,
            "action",
            service,
            data,
            result.get("origin", "derived"),
            result.get("source_event_ids", ()),
            event_id=c.eid,
        )
        request = dict(
            run_id=self.run_id,
            agent_id=c.id,
            turn=self.turn,
            request_id=request_id,
            prediction=d["prediction"],
            action=action,
        )
        self._receipts.append((c.id, request_id, self.turn, _request_key(request), encode(response)))
        return response

    def submit(self, actor, request):
        """Fixture gateway. The authenticated caller is separate from the supplied ID."""

        def reject(code):
            return {"status": "rejected", "code": code, "cost": 0}

        required = {"agent_id", "turn", "run_id", "request_id", "prediction", "action"}
        if not isinstance(request, dict) or request.keys() != required:
            return reject("INVALID_ACTION")
        if actor != request["agent_id"] or actor not in self.agents or request["run_id"] != self.run_id:
            return reject("FORBIDDEN")
        key = request["request_id"]
        if not isinstance(key, str) or not key or len(key) > 128:
            return reject("INVALID_ACTION")
        prior = self.store.lookup(actor, key)
        if prior:
            return json.loads(prior[1]) if prior[0] == _request_key(request) else reject("REQUEST_CONFLICT")
        if not self.active or type(request["turn"]) is not int or request["turn"] != self.turn + 1:
            return reject("TURN_CLOSED")
        if type(request["prediction"]) is not int or request["prediction"] not in (0, 1):
            return reject("INVALID_ACTION")
        return self.step({actor: request["action"]}, {actor: request["prediction"]}, {actor: key})[actor]

    def step(self, actions=None, predictions=None, request_ids=None):
        if not self.active:
            raise RuntimeError("run is closed")
        actions, predictions, request_ids = actions or {}, predictions or {}, request_ids or {}
        if (actions.keys() | predictions.keys() | request_ids.keys()) - self.agents.keys():
            raise ValueError("unknown actor")
        if any(type(v) is not int or v not in (0, 1) for v in predictions.values()):
            raise ValueError("invalid prediction")
        self._batch, self._receipts = [], []
        try:
            contexts = self._start_turn()
            # All choices are frozen before any cost, transfer or publication is applied.
            decisions = self._decisions(contexts, actions, predictions)
            responses = {}
            for actor, c in contexts.items():
                key = request_ids.get(actor, f"{self.run_id}-{actor}-{self.turn}")
                responses[actor] = self._settle(c, decisions[actor], key)
            if self.community:
                from . import inquiry

                inquiry.exchange(self, contexts, decisions, responses)
            balance = sum(a["balance"] for a in self.agents.values())
            if balance + self.state["spent"] != self.config.budget * self.config.agents:
                raise RuntimeError("budget conservation failure")
            if self.turn == self.config.turns or balance == 0:
                self._finish("turn_limit" if self.turn == self.config.turns else "budget_exhausted")
            self._commit()
            return responses
        except BaseException:
            self.state = self.store.load()
            raise

    def _finish(self, reason):
        self.state.update(status="completed", reason=reason)
        peers = social.Directory(self.agents, self.state["social"], self.turn)
        for actor in peers:
            c = Context(self, actor, peers)
            personal.finish(c)
            social.finish(c)
        for item in self.state["queue"]:
            self.emit(
                item["to"],
                "undelivered",
                item["service_id"],
                {"kind": item["kind"], "reason": reason, "deliver_at": item["deliver_at"]},
                sources=item["sources"],
            )
        self.state["queue"] = []
        self.emit("engine", "end", "base", {"reason": reason})

    def _commit(self):
        self.state["elapsed"] = self._prior + time.monotonic() - self._start
        boundary = self.turn > 0 and self.turn % self.config.session_length == 0
        self.store.commit(self.state, self._batch, self._receipts, boundary)

    def stop(self, reason="safety_stop"):
        if self.active:
            self._batch, self._receipts = [], []
            self._finish(reason)
            self.state["status"] = "stopped"
            self.state["elapsed"] = self._prior + time.monotonic() - self._start
            self.store.commit(self.state, self._batch, [])

    def run(self, until=None):
        target = self.config.turns if until is None else min(until, self.config.turns)
        while self.active and self.turn < target:
            if self._prior + time.monotonic() - self._start >= self.config.seconds:
                self.stop("time_limit")
                break
            self.step()
        return self.metadata()

    def metadata(self):
        return dict(
            run_id=self.run_id,
            backend=self.store.backend,
            seed=self.config.seed,
            condition=self.config.condition,
            config=asdict(self.config),
            engine_version=self.state["version"],
            policy=self.config.policy,
            policy_version="community-v1" if self.community else "v1",
            session_id=self.session,
            last_turn=self.turn,
            status=self.state["status"],
            reason=self.state["reason"],
            elapsed_seconds=round(self.state["elapsed"], 6),
            balances={k: a["balance"] for k, a in self.agents.items()},
            roots={k: a["root_id"] for k, a in self.agents.items()},
        )
