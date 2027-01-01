"""Read-only evaluation of completed NODERA runs. No feedback enters the world."""

import csv
import random
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from statistics import fmean
from typing import Iterable, NamedTuple

from .core import SERVICE, SOLO_OFF
from .personal import signal_prediction

SERVICES = tuple(f"S{i:02}" for i in range(1, 14))
ONE_SHOT = {"fork", "post", "open"}


def _rate(n, d, missing="no_samples"):
    return {
        "numerator": n,
        "denominator": d,
        "rate": n / d if d else None,
        "missing": None if d else missing,
    }


class _Tally:
    def __init__(self):
        self.hits = self.total = 0

    def add(self, hit):
        self.hits += hit
        self.total += 1

    def rate(self):
        return _rate(self.hits, self.total)


class _Usage:
    def __init__(self):
        self.calls = defaultdict(Counter)
        self.reasons = Counter()
        self.users = defaultdict(set)
        self.available = defaultdict(set)
        self.first = {}
        self.eligible = defaultdict(set)
        self.repeat = defaultdict(set)
        self.costs = Counter()
        self.failures = Counter()
        self.action_counts = Counter()
        self.opportunities = Counter()

    def action(self, actor, turn, data):
        reason = data["reason"]
        self.reasons[reason] += 1
        choices = data["available"]
        candidates = {SERVICE[name] for name in choices}
        for sid in candidates:
            self.available[sid].add(actor)
            self.opportunities[sid] += 1
        # "available" is the pre-debit, affordable set. A free wait is a valid
        # alternative. A random choice can pass up a real opportunity.
        possible = set()
        if reason != "forced" and len(candidates) > 1:
            for name in choices:
                sid = SERVICE[name]
                start = self.first.get((actor, sid))
                if name not in ONE_SHOT and start is not None and turn - start >= 10:
                    self.eligible[sid].add(actor)
                    possible.add(sid)
        if data["status"] != "accepted":
            self.failures[data["code"]] += 1
            return
        kind = data["action"]["type"]
        self.action_counts[kind] += 1
        sid = SERVICE[kind]
        self.calls[sid][reason] += 1
        self.costs[sid] += data["cost"]
        self.users[sid].add(actor)
        if kind in ONE_SHOT or reason == "forced" or not data["cost"]:
            return
        self.first.setdefault((actor, sid), turn)
        if sid in possible and reason == "policy":
            self.repeat[sid].add(actor)

    def result(self, disabled):
        services = {}
        for sid in SERVICES:
            missing = "one_shot_only" if sid == "S12" else "no_eligible_agents"
            services[sid] = {
                "enabled": sid not in disabled,
                "uses": sum(self.calls[sid].values()),
                "uses_by_reason": dict(self.calls[sid]),
                "users": len(self.users[sid]),
                "cost": self.costs[sid],
                "opportunities": self.opportunities[sid],
                "agents_with_opportunity": len(self.available[sid]),
                "reselected": _rate(
                    len(self.repeat[sid]),
                    len(self.eligible[sid]),
                    "disabled" if sid in disabled else missing,
                ),
            }
        return {
            "services": services,
            "actions": dict(self.action_counts),
            "rejections": dict(self.failures),
            "choices": {k: self.reasons[k] for k in ("policy", "random", "forced")},
            "base_cost": self.costs["base"],
            "spent": sum(self.costs.values()),
        }


class _Fork(NamedTuple):
    actor: str
    child: str


class _Reception(NamedTuple):
    actor: str
    fallback: int
    actual: int
    pairs: tuple[tuple[str, int], ...]


def _predict_and_learn(table, signals, row):
    prediction, _ = signal_prediction(table, signals, row.fallback)
    for signal in signals:
        counts = table.setdefault(signal["sender"], {}).setdefault(str(signal["symbol"]), [0, 0])
        counts[row.actual] += 1
    return prediction == row.actual


class _Predictions:
    """Reduce scores online. Only scored signals and forks need an offline pass."""

    def __init__(self):
        self.observed = defaultdict(_Tally)
        self.previous = {}
        self.local = {}
        self.received = self.scored = 0
        self.outcomes = {}
        self.checks = defaultdict(set)
        self.replay = []
        self.symbols = defaultdict(bytearray)

    def action(self, actor, data):
        self.local[actor] = data["local_prediction"]
        if data["status"] == "accepted" and data["action"]["type"] == "fork":
            self.replay.append(_Fork(actor, data["result"]["child_id"]))

    def handshake(self, actor, turn, data):
        self.outcomes[data["handshake_id"]] = data["outcome"]
        self.checks[actor, turn].add(data["outcome"])

    def score(self, actor, data):
        turn, signals, hit = data["turn"], data["signals"], data["correct"]
        self.observed["overall"].add(hit)
        self.observed[data["region"]].add(hit)
        for outcome in self.checks.pop((actor, turn), ()):
            self.observed[outcome].add(hit)
        if not signals:
            self.observed["silence"].add(hit)
            return
        self.scored += len(signals)
        self.observed["received"].add(hit)
        timing = (
            "first"
            if actor not in self.previous
            else ("consecutive" if self.previous[actor] == turn - 1 else "after_gap")
        )
        self.observed[timing].add(hit)
        self.previous[actor] = turn
        pairs = tuple((s["sender"], s["symbol"]) for s in signals)
        self.replay.append(_Reception(actor, self.local[actor], data["actual"], pairs))
        self.symbols[actor].extend(symbol for _, symbol in pairs)

    def result(self, seed):
        # Preserve sender, time and recorded local fallback. Copy learned tables
        # at the fork, before scoring that turn's prediction on the next turn.
        for actor, values in self.symbols.items():
            random.Random(f"nodera/paired/{seed}/{actor}").shuffle(values)
        tables = defaultdict(lambda: ({}, {}))
        real, shuffled = _Tally(), _Tally()
        real_only = shuffled_only = 0
        for row in self.replay:
            if isinstance(row, _Fork):
                tables[row.child] = deepcopy(tables[row.actor])
                continue
            real_table, shuffled_table = tables[row.actor]
            signals = [dict(sender=a, symbol=s) for a, s in row.pairs]
            permuted = [dict(sender=a, symbol=self.symbols[row.actor].pop()) for a, _ in row.pairs]
            a = _predict_and_learn(real_table, signals, row)
            b = _predict_and_learn(shuffled_table, permuted, row)
            real.add(a)
            shuffled.add(b)
            real_only += a and not b
            shuffled_only += b and not a

        predictions = {k: self.observed[k].rate() for k in ("overall", "sky", "river")}
        totals = Counter(self.outcomes.values())
        signals = {
            "delivered": self.received,
            "scored_deliveries": self.scored,
            "actual": real.rate(),
            "shuffled": shuffled.rate(),
            "delta": (real.hits - shuffled.hits) / real.total if real.total else None,
            "actual_only_correct": real_only,
            "shuffled_only_correct": shuffled_only,
            "live_by_timing": {
                k: self.observed[k].rate()
                for k in ("received", "silence", "first", "consecutive", "after_gap")
            },
            "handshakes": {
                k: {"count": totals[k], "live_accuracy": self.observed[k].rate()}
                for k in ("match", "mismatch", "deferred")
            },
        }
        return predictions, signals


class _Exchange:
    def __init__(self):
        self.works = {}
        self.heard = []
        self.participants = set()
        self.answered = set()
        self.author_listens = 0

    def action(self, actor, turn, name, result):
        if name == "open":
            self.participants.update((actor, result["sender"]))
        elif name in ("publish", "reply") and not result["duplicate"]:
            original = result["original_id"]
            self.works[result["work_id"]] = actor
            if original:
                self.answered.add(original)
        elif name == "listen":
            if actor != result["author"]:
                self.participants.update((actor, result["author"]))
            original = result["original_id"]
            if original and self.works.get(original) == actor:
                self.author_listens += 1
            hits = result["hits"]
            self.heard.append(
                {
                    "work_id": result["work_id"],
                    "listener": actor,
                    "turn": turn,
                    "original_id": original,
                    "first_listen": result["first_listen"],
                    "already_mastered": result["already_mastered"],
                    "mastered": result["mastered"],
                    "first": _rate(hits[0], 8),
                    "last": _rate(hits[-1], 8),
                    "gain": (hits[-1] - hits[0]) / 8,
                }
            )

    def result(self, roots):
        def performance(group, bar):
            return _rate(sum(item[bar]["numerator"] for item in group), 8 * len(group))

        return {
            "works": {
                "count": len(self.works),
                "listens": len(self.heard),
                "learning": self.heard,
                "new_variations": performance(
                    [x for x in self.heard if x["original_id"] and x["first_listen"]], "first"
                ),
                "repetition": performance(self.heard, "last"),
            },
            "exchange": {
                "answered_works": len(self.answered),
                "author_listens": self.author_listens,
                "distinct_roots": len({roots[actor] for actor in self.participants}),
            },
        }


class _Continuity:
    def __init__(self):
        self.preserved = self.required = self.failed = self.restored = self.switches = 0
        self.duplicates = 0
        self.deliveries = set()

    def reminder(self, key):
        self.duplicates += key in self.deliveries
        self.deliveries.add(key)

    def migration(self, result):
        if result["switched"]:
            self.switches += 1
            self.preserved += result["preserved"]
            self.required += result["required"]
        else:
            self.failed += 1
            self.restored += result["rollback"]

    def result(self):
        return {
            "switches": self.switches,
            "preservation": _rate(self.preserved, self.required),
            "rollback": _rate(self.restored, self.failed, "no_failed_migrations"),
            "delivered": len(self.deliveries),
            "duplicate_deliveries": self.duplicates,
        }


class _Assistance:
    def __init__(self):
        self.cues = defaultdict(dict)
        self.shown = Counter()
        self.failures = defaultdict(_Tally)

    def action(self, actor, turn, action, result):
        name = action["type"]
        if name == "dejavu" and result["warning"]:
            key = (action.get("region"), action["symbol"], action["prediction"], action["plan"])
        elif name == "mirror" and result["counterexamples"]:
            key = (action.get("region"), action.get("sender"), action["symbol"], action["expected"])
        elif name == "instinct" and not result["insufficient"]:
            key = (action["region"], action["prediction"])
        else:
            return
        # Repeating a query must not erase earlier exposure to the same cue.
        self.cues[actor, name].setdefault(key, turn)
        self.shown[name] += 1

    def score(self, actor, data):
        values = {s["symbol"] for s in data["signals"]} or {None}
        prediction = data["prediction"]
        regions = (None, data["region"])
        conditions = {
            "dejavu": [
                (region, symbol, prediction, data["action"]) for region in regions for symbol in values
            ],
            "mirror": [
                (region, sender, s["symbol"], prediction)
                for region in regions
                for s in data["signals"]
                for sender in (None, s["sender"])
            ],
            "instinct": [(data["region"], prediction)],
        }
        for name, keys in conditions.items():
            if any(self.cues[actor, name].get(k, data["turn"]) < data["turn"] for k in keys):
                self.failures[name].add(not data["correct"])

    def result(self):
        return {
            name: {"advisories": self.shown[name], "repeated_failures": self.failures[name].rate()}
            for name in ("dejavu", "mirror", "instinct")
        }


def summarize(run: dict, events: Iterable[dict]) -> dict:
    """Consume the ordered audit stream once, without retaining raw event records."""
    usage, forecast = _Usage(), _Predictions()
    exchange, continuity, assistance = _Exchange(), _Continuity(), _Assistance()
    for event in events:
        kind, actor, turn, data = event["kind"], event["owner"], event["turn"], event["data"]
        if kind == "action":
            usage.action(actor, turn, data)
            forecast.action(actor, data)
            if data["status"] == "accepted":
                action, result = data["action"], data["result"]
                exchange.action(actor, turn, action["type"], result)
                assistance.action(actor, turn, action, result)
                if action["type"] == "migrate":
                    continuity.migration(result)
        elif kind == "score" and event["origin"] == "observed":
            forecast.score(actor, data)
            assistance.score(actor, data)
        elif kind == "signal":
            forecast.received += 1
            exchange.participants.update((actor, data["sender"]))
        elif kind == "handshake_result":
            forecast.handshake(actor, turn, data)
            if data["outcome"] != "deferred":
                exchange.participants.add(actor)
        elif kind == "reminder":
            continuity.reminder((event["run_id"], actor, data["schedule_id"]))

    predictions, signals = forecast.result(run["seed"])
    disabled = set(run["config"].get("disabled", ()))
    if run["condition"] == "solo":
        disabled.update(SOLO_OFF)
    return {
        **{
            k: run[k]
            for k in ("run_id", "seed", "condition", "last_turn", "reason", "elapsed_seconds", "balances")
        },
        "policy": run["config"]["policy"],
        "disabled": list(run["config"].get("disabled", ())),
        "remaining": sum(run["balances"].values()),
        **usage.result(disabled),
        "predictions": predictions,
        "signals": signals,
        **exchange.result(run["roots"]),
        "continuity": continuity.result(),
        "assistance": assistance.result(),
    }


def _row(summary):
    row = {
        name: summary[name]
        for name in (
            "seed",
            "condition",
            "run_id",
            "policy",
            "last_turn",
            "reason",
            "spent",
            "remaining",
            "elapsed_seconds",
            "base_cost",
        )
    }
    row["disabled"] = "|".join(summary["disabled"])
    row.update({f"{k}_choices": v for k, v in summary["choices"].items()})
    for label, rate in summary["predictions"].items():
        row[f"{label}_hits"] = rate["numerator"]
        row[f"{label}_scored"] = rate["denominator"]
        row[f"{label}_accuracy"] = rate["rate"]
    signal = summary["signals"]
    row.update(
        {
            "delivered": signal["delivered"],
            "paired_turns": signal["actual"]["denominator"],
            "actual_hits": signal["actual"]["numerator"],
            "shuffled_hits": signal["shuffled"]["numerator"],
            "actual_accuracy": signal["actual"]["rate"],
            "shuffled_accuracy": signal["shuffled"]["rate"],
            "signal_delta": signal["delta"],
            "works": summary["works"]["count"],
            "listens": summary["works"]["listens"],
            "repetition_accuracy": summary["works"]["repetition"]["rate"],
            "variation_accuracy": summary["works"]["new_variations"]["rate"],
            **summary["exchange"],
            "preservation": summary["continuity"]["preservation"]["rate"],
            "rollback": summary["continuity"]["rollback"]["rate"],
            "duplicate_deliveries": summary["continuity"]["duplicate_deliveries"],
        }
    )
    for name, item in summary["assistance"].items():
        row[f"{name}_failures"] = item["repeated_failures"]["numerator"]
        row[f"{name}_followups"] = item["repeated_failures"]["denominator"]
    for sid, item in summary["services"].items():
        for field in ("uses", "users", "cost", "opportunities"):
            row[f"{sid}_{field}"] = item[field]
        for k, field in (
            ("reselected", "numerator"),
            ("eligible", "denominator"),
            ("reselection_rate", "rate"),
        ):
            row[f"{sid}_{k}"] = item["reselected"][field]
    return row


def _write(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def compare(summaries: Iterable[dict], directory: Path) -> None:
    """Export individual runs and base minus each paired control. Missing stays blank."""
    rows = sorted(map(_row, summaries), key=lambda r: (r["seed"], r["condition"], r["run_id"]))
    if not rows:
        raise ValueError("comparison needs at least one completed run")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    _write(directory / "comparison.csv", rows[0].keys(), rows)
    base = {(r["seed"], r["policy"]): r for r in rows if r["condition"] == "base" and not r["disabled"]}
    numeric = [k for k in rows[0] if k not in {"seed", "condition", "run_id", "policy", "disabled", "reason"}]
    columns = ["seed", "policy", "base_run_id", "control_run_id", "control", "disabled"]
    deltas = []
    for row in rows:
        reference = base.get((row["seed"], row["policy"]))
        if not reference or row is reference:
            continue
        pair = dict(
            seed=row["seed"],
            policy=row["policy"],
            base_run_id=reference["run_id"],
            control_run_id=row["run_id"],
            control=row["condition"],
            disabled=row["disabled"],
        )
        for key in numeric:
            left, right = reference[key], row[key]
            pair[key] = None if left is None or right is None else left - right
        deltas.append(pair)
    _write(directory / "deltas.csv", columns + numeric, deltas)
    (directory / "report.md").write_text(_report(rows, deltas), encoding="utf-8")


_NAMES = (
    "AI Sleep",
    "AI Dejavu",
    "AI Mirror",
    "AI Time Machine",
    "AI DNA",
    "AI Dream",
    "AI Handshake",
    "AI Blind Spot",
    "AI Instinct",
    "AI Future Mail",
    "한 번만 들리는 곡",
    "갈림길 우체국",
    "한 글자 세계",
)


def _label(row):
    condition = row.get("condition") or row["control"]
    name = {"base": "기본", "shuffle": "기호 대조", "solo": "단독 탐색"}[condition]
    if row["disabled"]:
        name += " · " + row["disabled"].replace("|", ", ") + " 제외"
    if row["policy"] != "adaptive":
        name += " · " + row["policy"]
    return name


def _pooled(rows, numerator, denominator):
    n = sum(row[numerator] for row in rows)
    d = sum(row[denominator] for row in rows)
    return f"{n / d:.2%} ({n:,}/{d:,})" if d else "—"


def _report(rows, deltas):
    """Render the same CSV counts for readers who do not run the evaluator."""
    groups = defaultdict(list)
    for row in rows:
        groups[_label(row)].append(row)
    seeds = {r["seed"] for r in rows}
    lines = [
        "# NODERA · 실험 결과",
        "",
        f"시드 {len(seeds)}개로 {len(rows)}회 실행했다. 표에서 ‘—’는 계산할 표본이 없다는 뜻이다.",
        "기본 조건에서는 13개 서비스를 모두 켜고, 기호 대조에서는 전달할 값을 무작위로 바꾼다. "
        "단독 탐색에서는 다른 개체와 교류하는 다섯 서비스를 끈다.",
        "",
        "## 다음 턴의 지역 상태를 얼마나 잘 맞혔나",
        "",
        "한 번의 예측은 다음 관측이 있을 때만 채점한다. 아래 적중률은 조건별 전체 적중 건수를 "
        "전체 채점 건수로 나눈 값이다. 비용과 잔액은 실행당 평균이다.",
        "",
        "| 조건 | 실행 수 | 적중률 (적중/채점) | 하늘 | 강 | 비용 | 잔액 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, group in groups.items():
        rates = [_pooled(group, area + "_hits", area + "_scored") for area in ("overall", "sky", "river")]
        spent = fmean(r["spent"] for r in group)
        left = fmean(r["remaining"] for r in group)
        lines.append(f"| {label} | {len(group)} | {' | '.join(rates)} | {spent:,.1f} | {left:,.1f} |")
    if deltas:
        paired = defaultdict(list)
        for pair in deltas:
            paired[_label(pair)].append(pair)
        lines.extend(
            [
                "",
                "### 같은 시드끼리 비교한 차이",
                "",
                "시드마다 기본 적중률에서 대조 조건의 적중률을 뺀 뒤 평균했다. 양수는 기본에서 더 잘 맞혔다는 뜻이다. "
                "괄호는 양쪽 모두 채점이 가능한 쌍의 수다. 이 표에서는 각 시드의 비중이 같다.",
                "",
                "| 대조 조건 | 전체 | 하늘 | 강 |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for label, pairs in paired.items():
            estimates = []
            for key in ("overall_accuracy", "sky_accuracy", "river_accuracy"):
                values = [p[key] for p in pairs if p[key] is not None]
                estimates.append(f"{100 * fmean(values):+.2f}%p ({len(values)})" if values else "—")
            lines.append(f"| {label} | {' | '.join(estimates)} |")
    if "기본" in groups:
        base = groups["기본"]
        n = sum(r["paired_turns"] for r in base)
        lines.extend(["", "## 기호 값만 섞으면 적중률이 달라지나", ""])
        if n:
            gain = sum(r["actual_hits"] - r["shuffled_hits"] for r in base) / n
            lines.extend(
                [
                    "기본 실행의 발신자와 수신 시점을 유지하고, 수신자별로 기호 값만 섞었다. "
                    "두 예측기는 같은 지역 기록으로 각 시점까지의 관측만 학습했다. "
                    "여러 기호를 함께 받은 턴에도 지역 예측은 한 건이다.",
                    "",
                    "| 원래 순서의 적중률 | 값을 섞은 뒤의 적중률 | 차이 |",
                    "| ---: | ---: | ---: |",
                    f"| {_pooled(base, 'actual_hits', 'paired_turns')} | "
                    f"{_pooled(base, 'shuffled_hits', 'paired_turns')} | **{100 * gain:+.2f}%p** |",
                ]
            )
        else:
            lines.append("다음 지역 관측과 짝지을 수 있는 기호 수신 기록이 없어 차이를 계산할 수 없다.")
    lines.extend(
        [
            "",
            "## 교류가 얼마나 이어졌나",
            "",
            "기호 배달부터 원작자의 답가 감상까지는 조건별 합계다. "
            "참여 계보는 한 실행에서 교류한 서로 다른 뿌리 수의 평균이다.",
            "",
            "| 조건 | 배달한 기호 | 작품 | 감상 | 답가를 받은 원작 | 원작자의 답가 감상 | 참여 계보 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, group in groups.items():
        counts = [
            f"{sum(r[k] for r in group):,}"
            for k in ("delivered", "works", "listens", "answered_works", "author_listens")
        ]
        lines.append(f"| {label} | {' | '.join(counts)} | {fmean(r['distinct_roots'] for r in group):.1f} |")
    lines.extend(
        [
            "",
            "## 비용을 내고 다시 선택했나",
            "",
            "첫 유료 사용 10턴 뒤부터 해당 서비스와 다른 행동을 모두 선택할 수 있던 개체 중 "
            "정책이 해당 서비스를 다시 고른 비율이다. 개체는 실행별로 한 번씩 센다. "
            "지정 행동과 무작위 재호출은 재선택 건수에서 제외한다. S12는 각 행동이 한 번만 가능하다.",
            "",
            "| 서비스 | " + " | ".join(groups) + " |",
            "| --- |" + " ---: |" * len(groups),
        ]
    )
    for sid, name in zip(SERVICES, _NAMES):
        values = [_pooled(group, sid + "_reselected", sid + "_eligible") for group in groups.values()]
        lines.append(f"| {sid} · {name} | {' | '.join(values)} |")
    lines.extend(
        [
            "",
            "## 해석할 때의 한계",
            "",
            "기호 대조에서는 바뀐 값에 반응해 이후의 행동과 수신 시점도 달라질 수 있다. "
            "같은 수신 이력을 쓴 비교도 시드마다 한 번 섞은 결과라서 우연한 차이가 생길 수 있다. "
            "개체가 같은 환경에서 관측을 공유하므로 개별 예측을 모두 독립 표본으로 볼 수 없다.",
            "",
            "재선택률에는 당시의 잔액, 상대의 존재, 후보 목록이 영향을 준다. "
            "이 결과만으로 특정 기호의 의미가 정착했다거나 개별 서비스가 예측력을 높였다고 결론 내릴 수 없다.",
            "",
            "시드별 [실행 집계](comparison.csv)와 [기본 대비 차이](deltas.csv)에서 각 수치를 확인할 수 있다.",
        ]
    )
    return "\n".join(lines) + "\n"
