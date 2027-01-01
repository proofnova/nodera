"""Fixed inputs for T18 only. No choices or hidden fixtures enter the free runs."""

from .core import Config

A, B, C, D, E = "a01", "a09", "a02", "a05", "a06"
BAR = "00010111"


def configuration():
    return Config(seed=18, turns=131, policy="t18")


def overrides(turn, region, value):
    if region == "river" and turn in (101, 102, 115, 117):
        return 0
    return value


def _score(a, turn):
    return next(h["event_id"] for h in a["history"] if h["turn"] == turn)


def script(c):
    t, actor, a = c.turn, c.id, c.a
    action = {"type": "wait"}
    prediction = 0
    if actor == A:
        if t == 5:
            action = {"type": "fork"}
        elif t == 105:
            action = {"type": "post", "observation_id": a["memory"][-2]["event_id"]}
        elif 110 <= t <= 117 or t == 126:
            action = {"type": "signal", "to": B, "symbol": 2 if t == 126 else int(BAR[t - 110])}
        elif t == 118:
            action = {"type": "publish", "source_event_ids": [s["event_id"] for s in a["social"]["sent"]]}
        elif t == 121:
            action = {"type": "listen", "work_id": list(c.state["social"]["works"])[1]}
        elif t == 129:
            action = {"type": "handshake", "stage": "accept", "to": B}
        elif t == 130:
            action = {"type": "handshake", "stage": "judge", "to": B, "answer": 0}
    elif actor == C and t in (119, 120):
        original = next(iter(c.state["social"]["works"]))
        action = (
            {"type": "listen", "work_id": original}
            if t == 119
            else {"type": "reply", "work_id": original, "transform": "reverse"}
        )
    elif actor in (D, E):
        prediction = int(t == 100)
        if t == (116 if actor == D else 117):
            action = {"type": "share_case", "failure": _score(a, 100), "response": _score(a, 101)}
    elif actor == B:
        prediction = int(t in (114, 116))
        if t == 106:
            action = {"type": "open", "letter_id": a["social"]["unopened"][0]}
        elif t == 119:
            action = {"type": "dejavu", "symbol": 1, "prediction": 1, "plan": "wait"}
        elif t == 120:
            action = {"type": "mirror", "symbol": 1, "expected": 1, "evidence": a["last_result"]["matches"]}
        elif t == 121:
            action = {
                "type": "blind_spot",
                "plan": "signal",
                "assumptions": ["missing"],
                "start": 111,
                "end": 118,
            }
        elif t == 122:
            action = {"type": "replay", "event_id": _score(a, 114), "alternative": 0}
        elif t == 123:
            action = {"type": "dream", "condition": "missing", "count": 8, "steps": 8}
        elif t == 124:
            action = {
                "type": "schedule",
                "memo": a["learning"]["t18_replay"],
                "condition": "symbol",
                "value": 2,
                "expires": 131,
            }
        elif t == 125:
            action = {"type": "sleep"}
        elif t == 126:
            action = {"type": "migrate", "target": "long"}
        elif t == 127:
            action = {"type": "instinct", "region": "river", "prediction": 1, "response": "local"}
        elif t == 128:
            action = {"type": "handshake", "stage": "propose", "to": A}
        elif t == 130:
            action = {"type": "handshake", "stage": "judge", "to": A, "answer": 1}
    return action, prediction
