"""Publish only aggregate results and public cultural records from a lineage."""

import csv
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .inquiry import RULE_FIELDS

_COUNTS = (
    "dreams",
    "proposals",
    "accepted",
    "rejected",
    "retired",
    "inherited",
    "inherited_works",
    "new_works",
    "remixes",
    "signals",
    "hits",
    "trials",
    "early_hits",
    "early_trials",
    "used",
    "correct",
)
_KEYS = ("generation", "seed", "condition", "agents", "last_turn", "active", *_COUNTS)
_OPTIONAL = ("inherited_listeners", "listener_pairs", "without_rule_hits")
_COLUMNS = (
    *_KEYS,
    *_OPTIONAL,
    "accuracy",
    "early_accuracy",
    "rule_accuracy",
    "gap_pp",
    "early_gap_pp",
    "discoveries",
    "motifs",
)
_EXAMPLES = 24
_MODES = {"inherit": "계승", "reset": "초기화"}
_STATES = {"accepted": "채택", "rejected": "기각", "retired": "폐기"}


def _check(valid, message):
    if not valid:
        raise ValueError(message)


def _count(value):
    return type(value) is int and value >= 0


def _symbols(value, length):
    return isinstance(value, str) and len(value) == length and all(ch in "0123" for ch in value)


def _discovery(item):
    _check(isinstance(item, dict), "invalid discovery")
    data = {key: item.get(key) for key in RULE_FIELDS}
    _check(
        isinstance(data["id"], str) and re.fullmatch(r"g[1-9][0-9]*[.]h[1-9][0-9]*", data["id"]),
        "invalid rule ID",
    )
    _check(_symbols(data["word"], 2) and data["word"][0] < data["word"][1], "invalid dialect pair")
    _check(type(data["meaning"]) is int and data["meaning"] in (0, 1), "invalid meaning")
    _check(all(_count(data[k]) for k in ("support", "trials", "roots")), "invalid evidence counts")
    _check(data["support"] <= data["trials"], "invalid evidence fraction")
    _check(isinstance(data["state"], str) and data["state"] in _STATES, "invalid rule state")
    return data


def _public(row):
    """An explicit allowlist prevents private fields following a public record."""
    _check(isinstance(row, dict) and all(k in row for k in _KEYS), "incomplete generation")
    data = {k: row[k] for k in _KEYS}
    _check(type(data["seed"]) is int, "invalid seed")
    _check(data["condition"] in ("inherit", "reset"), "unknown comparison condition")
    for k in ("generation", "agents", "last_turn", "active", *_COUNTS):
        _check(_count(data[k]), f"invalid {k}")
    _check(data["generation"] > 0 and data["agents"] > 0, "invalid generation or population")
    for k in _OPTIONAL:
        value = row.get(k)
        _check(value is None or _count(value), f"invalid {k}")
        data[k] = value
    for part, total in (
        ("hits", "trials"),
        ("early_hits", "early_trials"),
        ("early_hits", "hits"),
        ("early_trials", "trials"),
        ("correct", "used"),
        ("without_rule_hits", "used"),
        ("remixes", "new_works"),
    ):
        _check(data[part] is None or data[part] <= data[total], f"{part} exceeds {total}")
    items = row.get("discoveries", [])
    _check(isinstance(items, list), "invalid discoveries")
    data["discoveries"] = [_discovery(item) for item in items]
    motifs = row.get("motifs", [])
    _check(isinstance(motifs, list) and all(_symbols(m, 3) for m in motifs), "invalid motifs")
    data["motifs"] = motifs
    return data


def _index(db, rows):
    db.executescript("""
        PRAGMA cache_size=-2048;
        PRAGMA temp_store=FILE;
        CREATE TABLE history (generation INTEGER, mode TEXT, body TEXT, PRIMARY KEY(mode,generation));
    """)
    try:
        with db:
            db.executemany(
                "INSERT INTO history VALUES (?,?,?)",
                (
                    (row["generation"], row["condition"], json.dumps(row, allow_nan=False))
                    for row in map(_public, rows)
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError("duplicate generation and condition") from exc
    generations, last = db.execute(
        "SELECT count(*), max(generation) FROM history WHERE mode='inherit'"
    ).fetchone()
    _check(generations and generations == last, "inherit generations must be contiguous from 1")
    controls = db.execute("SELECT count(*) FROM history WHERE mode='reset'").fetchone()[0]
    _check(controls in (0, generations), "missing or extra reset generation")
    return generations, bool(controls)


def _pairs(db, paired):
    for left, right in db.execute("""
        SELECT a.body, b.body FROM history a
        LEFT JOIN history b ON b.generation = a.generation AND b.mode='reset'
        WHERE a.mode='inherit' ORDER BY a.generation
    """):
        row = json.loads(left)
        other = json.loads(right) if right is not None else None
        if paired:
            _check(other and other["seed"] == row["seed"], "unmatched generation or seed")
            _check(other["agents"] == row["agents"], "unmatched initial population")
        yield row, other


def _rate(n, d):
    return n / d if d else None


def _sample(hits, trials):
    return {"hits": hits, "trials": trials, "accuracy": _rate(hits, trials)}


def _gap(a, n, b, m):
    return 100 * (a * m - b * n) / (n * m) if n and m else None


class _Transfer:
    """Each eligible descendant pair has equal weight in the mean gap."""

    def __init__(self, prefix):
        self.prefix = prefix
        self.pairs = self.eligible = self.wins = self.ties = self.losses = 0
        self.total = 0.0
        self.low = self.high = None
        self.hits = self.trials = self.reset_hits = self.reset_trials = 0

    def add(self, row, other):
        if other is None or row["generation"] == 1:
            return None
        self.pairs += 1
        h, t = self.prefix + "hits", self.prefix + "trials"
        gap = _gap(row[h], row[t], other[h], other[t])
        if gap is None:
            return None
        self.eligible += 1
        self.wins += gap > 0
        self.ties += gap == 0
        self.losses += gap < 0
        self.total += gap
        self.low = gap if self.low is None else min(gap, self.low)
        self.high = gap if self.high is None else max(gap, self.high)
        self.hits += row[h]
        self.trials += row[t]
        self.reset_hits += other[h]
        self.reset_trials += other[t]
        return gap

    def result(self):
        return {
            "pairs": self.pairs,
            "eligible": self.eligible,
            "wins": self.wins,
            "ties": self.ties,
            "losses": self.losses,
            "mean_gap_pp": _rate(self.total, self.eligible),
            "min_gap_pp": self.low,
            "max_gap_pp": self.high,
            "inherit": _sample(self.hits, self.trials),
            "reset": _sample(self.reset_hits, self.reset_trials),
            "pooled_gap_pp": _gap(self.hits, self.trials, self.reset_hits, self.reset_trials),
        }


class _Condition:
    def __init__(self):
        self.counts = Counter()
        self.motifs = Counter()
        self.missing = set()
        self.examples = []

    def add(self, row):
        c = self.counts
        c.update({k: row[k] for k in _COUNTS})
        c["runs"] += 1
        c["turns"] += row["last_turn"]
        c["active"] = row["active"]  # Last generation's stock, never summed across time.
        for key in _OPTIONAL:
            if row[key] is None:
                self.missing.add(key)
            else:
                c[key] += row[key]
        if row["without_rule_hits"] is not None:
            c["matched_used"] += row["used"]
            c["matched_correct"] += row["correct"]
        if row["generation"] > 1:
            for key in ("hits", "trials", "early_hits", "early_trials"):
                c["descendant_" + key] += row[key]
        self.motifs.update(set(row["motifs"]))
        c["discovery_count"] += len(row["discoveries"])
        for item in row["discoveries"][: _EXAMPLES - len(self.examples)]:
            self.examples.append({k: row[k] for k in ("generation", "seed", "condition")} | item)

    def result(self):
        c = self.counts
        n = c["matched_used"]
        return {
            **{k: c[k] for k in ("runs", "turns", "active", "discovery_count", *_COUNTS)},
            **{k: None if k in self.missing else c[k] for k in _OPTIONAL},
            "accuracy": _rate(c["hits"], c["trials"]),
            "early_accuracy": _rate(c["early_hits"], c["early_trials"]),
            "rule_accuracy": _rate(c["correct"], c["used"]),
            "rule_comparison": {
                "used": n,
                "correct": c["matched_correct"],
                "without_rule_hits": c["without_rule_hits"],
                "gap_pp": _gap(c["matched_correct"], n, c["without_rule_hits"], n),
            },
            "descendants": {
                "overall": _sample(c["descendant_hits"], c["descendant_trials"]),
                "early": _sample(c["descendant_early_hits"], c["descendant_early_trials"]),
            },
            "motifs": [
                {"word": key, "generations": count}
                for key, count in sorted(self.motifs.items(), key=lambda x: (-x[1], x[0]))[:5]
            ],
        }


def _aggregate(db, csv_file, generations, paired):
    writer = csv.DictWriter(csv_file, fieldnames=_COLUMNS, lineterminator="\n")
    writer.writeheader()
    transfer = {"overall": _Transfer(""), "early": _Transfer("early_")}
    conditions = {"inherit": _Condition()}
    if paired:
        conditions["reset"] = _Condition()
    timeline = []
    for row, other in _pairs(db, paired):
        gap = transfer["overall"].add(row, other)
        early = transfer["early"].add(row, other)
        if row["generation"] <= 4 or row["generation"] > generations - 4:
            timeline.append(
                {
                    key: row[key]
                    for key in (
                        "generation",
                        "inherited",
                        "accepted",
                        "retired",
                        "active",
                        "dreams",
                        "new_works",
                        "remixes",
                    )
                }
                | {"early_gap_pp": early}
            )
        for data in (row, other):
            if data is None:
                continue
            conditions[data["condition"]].add(data)
            writer.writerow(
                {
                    **data,
                    "accuracy": _rate(data["hits"], data["trials"]),
                    "early_accuracy": _rate(data["early_hits"], data["early_trials"]),
                    "rule_accuracy": _rate(data["correct"], data["used"]),
                    "gap_pp": gap if data is row else None,
                    "early_gap_pp": early if data is row else None,
                    "discoveries": json.dumps(data["discoveries"], separators=(",", ":"), ensure_ascii=False),
                    "motifs": json.dumps(data["motifs"], separators=(",", ":")),
                }
            )

    return {
        "schema_version": 1,
        "generations": generations,
        "runs": generations * len(conditions),
        "paired": paired,
        "early_turns": 24,
        "conditions": {k: v.result() for k, v in conditions.items()},
        "transfer": {k: v.result() for k, v in transfer.items()},
        "discovery_limit_per_condition": _EXAMPLES,
        "discoveries": [item for v in conditions.values() for item in v.examples],
        "timeline": timeline,
    }


def build(rows, directory):
    """Consume public summaries once. Publish finished files only after all rows validate."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".chronicle-", dir=directory) as temp:
        stage = Path(temp)
        with closing(sqlite3.connect(stage / "index.sqlite")) as db:
            generations, paired = _index(db, rows)
            with (stage / "generations.csv").open("w", newline="", encoding="utf-8") as out:
                report = _aggregate(db, out, generations, paired)
        (stage / "civilization.json").write_text(
            json.dumps(report, allow_nan=False, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (stage / "chronicle.md").write_text(_markdown(report), encoding="utf-8")
        for name in ("generations.csv", "civilization.json", "chronicle.md"):
            (stage / name).replace(directory / name)
    return report


def _percent(hits, trials):
    return f"{hits / trials:.2%} ({hits:,}/{trials:,})" if trials else "—"


def _pp(value):
    return "—" if value is None else f"{value:+.2f}%p"


def _sample_text(sample):
    return _percent(sample["hits"], sample["trials"])


def _markdown(report):
    generations = report["generations"]
    modes = report["conditions"]
    culture = modes["inherit"]
    early = report["transfer"]["early"]
    lines = [
        "# NODERA · 문명 연대기",
        "",
        f"**{generations:,}세대** 동안 하늘의 AI가 보낸 기호를 강의 AI가 어떻게 해석하는지 관찰했습니다. "
        "새 세대에 규칙과 작품을 전하면 처음부터 수위를 더 잘 맞힐 수 있을까요?",
        "",
    ]
    if early["eligible"]:
        lines.append(
            f"첫 24턴에 규칙과 작품을 물려받은 쪽이 더 잘 맞힌 세대는 {early['wins']:,}개입니다. "
            f"두 쪽의 적중률이 같은 세대는 {early['ties']:,}개, 물려받은 쪽이 낮은 세대는 {early['losses']:,}개입니다. "
            f"세대별 차이의 평균은 **{_pp(early['mean_gap_pp'])}**입니다."
        )
    elif not report["paired"]:
        lines.append(
            "이번에는 규칙과 작품을 물려받는 세계만 실행했습니다. 초기화한 세계와의 차이는 계산할 수 없습니다."
        )
    elif generations == 1:
        lines.append(
            "첫 세대에는 앞 세대가 없습니다. 계승 효과를 비교하려면 두 세대 이상의 기록이 필요합니다."
        )
    else:
        lines.append(
            "첫 24턴에 양쪽 모두 채점한 예측이 있는 후속 세대가 없어 초반 차이를 계산할 수 없습니다."
        )

    lines.extend(
        [
            "",
            "## 다음 세대의 수위 예측",
            "",
            "첫 세대는 비교에서 뺐습니다. 수위 예측은 다음 관측이 있을 때만 채점합니다. "
            "괄호는 맞힌 건수와 채점한 건수이며 ‘—’는 계산할 자료가 없다는 뜻입니다.",
            "",
        ]
    )
    if report["paired"]:
        lines.extend(
            [
                "같은 세대에서는 두 세계가 같은 환경과 기호 체계로 시작합니다. **계승**은 앞 세대의 규칙과 작품을 받고, "
                "**초기화**는 이를 받지 않습니다. 양쪽 모두 예측을 채점한 세대만 비교합니다.",
                "",
                "| 기간 | 비교한 세대 | 계승 적중률 | 초기화 적중률 | 세대별 평균 차이 | 높음 / 같음 / 낮음 |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        intervals = []
        for name, label in (("early", "첫 24턴"), ("overall", "전체 턴")):
            stats = report["transfer"][name]
            counts = (
                f"{stats['wins']:,} / {stats['ties']:,} / {stats['losses']:,}" if stats["eligible"] else "—"
            )
            size = f"{stats['eligible']:,}/{stats['pairs']:,}" if stats["pairs"] else "—"
            lines.append(
                f"| {label} | {size} | {_sample_text(stats['inherit'])} | "
                f"{_sample_text(stats['reset'])} | {_pp(stats['mean_gap_pp'])} | {counts} |"
            )
            if stats["eligible"]:
                intervals.append(f"{label} {_pp(stats['min_gap_pp'])} ~ {_pp(stats['max_gap_pp'])}")
        lines.extend(
            [
                "",
                "적중률은 모든 예측을 합쳐 계산했습니다. 평균 차이는 세대마다 계승 적중률에서 초기화 적중률을 뺀 뒤 "
                "각 세대에 같은 비중을 두고 평균했습니다. 50%에서 51%가 되면 +1%p입니다.",
            ]
        )
        if intervals:
            lines.extend(["", "세대별 차이의 최솟값과 최댓값은 " + ", ".join(intervals) + "입니다."])
    else:
        sample = culture["descendants"]
        lines.extend(
            [
                "| 기간 | 계승 적중률 |",
                "| --- | ---: |",
                f"| 첫 24턴 | {_sample_text(sample['early'])} |",
                f"| 전체 턴 | {_sample_text(sample['overall'])} |",
            ]
        )

    lines.extend(
        [
            "",
            "## 같은 순간에 규칙을 쓰지 않았다면",
            "",
            "같은 AI가 같은 순간에 내놓은 두 예측을 비교했습니다. 하나는 채택한 규칙을 적용한 예측이고, 다른 하나는 적용 직전의 예측입니다. "
            "첫 세대도 포함하며, 두 예측이 함께 남은 경우만 차이에 반영합니다.",
            "",
            "| 세계 | 규칙을 쓴 예측 | 비교 가능한 예측 | 규칙 적용 | 적용 직전 | 적중률 차이 |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for mode, values in modes.items():
        paired = values["rule_comparison"]
        n = paired["used"]
        lines.append(
            f"| {_MODES[mode]} | {values['used']:,} | {n:,} | {_percent(paired['correct'], n)} | "
            f"{_percent(paired['without_rule_hits'], n)} | {_pp(paired['gap_pp'])} |"
        )
    lines.extend(
        [
            "",
            "## 어떤 규칙과 작품이 남았나요?",
            "",
            "아래는 계승 세계의 기록입니다. 같은 규칙이나 작품을 여러 세대가 이어받으면 전달한 횟수만큼 셉니다.",
            "",
            "서로 다른 계보의 두 AI가 각자 상상한 상황에서 기호의 뜻을 시험하고, 그 결과를 합치는 과정을 "
            "**공동 꿈**이라고 부릅니다. 여기서 나온 제안은 이후의 실제 수위로 검증합니다.",
            "",
            f"- 공동 꿈은 {culture['dreams']:,}건이었고, 강의 AI는 기호를 {culture['signals']:,}개 전달받았습니다.",
            f"- 규칙을 {culture['proposals']:,}번 제안해 {culture['accepted']:,}번 채택하고 "
            f"{culture['rejected']:,}번 기각했습니다. 규칙을 {culture['retired']:,}번 폐기했습니다.",
            f"- 앞 세대에서 규칙을 {culture['inherited']:,}번 이어받았습니다. "
            f"마지막 세대가 끝났을 때 유효한 규칙은 {culture['active']:,}개입니다.",
            f"- 작품을 {culture['inherited_works']:,}번 물려받았습니다. 새 작품 {culture['new_works']:,}개 중 "
            f"{culture['remixes']:,}개는 물려받은 작품을 직접 변형한 답가입니다.",
        ]
    )
    if culture["inherited_listeners"] is not None and culture["listener_pairs"] is not None:
        lines.append(
            f"- 물려받은 작품을 들은 AI는 세대별 합계 {culture['inherited_listeners']:,}개체입니다. "
            f"같은 청자가 같은 작품을 여러 번 들어도 한 번만 세면 {culture['listener_pairs']:,}건입니다."
        )
    lines.extend(["", "### 세대별 흐름", ""])
    if generations > len(report["timeline"]):
        lines.extend(["처음 네 세대와 마지막 네 세대를 표시합니다. 모든 세대는 CSV에 담았습니다.", ""])
    lines.extend(
        [
            "| 세대 | 물려받은 규칙 | 채택 | 폐기 | 남은 규칙 | 공동 꿈 | 새 작품 | 그중 이전 작품의 답가 |",
            "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for item in report["timeline"]:
        lines.append(
            "| "
            + " | ".join(
                f"{item[k]:,}"
                for k in (
                    "generation",
                    "inherited",
                    "accepted",
                    "retired",
                    "active",
                    "dreams",
                    "new_works",
                    "remixes",
                )
            )
            + " |"
        )

    examples = [d for d in report["discoveries"] if d["condition"] == "inherit"][:6]
    if examples:
        lines.extend(
            [
                "",
                "### 기호를 해석한 사례",
                "",
                "각 줄은 두 기호를 어떻게 읽으면 다음 턴의 수위를 맞힐 수 있을지에 대한 제안입니다. "
                "같은 뿌리에서 갈라진 AI는 한 계보로 셉니다. 먼저 기록된 사례를 최대 여섯 건 표시합니다.",
                "",
                "| 세대 | 낮은 수위 | 높은 수위 | 뒷받침한 사례 / 확인한 사례 | 계보 수 | 판정 |",
                "| ---: | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for item in examples:
            low, high = item["word"][::-1] if item["meaning"] else item["word"]
            lines.append(
                f"| {item['generation']:,} | `{low}` | `{high}` | {item['support']:,}/{item['trials']:,} | "
                f"{item['roots']:,} | {_STATES.get(item['state'], '기타')} |"
            )
    if culture["motifs"]:
        lines.extend(
            [
                "",
                "### 작품에 남은 세 기호",
                "",
                "세대마다 다음 세대에 전할 작품에서 자주 이어진 기호 세 개를 최대 다섯 가지 뽑았습니다. "
                "괄호는 해당 기호가 목록에 든 세대 수입니다.",
                "",
                " · ".join(f"`{m['word']}` ({m['generations']:,}세대)" for m in culture["motifs"]),
            ]
        )
    lines.extend(
        [
            "",
            "## 해석할 때 주의할 점",
            "",
            "계승 세계에서 앞 세대의 선택은 다음 세대에 영향을 줍니다. 각 세대를 서로 독립적인 실험으로 볼 수 없습니다. "
            "관측한 차이만으로 다음 세대의 결과를 보장할 수는 없습니다.",
            "",
            "규칙과 작품을 함께 물려주므로 두 요소의 효과를 따로 구별하기 어렵습니다. "
            "같은 순간의 두 예측을 대조해도, 규칙을 쓰지 않았다면 이후에 어떤 행동을 했을지는 알 수 없습니다.",
            "",
            "[세대별 공개 기록](generations.csv) · [문명 전체 요약](civilization.json)",
        ]
    )
    return "\n".join(lines) + "\n"
