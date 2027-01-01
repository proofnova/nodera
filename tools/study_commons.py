"""Compare the four rainwater policies on matched seeds. Only aggregate counts leave each worker."""

import argparse
import csv
import sys
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import basin, commons

VILLAGES, GENERATIONS, TRIALS, DROUGHT = 6, 12, 24, 6
LABELS = {"commons": "공동", "local": "물 이전 없음", "independent": "자체 설계 계승", "fresh": "설계 초기화"}
COUNTS = ("need", "served", "unmet", "worst", "sent", "learned", "reused")
DRY_COUNTS = ("need", "served", "worst", "sent")
FIELDS = (
    "seed",
    "arm",
    *COUNTS,
    *("drought_" + field for field in DRY_COUNTS),
    "commons_gain",
    "villages_worse",
)


def _check(ok):
    if not ok:
        raise ValueError("incomplete or inconsistent commons simulation")


def _summarize(timeline):
    """Pair each village with itself over all generations before counting losses."""
    _check(len(timeline) == GENERATIONS)
    totals = {arm: Counter() for arm in LABELS}
    supplied = {arm: [0] * VILLAGES for arm in LABELS}
    for g, row in enumerate(timeline, 1):
        _check(row["generation"] == g and row["drought"] is (DROUGHT <= g < DROUGHT + 2))
        reference = row["commons"]["villages"]
        for arm, total in totals.items():
            part = row[arm]
            towns = part["villages"]
            _check(len(towns) == VILLAGES)
            for i, town in enumerate(towns):
                _check(town["id"] == i + 1)
                _check(all(town[k] == reference[i][k] for k in ("need", "rain")))
                if arm == "local":
                    _check(all(town[k] == reference[i][k] for k in ("design", "captured")))
                supplied[arm][i] += town["served"]
            _check(part["served"] == sum(t["served"] for t in towns))
            _check(part["need"] == sum(t["need"] for t in towns) == part["unmet"] + part["served"])
            _check(part["worst"] == min(100 * t["served"] // t["need"] for t in towns))
            _check(arm != "local" or part["sent"] == 0)
            _check(arm in ("commons", "local") or part["reused"] == 0)
            for key in COUNTS:
                value = part[key]
                _check(type(value) is int and value >= 0)
                total[key] = min(total.get(key, 100), value) if key == "worst" else total[key] + value
                if row["drought"] and key in DRY_COUNTS:
                    name = "drought_" + key
                    total[name] = min(total.get(name, 100), value) if key == "worst" else total[name] + value

    for arm, total in totals.items():
        total["commons_gain"] = totals["commons"]["served"] - total["served"]
        total["villages_worse"] = sum(a < b for a, b in zip(supplied["commons"], supplied[arm], strict=True))
    return totals


def _run(seed):
    config = dict(
        seed=seed,
        villages=VILLAGES,
        trials=TRIALS,
        drought_at=DROUGHT,
        heritage=None,
        charters=[dict(generation=1, rules=basin.charter(None, VILLAGES))],
    )
    report = commons.simulate(config, GENERATIONS)
    _check(
        report["schema_version"] == 1 and report["config"] == config and report["generations"] == GENERATIONS
    )
    return _summarize(report["timeline"])


def _results(seeds, jobs):
    """Return results in seed order while keeping at most two jobs per worker outstanding."""
    sequence = iter(range(1, seeds + 1))
    if jobs == 1 or seeds == 1:
        yield from map(_run, sequence)
        return
    with ProcessPoolExecutor(max_workers=min(seeds, jobs)) as pool:
        pending = deque(pool.submit(_run, s) for s in islice(sequence, 2 * jobs))
        while pending:
            yield pending.popleft().result()
            if (seed := next(sequence, None)) is not None:
                pending.append(pool.submit(_run, seed))


def _markdown(seeds, totals):
    local = totals["local"]
    yield "# 물과 설계를 함께 쓰면 모든 마을이 더 많이 받을까?"
    yield ""
    yield (
        f"시드 {seeds:,}개 중 공동 조건의 총공급량이 물을 옮기지 않은 조건보다 많았던 경우는 "
        f"**{local['wins']:,}개**다. 반면 같은 비교에서 누적 공급량이 줄어든 마을이 하나라도 있었던 "
        f"경우는 **{local['affected']:,}개**다. 전체 공급량과 각 마을의 몫은 따로 살펴야 한다."
    )
    yield ""
    yield (
        f"시드 1부터 {seeds:,}까지 같은 시드의 네 조건에 같은 강우와 수요를 적용했다. "
        f"각각 {VILLAGES}개 마을이 {GENERATIONS}세대를 보내며 세대마다 마을당 설계 후보를 "
        f"최대 {TRIALS}회 시험했다. 외부 설계는 가져오지 않았다."
    )
    yield ""
    yield "- **공동**은 마을들이 앞 세대의 설계를 공유하고 잉여 물을 나눈다."
    yield "- **물 이전 없음**은 공동과 같은 설계로 같은 양을 모으고 각 마을이 자기 물만 쓴다."
    yield "- **자체 설계 계승**은 자기 마을이 만든 설계만 이어받고 잉여 물은 나눈다."
    yield "- **설계 초기화**는 매 세대 기본 도구부터 시작하고 잉여 물은 나눈다. 각 마을의 비축수는 이어진다."
    yield ""
    yield (
        "물을 나눌 때는 자기 마을의 수요와 비축분 8단위를 먼저 보호한다. 나머지 물로 수요 충족률 "
        "60% 미만인 마을을 먼저 돕는다. 별도 우선 마을과 제공 제외 마을은 지정하지 않았다. "
        "비축량은 마을마다 최대 24단위다."
    )
    yield ""
    yield "## 12세대 동안 쓴 물과 이어받은 설계"
    yield ""
    yield (
        "각 시드에서 합산한 뒤 시드별로 같은 비중을 두어 평균했다. 물의 단위는 모형에서 정한 값이다. "
        "공급량은 실제 수요에 쓰인 양이고 이전량은 다른 마을로 보낸 양을 한 번씩 센 값이다. "
        "두 값을 더하면 일부 물이 중복된다."
    )
    yield ""
    yield "| 조건 | 수요 | 공급 | 부족 | 최저 충족률 | 이전량 | 새 설계 채택 | 타 마을 설계 활용 |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    for arm, label in LABELS.items():
        m = totals[arm]
        yield (
            f"| {label} | {m['need'] / seeds:,.2f} | {m['served'] / seeds:,.2f} | {m['unmet'] / seeds:,.2f} "
            f"| {m['worst'] / seeds:.2f}% | {m['sent'] / seeds:,.2f} | {m['learned'] / seeds:.2f} "
            f"| {m['reused'] / seeds:.2f} |"
        )
    yield ""
    yield (
        "최저 충족률은 마을별·세대별 공급량을 해당 수요로 나눈 백분율에서 소수점을 버리고 "
        "시드 안에서 가장 낮은 값 하나를 고른 뒤 평균했다. 새 설계 채택과 타 마을 설계 활용은 "
        "각각 마을당 세대별로 한 번까지 센다. 다른 마을의 설계를 그대로 쓰거나 새 설계의 직접 재료로 "
        "쓰면 활용으로 센다. 두 항목은 겹칠 수 있고 초기화 후 같은 설계를 다시 발견할 수도 있다."
    )
    yield ""
    yield "## 같은 시드에서 누가 더 받았나"
    yield ""
    yield (
        "각 차이는 공동 조건에서 비교 조건의 값을 뺀 결과다. 많음·같음·적음은 총공급량 기준 시드 수다. "
        "마을별로는 같은 시드와 마을 번호를 대응시켜 12세대 누적 공급량을 비교했다."
    )
    yield ""
    yield "| 비교 조건 | 평균 공급 차이 | 많음 | 같음 | 적음 | 감소한 마을이 있는 시드 | 감소한 마을 합계 |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    for arm in ("local", "independent", "fresh"):
        m = totals[arm]
        yield (
            f"| {LABELS[arm]} | {m['commons_gain'] / seeds:+,.2f} | {m['wins']:,} | {m['ties']:,} "
            f"| {m['losses']:,} | {m['affected']:,} | {m['villages_worse']:,} / {VILLAGES * seeds:,} |"
        )
    yield ""
    own = totals["independent"]
    if own["losses"]:
        yield (
            f"예를 들어 시드 {own['example_seed']}에서는 공동 조건이 자체 설계 계승보다 "
            f"총 {own['example_loss']}단위 적게 공급했다. 같은 시드의 {own['example_towns']}개 마을이 "
            "공동 조건에서 더 적게 받았다."
        )
        yield ""
    yield (
        "당장 필요한 양을 보장해도 잉여를 내보내면 이후에 쓸 비축량이 달라질 수 있다. "
        "물 이전을 끈 비교에서는 설계와 집수량이 같으므로 분배와 이후 비축의 효과를 함께 본다. "
        "나머지 두 비교에서는 설계가 달라지면서 집수량과 이전량도 달라질 수 있다."
    )
    yield ""
    yield "## 가뭄이 든 6~7세대"
    yield ""
    yield "이 두 세대에 한해 합계와 최저 충족률을 다시 구한 뒤 시드별로 평균했다. 앞선 세대의 비축수가 영향을 준다."
    yield ""
    yield "| 조건 | 수요 | 공급 | 부족 | 최저 충족률 | 이전량 | 공동과의 공급 차이 |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    for arm, label in LABELS.items():
        m = totals[arm]
        gap = totals["commons"]["drought_served"] - m["drought_served"]
        yield (
            f"| {label} | {m['drought_need'] / seeds:,.2f} | {m['drought_served'] / seeds:,.2f} "
            f"| {(m['drought_need'] - m['drought_served']) / seeds:,.2f} | {m['drought_worst'] / seeds:.2f}% "
            f"| {m['drought_sent'] / seeds:,.2f} | {gap / seeds:+,.2f} |"
        )
    yield ""
    yield "## 해석과 재현"
    yield ""
    yield (
        "이 결과는 특정 강우 모형과 규약에서 나온 기술 통계다. 같은 계절의 기본 배치와 후보 배치를 "
        "모두 계산해 개선된 배치만 쓸 수 있다. 실제 수로의 운송 손실, 건설비, 마을 내부의 분배, "
        "주민의 동의 절차는 다루지 않는다. 실제 지역의 정책 효과나 보편적인 협력의 우위를 입증하지 않는다."
    )
    yield ""
    yield "저장소 루트에서 다음 명령을 새 출력 경로로 실행한다. 작업자 수를 바꿔도 시드 순서는 같다."
    yield ""
    yield "```sh"
    yield f"python3 tools/study_commons.py --seeds {seeds} --jobs 4 --out runs/commons-study"
    yield "```"
    yield ""
    yield (
        "[시드별 집계표](commons-study.csv)의 각 행은 한 시드의 한 조건이다. "
        "조건은 표 순서대로 `commons`, `local`, `independent`, `fresh`다. "
        "`worst`는 기간 중 최저 충족률, `drought_`로 시작하는 열은 가뭄 기간의 값이다. "
        "`commons_gain`은 공동에서 해당 조건을 뺀 누적 공급량 차이이고 "
        "`villages_worse`는 공동에서 누적 공급량이 줄어든 마을 수다."
    )


def study(seeds, jobs, out):
    if not 1 <= seeds < 2**53 or not 1 <= jobs <= 32:
        raise ValueError("expected 1..2^53-1 seeds and 1..32 jobs")
    out.mkdir(parents=True, exist_ok=False)
    totals = {arm: Counter() for arm in LABELS}
    with TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        with (stage / "commons-study.csv").open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            for seed, results in zip(range(1, seeds + 1), _results(seeds, jobs), strict=True):
                _check(results.keys() == LABELS.keys())
                for arm, total in totals.items():
                    values = results[arm]
                    _check(values.keys() == set(FIELDS[2:]))
                    writer.writerow(dict(seed=seed, arm=arm, **values))
                    total.update(values)
                    gap = values["commons_gain"]
                    total["wins" if gap > 0 else "losses" if gap < 0 else "ties"] += 1
                    total["affected"] += int(values["villages_worse"] > 0)
                    if gap < 0 and not total["example_seed"]:
                        total.update(
                            example_seed=seed, example_loss=-gap, example_towns=values["villages_worse"]
                        )
        (stage / "study.md").write_text("\n".join(_markdown(seeds, totals)) + "\n", encoding="utf-8")
        for name in ("commons-study.csv", "study.md"):
            (stage / name).replace(out / name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=64)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        study(args.seeds, args.jobs, args.out)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Study failed: {error}", file=sys.stderr)
        return 1
    print(args.out / "study.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
