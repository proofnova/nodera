"""Read-only evaluation of completed NODERA runs. No feedback enters the world."""

import csv
import json
import random
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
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
            if actor != result["author"] and not result["author"].startswith("archive:"):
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


_AREAS = ("overall", "sky", "river")
_COUNTS = ("delivered", "works", "listens", "answered_works", "author_listens")
_TOTALS = (
    "runs",
    "spent",
    "remaining",
    "distinct_roots",
    "paired_turns",
    "actual_hits",
    "shuffled_hits",
    *_COUNTS,
    *(f"{area}_{field}" for area in _AREAS for field in ("hits", "scored")),
    *(f"{sid}_{field}" for sid in SERVICES for field in ("eligible", "reselected")),
)
_GAPS = tuple(f"{area}_{field}" for area in _AREAS for field in ("sum", "pairs"))
_PAIR_HEADER = ("seed", "policy", "base_run_id", "control_run_id", "control", "disabled")
_TEXT_COLUMNS = {"seed", "condition", "run_id", "policy", "disabled", "reason"}
_NAMES = (
    "기억 정리",
    "반복 실패 경고",
    "가설의 반례 찾기",
    "과거 선택 다시 시험하기",
    "예측 모델 바꾸기",
    "가상 상황 연습",
    "기호 해석 대조",
    "빠진 조건 찾기",
    "다른 AI의 경험 공유·조회",
    "미래의 나에게 메모 보내기",
    "기호로 작품 만들고 듣기",
    "분기와 편지 교환",
    "기호 보내기",
)


def _label(row):
    condition = row.get("condition") or row["control"]
    name = {"base": "기본", "shuffle": "기호 대조", "solo": "단독 탐색"}[condition]
    if row["disabled"]:
        name += " · " + row["disabled"].replace("|", ", ") + " 제외"
    if row["policy"] != "adaptive":
        name += " · " + row["policy"]
    return name


def _spool(db, summaries):
    """Keep just the CSV fields. Index order matches Python's stable numeric sort."""

    # Config accepts arbitrary Python integer seeds, including values beyond int64.
    def numeric(left, right):
        a, b = int(left), int(right)
        return (a > b) - (a < b)

    db.create_collation("numeric_seed", numeric)
    db.executescript("""
        PRAGMA cache_size = -2048;
        PRAGMA temp_store = FILE;
        CREATE TABLE runs (
            seq INTEGER PRIMARY KEY, seed TEXT COLLATE numeric_seed,
            condition TEXT, run_id TEXT, policy TEXT, is_base INTEGER, payload TEXT
        );
        CREATE INDEX ordered ON runs(seed, condition, run_id, seq);
        CREATE INDEX baselines ON runs(seed, policy, run_id DESC, seq DESC) WHERE is_base;
    """)

    def records():
        for row in map(_row, summaries):
            baseline = row["condition"] == "base" and not row["disabled"]
            yield (
                str(row["seed"]),
                row["condition"],
                row["run_id"],
                row["policy"],
                baseline,
                json.dumps(row, separators=(",", ":"), allow_nan=False),
            )

    with db:
        db.executemany("INSERT INTO runs VALUES (NULL, ?, ?, ?, ?, ?, ?)", records())
    if not db.execute("SELECT 1 FROM runs LIMIT 1").fetchone():
        raise ValueError("comparison needs at least one completed run")


# Joining by sequence distinguishes two equal run IDs. As before, the last base
# in sorted order wins if a caller supplies multiple baselines for one seed.
_ORDERED_PAIRS = """
    SELECT r.payload, CASE WHEN r.seq != b.seq THEN b.payload END
    FROM runs AS r
    LEFT JOIN runs AS b ON b.seq = (
        SELECT seq FROM runs WHERE is_base AND seed = r.seed AND policy = r.policy
        ORDER BY run_id DESC, seq DESC LIMIT 1
    )
    ORDER BY r.seed, r.condition, r.run_id, r.seq
"""


def _accumulator(db, table, fields):
    """Create an on-disk running total for each distinct display group.

    Table and column names are private module constants. Values are bound.
    """
    db.execute(f"CREATE TABLE {table} (label TEXT UNIQUE, {', '.join(fields)})")
    placeholders = ", ".join("?" for _ in range(1 + len(fields)))
    changes = ", ".join(f"{k} = {k} + excluded.{k}" for k in fields)
    return f"INSERT INTO {table} VALUES ({placeholders}) ON CONFLICT(label) DO UPDATE SET {changes}"


def _difference(row, reference, numeric):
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
    return pair


def _csvs(db, comparison, deltas):
    add_run = _accumulator(db, "totals", _TOTALS)
    add_pair = _accumulator(db, "gaps", _GAPS)
    rows = seeds = exhausted = 0
    previous = None
    for payload, baseline in db.execute(_ORDERED_PAIRS):
        row = json.loads(payload)
        if not rows:
            numeric = [k for k in row if k not in _TEXT_COLUMNS]
            actual = csv.DictWriter(comparison, fieldnames=tuple(row), lineterminator="\n")
            paired = csv.DictWriter(deltas, fieldnames=(*_PAIR_HEADER, *numeric), lineterminator="\n")
            actual.writeheader()
            paired.writeheader()
            earliest = latest = row["last_turn"]
        actual.writerow(row)
        rows += 1
        seeds += row["seed"] != previous
        previous = row["seed"]
        exhausted += row["reason"] == "budget_exhausted"
        earliest = min(earliest, row["last_turn"])
        latest = max(latest, row["last_turn"])
        db.execute(add_run, (_label(row), 1, *(row[k] for k in _TOTALS[1:])))
        if baseline is None:
            continue
        pair = _difference(row, json.loads(baseline), numeric)
        paired.writerow(pair)
        values = [_label(pair)]
        for area in _AREAS:
            gap = pair[f"{area}_accuracy"]
            values.extend((gap if gap is not None else 0, int(gap is not None)))
        db.execute(add_pair, values)
    return rows, seeds, exhausted, earliest, latest


def compare(summaries: Iterable[dict], directory: Path) -> None:
    """Consume even a one-shot iterable. Keep sorted rows and aggregates on disk."""
    directory = Path(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent, prefix=".nodera-compare-") as temp:
        stage = Path(temp)
        with closing(sqlite3.connect(stage / "rows.sqlite")) as db:
            _spool(db, summaries)
            with (
                (stage / "comparison.csv").open("w", newline="", encoding="utf-8") as runs,
                (stage / "deltas.csv").open("w", newline="", encoding="utf-8") as pairs,
                db,
            ):
                counts = _csvs(db, runs, pairs)
            db.row_factory = sqlite3.Row
            with (stage / "report.md").open("w", encoding="utf-8") as report:
                _report(db, report, *counts)
        directory.mkdir(exist_ok=True)
        for filename in ("comparison.csv", "deltas.csv", "report.md"):
            (stage / filename).replace(directory / filename)


def _pooled(group, numerator, denominator):
    n, d = group[numerator], group[denominator]
    return f"{n / d:.2%} ({n:,}/{d:,})" if d else "—"


def _report(db, out, runs, seeds, exhausted, earliest, latest):
    """Write each section from its small indexed aggregate rows."""

    def line(text=""):
        out.write(text + "\n")

    def groups():
        return db.execute("SELECT * FROM totals ORDER BY rowid")

    base = db.execute("SELECT * FROM totals WHERE label = '기본'").fetchone()
    line("# NODERA 실험 결과")
    line()
    if base and base["paired_turns"]:
        n, actual, shuffled = base["paired_turns"], base["actual_hits"], base["shuffled_hits"]
        gain = (actual - shuffled) / n
        if actual == shuffled:
            difference = "두 경우의 적중 건수가 같았습니다."
        else:
            direction = "더" if actual > shuffled else "덜"
            difference = f"원래 기호를 썼을 때 {abs(actual - shuffled):,}건 {direction} 맞혔습니다."
        line(
            f"**기호를 받은 뒤의 예측 {n:,}건 중 원래 기호로는 {actual:,}건, "
            f"기호 값을 섞었을 때는 {shuffled:,}건을 맞혔습니다.** "
            f"{difference} 적중률 차이는 {100 * gain:+.2f}%p입니다."
        )
        line()
    line(
        f"시드 {seeds:,}개로 {runs:,}회 실행했습니다. 시드는 하늘과 강이 어떻게 변할지 정하는 시작 번호입니다. "
        "같은 시드끼리 비교하면 같은 환경에서 AI의 선택이 어떻게 달라지는지 볼 수 있습니다."
    )
    if exhausted:
        frequency = "모든 실행이" if exhausted == runs else f"전체 {runs:,}회 중 {exhausted:,}회가"
        duration = f"{earliest:,}~{latest:,}" if earliest != latest else f"{earliest:,}"
        line(f"{frequency} 행동 예산을 다 써서 끝났습니다. 실행 길이는 {duration}턴이었습니다.")
    line()
    line("## AI는 무엇을 예측했나요?")
    line()
    line(
        "하늘에 있는 AI는 다음 턴의 빛을, 강에 있는 AI는 다음 턴의 수위를 예측합니다. "
        "다음 관측이 있어야 정답을 알 수 있으므로 마지막 예측은 채점하지 않습니다."
    )
    line()
    line("- **기본**에서는 13개 서비스를 모두 쓸 수 있습니다.")
    line("- **기호 대조**에서는 보낸 기호를 배달하기 전에 무작위 값으로 바꿉니다.")
    line("- **단독 탐색**에서는 다른 AI와 교류하는 다섯 서비스를 끕니다.")
    line()
    line(
        "아래 적중률은 조건별로 모든 예측을 모아 계산했습니다. 괄호는 맞힌 건수와 채점한 건수입니다. "
        "‘—’는 계산할 수 있는 사례가 없다는 뜻입니다."
    )
    line()
    line("| 조건 | 실행 수 | 전체 적중률 | 하늘 | 강 |")
    line("| --- | ---: | ---: | ---: | ---: |")
    for group in groups():
        rates = [_pooled(group, area + "_hits", area + "_scored") for area in _AREAS]
        line(f"| {group['label']} | {group['runs']:,} | {' | '.join(rates)} |")
    if db.execute("SELECT 1 FROM gaps LIMIT 1").fetchone():
        line()
        line("### 같은 환경에서 비교하면 얼마나 차이 날까요?")
        line()
        line(
            "시드마다 기본 적중률에서 대조 조건의 적중률을 뺀 뒤 평균했습니다. "
            "양수면 기본 조건에서 더 잘 맞혔다는 뜻입니다. 괄호는 양쪽 모두 채점할 수 있었던 실행 쌍의 수입니다."
        )
        line()
        line("| 대조 조건 | 전체 차이 | 하늘 | 강 |")
        line("| --- | ---: | ---: | ---: |")
        for group in db.execute("SELECT * FROM gaps ORDER BY rowid"):
            estimates = []
            for area in _AREAS:
                count = group[area + "_pairs"]
                value = group[area + "_sum"]
                estimates.append(f"{100 * value / count:+.2f}%p ({count:,})" if count else "—")
            line(f"| {group['label']} | {' | '.join(estimates)} |")
        line()
        line(
            "위의 전체 적중률은 예측이 많은 실행에 더 큰 비중을 줍니다. 여기서는 시드마다 비중이 같아 "
            "두 표의 차이가 다를 수 있습니다. 적중률이 49%에서 50%로 오르면 1%p 차이입니다."
        )
    if base:
        line()
        line("## 기호 값을 섞으면 적중률이 달라지나요?")
        line()
        if base["paired_turns"]:
            line(
                "실행 도중 기호를 바꾸면 이후 대화 상대나 발송 시점도 바뀔 수 있습니다. "
                "그래서 기본 실행의 기록에서 보낸 AI와 받은 시점은 그대로 두고 기호 값만 섞어 다시 예측했습니다."
            )
            line()
            line("| 원래 기호 | 값을 섞은 기호 | 원래 기호의 적중률 차이 |")
            line("| ---: | ---: | ---: |")
            line(
                f"| {_pooled(base, 'actual_hits', 'paired_turns')} | "
                f"{_pooled(base, 'shuffled_hits', 'paired_turns')} | **{100 * gain:+.2f}%p** |"
            )
            line()
            line(
                "한 AI가 같은 턴에 기호를 여러 개 받아도 예측은 한 건입니다. "
                "마지막 턴에 도착한 기호는 다음 관측이 없어 제외했습니다. "
                "그래서 채점한 예측 수와 아래의 기호 배달 수가 다를 수 있습니다."
            )
        else:
            line("기호 수신과 다음 관측이 모두 기록된 사례가 없어 적중률 차이를 계산할 수 없습니다.")
    line()
    line("## AI는 무엇을 주고받았나요?")
    line()
    line(
        "AI는 실제로 보낸 기호 여덟 개로 작품을 만들 수 있습니다. 다른 AI가 그 순서를 바꿔 만든 작품이 답가입니다. "
        "아래 다섯 열은 각 조건의 모든 실행을 합친 횟수입니다."
    )
    line()
    line("| 조건 | 기호 배달 | 작품 | 감상 | 답가를 받은 원작 | 원작자가 답가를 들은 횟수 |")
    line("| --- | ---: | ---: | ---: | ---: | ---: |")
    for group in groups():
        line(f"| {group['label']} | " + " | ".join(f"{group[k]:,}" for k in _COUNTS) + " |")
    line()
    line(
        "한 AI에서 갈라져 나온 개체들은 한 계보로 셉니다. 다음 표는 한 번 실행할 때 교류에 참여한 계보 수와 "
        "행동에 쓴 점수, 남은 점수의 평균입니다."
    )
    line()
    line("| 조건 | 참여 계보 | 쓴 점수 | 남은 점수 |")
    line("| --- | ---: | ---: | ---: |")
    for group in groups():
        averages = [f"{group[k] / group['runs']:,.1f}" for k in ("distinct_roots", "spent", "remaining")]
        line(f"| {group['label']} | {' | '.join(averages)} |")
    line()
    line("## 어떤 기능을 다시 선택했나요?")
    line()
    line(
        "처음 비용을 낸 뒤 10턴 이상 지나 같은 기능과 다른 행동 중 하나를 고를 수 있었던 AI를 셌습니다. "
        "그중 스스로 같은 기능에 다시 비용을 낸 비율입니다. 시험에서 정한 행동과 무작위 재호출은 제외했습니다."
    )
    line()
    line(
        "괄호는 다시 선택한 AI 수와 기회가 있던 AI 수입니다. 한 AI는 실행별로 한 번씩 셉니다. "
        "S12의 각 행동은 한 번만 가능하므로 재선택률이 없습니다."
    )
    line()
    out.write("| 서비스 |")
    for group in groups():
        out.write(f" {group['label']} |")
    line()
    out.write("| --- |")
    for _ in groups():
        out.write(" ---: |")
    line()
    for sid, name in zip(SERVICES, _NAMES):
        out.write(f"| {sid} · {name} |")
        for group in groups():
            out.write(f" {_pooled(group, sid + '_reselected', sid + '_eligible')} |")
        line()
    line()
    line("## 어디까지 해석할 수 있나요?")
    line()
    line(
        "각 실행에서 기호를 한 번만 섞었기 때문에 우연한 차이가 생길 수 있습니다. "
        "같은 섬의 AI들은 환경도 공유합니다. 적중률 차이만으로 특정 기호의 뜻이 정착했다고 단정하기 어렵습니다."
    )
    line()
    line(
        "재선택률은 잔액과 상대의 존재, 그때 쓸 수 있던 기능에도 영향을 받습니다. "
        "많이 다시 선택한 기능이 예측 실력을 높였는지는 별도로 시험해야 합니다."
    )
    line()
    line(
        "시드별 [실행 집계](comparison.csv)와 [기본 대비 차이](deltas.csv)에서 세부 수치를 확인할 수 있습니다."
    )
