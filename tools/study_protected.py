"""Evaluate overflow-only water sharing on paired seeds without persisting private runs."""

import argparse
import csv
import sys
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import basin, protection, water_audit

FIRST, COUNT = 10001, 128
VILLAGES, GENERATIONS, TRIALS, DROUGHT = 6, 12, 24, 6
ARMS = {"local": "이전 없음", "commons": "일반 나눔", "protected": "넘치는 물만"}
PAIRS = (("protected", "local"), ("protected", "commons"), ("commons", "local"))
QUANTITIES = ("need", "served", "sent", "spill", "closing", "drought_served")
FIELDS = (
    "seed",
    "arm",
    *QUANTITIES,
    "worst_num",
    "worst_den",
    "stock_differences",
    *(
        f"{unit}_{sign}_{base}"
        for base in ("local", "commons")
        for unit in ("observations", "villages")
        for sign in ("above", "below")
    ),
)


def _charter():
    return dict(reserve=8, minimum=60, priority=0, withhold=[], sharing=True)


def _config(seed):
    return dict(
        seed=seed,
        protection="overflow-v1",
        villages=VILLAGES,
        trials=TRIALS,
        drought_at=DROUGHT,
        heritage=None,
        charters=[dict(generation=1, rules=_charter())],
    )


def _check(ok, message="incomplete or mismatched simulation"):
    if not ok:
        raise ValueError(message)


def _summarize(rows):
    """Check the paired counterfactual in every village before reducing a seed to three rows."""
    _check(len(rows) == GENERATIONS)
    counts = {arm: Counter() for arm in ARMS}
    supplied = {arm: [0] * VILLAGES for arm in ARMS}
    closing = {arm: [0] * VILLAGES for arm in ARMS}
    worst = dict.fromkeys(ARMS, Fraction(1))
    for g, row in enumerate(rows, 1):
        _check(row["generation"] == g and row["drought"] is (DROUGHT <= g < DROUGHT + 2))
        _check(row["rules"] == _charter(), "the charter changed during the study")
        _check(all(len(row[arm]["villages"]) == VILLAGES for arm in ARMS))
        for arm, summary in counts.items():
            part = row[arm]
            towns = part["villages"]
            for i, town in enumerate(towns):
                local = row["local"]["villages"][i]
                _check(town["id"] == i + 1 and town["opening"] == closing[arm][i])
                _check(all(town[k] == local[k] for k in ("rain", "need", "design", "captured")))
                if arm == "protected":
                    _check(
                        town["served"] >= local["served"]
                        and town["stored"] == local["stored"]
                        and town["sent"] <= local["spill"]
                        and town["spill"] + town["sent"] == local["spill"]
                        and town["served"] == local["served"] + town["received"],
                        f"overflow protection failed in generation {g}, village {i + 1}",
                    )
                for base in ("local", "commons"):
                    ref = row[base]["villages"][i]["served"]
                    summary[f"observations_above_{base}"] += town["served"] > ref
                    summary[f"observations_below_{base}"] += town["served"] < ref
                summary["stock_differences"] += town["stored"] != local["stored"]
                closing[arm][i] = town["stored"]
                supplied[arm][i] += town["served"]
                worst[arm] = min(worst[arm], Fraction(town["served"], town["need"]))
                for key in ("need", "served", "sent", "spill"):
                    summary[key] += town[key]
                if row["drought"]:
                    summary["drought_served"] += town["served"]
            water_audit.check(
                part, row["rules"], g, allow_transfers=arm != "local", protected=arm == "protected"
            )
            _check(all(sum(t[k] for t in towns) == part[k] for k in ("need", "served", "sent")))
            _check(part["unmet"] == part["need"] - part["served"])
    for arm, summary in counts.items():
        summary["closing"] = sum(closing[arm])
        summary["worst_num"], summary["worst_den"] = worst[arm].as_integer_ratio()
        for base in ("local", "commons"):
            pairs = list(zip(supplied[arm], supplied[base], strict=True))
            summary[f"villages_above_{base}"] = sum(x > y for x, y in pairs)
            summary[f"villages_below_{base}"] = sum(x < y for x, y in pairs)
    return counts


def _run(seed):
    _check(basin.CAPACITY == 24, "study requires 24 units of storage per village")
    report = protection.simulate(_config(seed), GENERATIONS)
    try:
        _check(report["config"] == _config(seed) and report["generations"] == GENERATIONS)
        return _summarize(report["timeline"])
    except (KeyError, ValueError, TypeError, ZeroDivisionError) as error:
        raise ValueError(f"seed {seed}: {error}") from error


def _results(seeds, jobs):
    """Keep the queue bounded and publish in the same order at any parallelism."""
    if jobs == 1 or len(seeds) == 1:
        yield from map(_run, seeds)
        return
    sequence = iter(seeds)
    with ProcessPoolExecutor(max_workers=min(jobs, len(seeds))) as pool:
        pending = deque(pool.submit(_run, seed) for seed in islice(sequence, 2 * jobs))
        while pending:
            yield pending.popleft().result()
            if (seed := next(sequence, None)) is not None:
                pending.append(pool.submit(_run, seed))


def _record(totals, pairs, result):
    worst = {}
    for arm, summary in result.items():
        totals[arm].update(summary)
        worst[arm] = Fraction(summary["worst_num"], summary["worst_den"])
        totals[arm]["worst"] += worst[arm]
    for a, b in PAIRS:
        item = pairs[a, b]
        item["affected"] += result[a][f"villages_below_{b}"] > 0
        for key, gap in (
            ("served", result[a]["served"] - result[b]["served"]),
            ("worst", worst[a] - worst[b]),
        ):
            item[key] += gap
            sign = "higher" if gap > 0 else "lower" if gap < 0 else "equal"
            item[f"{key}_{sign}"] += 1
            item[f"{key}_min"] = min(gap, item.get(f"{key}_min", gap))
            item[f"{key}_max"] = max(gap, item.get(f"{key}_max", gap))


def _markdown(seeds, totals, pairs):
    n = len(seeds)
    towns = n * VILLAGES
    obs = towns * GENERATIONS
    protected = totals["protected"]
    gain = pairs["protected", "local"]["served"]
    ordinary = pairs["protected", "commons"]
    gap = ordinary["served"]
    yield "# 넘치는 물만 나누면 다음 세대의 몫을 지킬 수 있을까?"
    yield ""
    yield (
        f"물 이전이 없는 조건과 비교한 **{obs:,}건**의 마을별·세대별 관측에서 "
        f"공급량이 줄어든 경우는 **{protected['observations_below_local']:,}건**, "
        f"기말 비축량이 달라진 경우는 **{protected['stock_differences']:,}건**이었다. "
        f"더 받은 경우는 {protected['observations_above_local']:,}건이었다."
    )
    yield ""
    yield (
        f"넘치는 물만 나눴을 때 12세대 총공급량의 시드당 평균 차이는 이전 없음 대비 **{gain / n:+,.2f}단위**, "
        f"일반 나눔 대비 **{gap / n:+,.2f}단위**였다. "
        f"일반 나눔과 비교하면 총공급량이 줄어든 시드는 {ordinary['served_lower']:,}개였고, "
        f"최저 충족률이 낮아진 시드는 {ordinary['worst_lower']:,}개였다."
    )
    yield ""
    yield "## 세 조건과 비교 방법"
    yield ""
    yield (
        f"시드 {seeds.start:,}부터 {seeds.stop - 1:,}까지 {n:,}개를 사용했다. "
        f"시드마다 {VILLAGES}개 마을을 {GENERATIONS}세대 동안 관찰했다. "
        f"마을당 세대별 설계 시도는 최대 {TRIALS}회이고 외부 설계를 가져오지 않았다. "
        "같은 시드에서 마을 번호와 세대가 같은 관측끼리 강우량·수요·설계·집수량이 일치하는지 확인했다."
    )
    if seeds.start == FIRST and n == COUNT:
        yield ""
        yield (
            "앞선 탐색에 사용한 시드 1~64와 겹치지 않도록 이번 비교 구간을 미리 정했다. "
            "검증 단위는 시드다. 같은 시드 안의 마을과 세대는 물과 비축량을 통해 서로 연결된다."
        )
    yield ""
    yield "- **이전 없음**에서는 마을이 제 수요를 충족한 뒤 최대 24단위를 저장하고 나머지를 흘려보낸다."
    yield "- **일반 나눔**에서는 제 수요와 비축 기준 8단위를 확보한 뒤 남는 물을 부족한 마을에 보낼 수 있다."
    yield "- **넘치는 물만**에서는 제 수요와 저장 공간 24단위를 모두 채운 뒤 흘려보낼 물만 보낼 수 있다."
    yield ""
    yield (
        "두 나눔 조건은 수요 충족률 60% 미만인 마을부터 돕는다. 지정된 우선 마을과 제공 제외 마을은 없다. "
        "보낸 물은 받는 마을의 부족분에만 쓰인다. 받을 곳이 부족하면 일부 물은 그대로 흘러간다."
    )
    yield ""
    yield "## 시드당 평균"
    yield ""
    yield "| 조건 | 총수요 | 총공급 | 부족 | 이전 | 흘려보낸 물 | 마지막 비축 | 최저 충족률 | 가뭄 중 공급 |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    for arm, label in ARMS.items():
        m = totals[arm]
        yield (
            f"| {label} | {m['need'] / n:,.2f} | {m['served'] / n:,.2f} | {(m['need'] - m['served']) / n:,.2f} "
            f"| {m['sent'] / n:,.2f} | {m['spill'] / n:,.2f} | {m['closing'] / n:,.2f} "
            f"| {float(m['worst'] * 100 / n):.2f}% | {m['drought_served'] / n:,.2f} |"
        )
    yield ""
    yield (
        "공급은 수요에 실제로 쓴 물이고 이전은 마을 사이에 오간 물이다. 이전량은 공급량에 다시 더하지 않는다. "
        "마지막 비축은 12세대 말 잔량의 합이다. 가뭄은 6~7세대에 발생한다. 최저 충족률은 시드마다 "
        "72개 관측의 공급량을 각각 수요로 나눠 가장 작은 비율을 고른 뒤 시드 간 평균을 냈다. 표에 표시할 때만 반올림했다."
    )
    yield ""
    yield "## 시드별 차이의 방향과 범위"
    yield ""
    yield (
        "첫 조건에서 둘째 조건의 값을 뺐다. 총공급 차이의 단위는 모형의 물 한 단위이며, "
        "최저 충족률 차이는 퍼센트포인트다. 범위는 관측한 최소와 최대다."
    )
    yield ""
    yield "| 비교 | 지표 | 평균 차이 | 관측 범위 | 높음 | 같음 | 낮음 |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: |"
    for a, b in PAIRS:
        p = pairs[a, b]
        for key, label, scale in (("served", "총공급", 1), ("worst", "최저 충족률", 100)):
            yield (
                f"| {ARMS[a]} − {ARMS[b]} | {label} | {float(p[key] * scale / n):+,.2f} "
                f"| {float(p[key + '_min'] * scale):+,.2f} ~ {float(p[key + '_max'] * scale):+,.2f} "
                f"| {p[key + '_higher']:,} | {p[key + '_equal']:,} | {p[key + '_lower']:,} |"
            )
    yield ""
    yield "## 같은 마을의 공급량은 어떻게 달라졌나"
    yield ""
    yield (
        f"한 세대씩 비교한 {obs:,}건과 마을별로 12세대 공급량을 더해 비교한 {towns:,}건을 구분했다. "
        "마지막 열은 누적 공급량이 감소한 마을이 하나라도 있는 시드 수다."
    )
    yield ""
    yield "| 비교 | 세대별 증가 | 동일 | 감소 | 누적 증가 | 동일 | 감소 | 감소 마을이 있는 시드 |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    for a, b in PAIRS:
        m = totals[a]
        each, less = m[f"observations_above_{b}"], m[f"observations_below_{b}"]
        more, fewer = m[f"villages_above_{b}"], m[f"villages_below_{b}"]
        yield (
            f"| {ARMS[a]} − {ARMS[b]} | {each:,} | {obs - each - less:,} | {less:,} "
            f"| {more:,} | {towns - more - fewer:,} | {fewer:,} | {pairs[a, b]['affected']:,} / {n:,} |"
        )
    yield ""
    yield "## 보장 범위와 재현"
    yield ""
    yield (
        "두 조건이 같은 비축량으로 시작한다고 하자. 넘치는 물만 나누면 보내는 쪽은 저장 한도를 넘는 물만 내주고 받는 쪽은 당장 부족한 만큼만 쓴다. "
        "따라서 이전이 없는 경우와 기말 비축량이 같고 다음 세대도 같은 양으로 시작한다. "
        "이 관계는 수요와 집수량이 정책에 따라 달라지지 않는다는 전제에 의존한다. "
        "일반 나눔과 비교할 때는 이 보장이 적용되지 않는다."
    )
    yield ""
    yield (
        "검증 도구는 세 조건의 장부를 독립적으로 다시 계산한다. 넘치는 물만 나눴는데도 이전이 없을 때보다 공급이 줄거나 "
        "기말 비축량이 달라지면 발행을 중단한다. 실패한 시드를 제외하고 평균을 내는 절차는 없다."
    )
    yield ""
    yield (
        "실제 지역의 관측 자료나 개인별 복지는 다루지 않았다. 수송 손실, 배관 비용, "
        "하류 생태계가 넘친 물에 의존하는 정도도 계산하지 않는다. 이 모형의 결과만으로 "
        "현실의 물을 누구에게 얼마나 배분할지 결정할 수 없다."
    )
    yield ""
    yield "저장소 루트에서 새 출력 경로로 실행한다."
    yield ""
    yield "```sh"
    yield f"python3 tools/study_protected.py --first-seed {seeds.start} --seeds {n} --jobs 4 --out runs/protected-study"
    yield "```"
    yield ""
    yield (
        "[시드별 집계표](protected.csv)는 한 시드에 `local`, `commons`, `protected` 순으로 세 행을 둔다. "
        "`worst_num`과 `worst_den`은 최저 충족률의 기약분수 분자와 분모다. "
        "`stock_differences`는 이전 없음과 기말 비축량이 다른 관측 수다. "
        "`observations`는 마을·세대별, `villages`는 마을별 누적 비교다. "
        "`above`와 `below`는 열 이름 끝에 적힌 조건보다 각각 더 받은 횟수와 덜 받은 횟수다."
    )


def study(first, count, jobs, out):
    if not 1 <= first <= first + count - 1 < 2**53 or not 1 <= jobs <= 32:
        raise ValueError("expected positive seed range below 2^53 and 1..32 workers")
    seeds = range(first, first + count)
    out.mkdir(parents=True, exist_ok=False)
    totals = {arm: Counter() for arm in ARMS}
    pairs = {pair: Counter() for pair in PAIRS}
    with TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        with (stage / "protected.csv").open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            for seed, result in zip(seeds, _results(seeds, jobs), strict=True):
                _check(result.keys() == ARMS.keys())
                _record(totals, pairs, result)
                for arm in ARMS:
                    _check(result[arm].keys() == set(FIELDS[2:]))
                    writer.writerow(dict(seed=seed, arm=arm, **result[arm]))
        (stage / "study.md").write_text("\n".join(_markdown(seeds, totals, pairs)) + "\n", encoding="utf-8")
        for name in ("protected.csv", "study.md"):
            (stage / name).replace(out / name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-seed", type=int, default=FIRST)
    parser.add_argument("--seeds", type=int, default=COUNT)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        study(args.first_seed, args.seeds, args.jobs, args.out)
    except (ValueError, RuntimeError, OSError) as error:
        print(f"Study failed: {error}", file=sys.stderr)
        return 1
    print(args.out / "study.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
