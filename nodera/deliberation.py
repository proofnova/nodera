"""A counterfactual hearing. A recommendation can never change the active charter."""

from fractions import Fraction

from . import basin


def _outcome(rows, override=None, *, protected=False):
    # Designs and weather do not depend on stock or sharing. Replay only the part
    # affected by a charter, carrying stores forward along each alternative path.
    arm = "protected" if protected else "commons"
    stock = [v["opening"] for v in rows[0][arm]["villages"]]
    losses = [0] * len(stock)
    worst = Fraction(1)
    transfers = 0
    for row in rows:
        towns = [dict(v, opening=stock[i]) for i, v in enumerate(row[arm]["villages"])]
        rules = row["rules"] if override is None else override
        if protected:
            rules = dict(rules, reserve=basin.CAPACITY)
        moves = basin._allocate(towns, rules, row["generation"], True)
        basin.audit(dict(villages=towns, transfers=moves), rules)
        for i, v in enumerate(towns):
            losses[i] += v["need"] - v["served"]
            worst = min(worst, Fraction(v["served"], v["need"]))
            stock[i] = v["stored"]
            transfers += v["sent"]
    return dict(
        unmet=sum(losses),
        worst=100 * worst.numerator // worst.denominator,
        lowest_ratio=[worst.numerator, worst.denominator],
        by_village=losses,
        sent=transfers,
        closing=stock,
    )


def _ratio(result):
    return Fraction(*result["lowest_ratio"])


def evaluate(report, path=None):
    """Operate on the most recent uninterrupted charter period of a verified report."""
    change = report["config"]["charters"][-1]
    rules = change["rules"]
    rows = report["timeline"][change["generation"] - 1 :]
    protected = "protection" in report["config"]
    mode = "human" if path is not None else "proposal"
    if path is not None:
        proposed = basin.charter(path, report["config"]["villages"])
        training = 0
    elif protected:
        # Under overflow-only sharing a lower reserve field cannot change any transfer.
        training, proposed, mode = 0, rules, "fixed_protection"
    else:
        if len(rows) < 4:
            raise ValueError("at least four generations under the current charter are needed for a proposal")
        training = len(rows) // 2

        # Search only among higher or equal reserves. Consent, priority and
        # minimum coverage are outside the authority of the proposal agents.
        def rank(reserve):
            score = _outcome(rows[:training], dict(rules, reserve=reserve))
            return (-_ratio(score), max(score["by_village"]), score["unmet"], reserve)

        selected = min(range(rules["reserve"], basin.CAPACITY + 1), key=rank)
        proposed = dict(rules, reserve=selected)
    # Start both policies at exactly the same observed test-period water levels.
    test = rows[training:]
    current = _outcome(test, protected=protected)
    alternate = _outcome(test, proposed, protected=protected)
    harmed = [
        i
        for i, (before, after) in enumerate(
            zip(current["by_village"], alternate["by_village"], strict=True), 1
        )
        if after > before
    ]
    improves = alternate["unmet"] < current["unmet"] or _ratio(alternate) > _ratio(current)
    no_decline = not harmed and _ratio(alternate) >= _ratio(current)
    return dict(
        mode=mode,
        protected=protected,
        training=training,
        start=test[0]["generation"],
        end=test[-1]["generation"],
        current_rules=rules,
        candidate_rules=proposed,
        current=current,
        candidate=alternate,
        worse_off=harmed,
        decision="consider" if improves and no_decline else "hold",
        applied=False,
    )


def describe(decision, language="ko"):
    before, after = decision["current"], decision["candidate"]
    en = language == "en"
    lines = []
    if decision["protected"]:
        lines.append(
            "Only overflow can be sent. The effective reserve is 24 regardless of the charter value."
            if en
            else "넘치는 물만 보냅니다. 헌장의 비축값과 관계없이 24단위를 우선 보호합니다."
        )
    if decision["mode"] == "fixed_protection":
        lines.append(
            "No reserve search. Pass --charter to compare other rule changes."
            if en
            else "비축량을 자동으로 바꾸지 않습니다. 다른 규칙은 --charter로 비교하세요."
        )
    elif decision["training"]:
        lines.append(
            f"Test generations {decision['start']}–{decision['end']}  ·  trained on {decision['training']} earlier generations"
            if en
            else f"검토 구간  {decision['start']}~{decision['end']}세대  ·  앞선 {decision['training']}세대로 후보 선택"
        )
    else:
        lines.append(
            f"Human proposal  ·  generations {decision['start']}–{decision['end']}"
            if en
            else f"사람이 제안한 규칙 비교  {decision['start']}~{decision['end']}세대"
        )
    for key, ko, label in (
        ("reserve", "비축 기준", "Reserve"),
        ("minimum", "우선 지원 기준(%)", "Coverage target (%)"),
        ("priority", "우선 지원 마을", "Priority village"),
        ("withhold", "제공 제외 마을", "Exempt donors"),
        ("sharing", "물 나눔", "Sharing"),
    ):
        a, b = decision["current_rules"][key], decision["candidate_rules"][key]
        if key == "reserve" or a != b:
            if key == "sharing":
                off, on = ("off", "on") if en else ("중단", "허용")
                a, b = on if a else off, on if b else off
            lines.append(f"{label if en else ko}  {a} → {b}")
    lines.extend(
        [
            f"{'Cumulative shortage' if en else '누적 부족량'}  {before['unmet']} → {after['unmet']}",
            f"{'Lowest coverage' if en else '가장 낮은 충족률'}  {float(_ratio(before)):.2%} → {float(_ratio(after)):.2%}",
            "Shortage by village" if en else "마을별 누적 부족량",
        ]
    )
    for v, (a, b) in enumerate(zip(before["by_village"], after["by_village"], strict=True), 1):
        loss = ("  ↑ worse" if en else "  ↑ 악화") if b > a else ""
        lines.append(f"  {v:2d}    {a} → {b}{loss}")
    if en:
        result = "Consider human review." if decision["decision"] == "consider" else "Hold the change."
        lines.append(f"{result} The charter and history are unchanged.")
    else:
        result = "사람의 검토를 제안합니다." if decision["decision"] == "consider" else "변경을 보류합니다."
        lines.append(f"{result} 실제 규칙과 저장 기록은 바뀌지 않았습니다.")
    return "\n".join(lines)
