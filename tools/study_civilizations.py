"""Run paired civilizations with disjoint environmental seeds and compare founders."""

import argparse
import csv
import json
import math
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PERIODS = ("early", "overall")
COUNTS = ("accepted", "retired", "inherited", "new_works", "remixes")
MODES = ("inherit", "reset")
PAIR_FIELDS = (*COUNTS, "hits", "trials", "early_hits", "early_trials")


def founders(seeds, generations):
    """Each civilization consumes the interval [founder, founder + generations)."""
    stride = max(10_000, generations)
    return range(1, 1 + seeds * stride, stride)


def _run(args, seed):
    command = [
        sys.executable,
        "-m",
        "nodera",
        "civilization",
        "--seed",
        str(seed),
        "--generations",
        str(args.generations),
        "--agents",
        str(args.agents),
        "--turns",
        str(args.turns),
        "--store",
        args.store,
        "--out",
        str(args.out / "founders" / str(seed)),
    ]
    if args.shift_at is not None:
        command.extend(("--shift-at", str(args.shift_at)))
    env = os.environ.copy()
    env.pop("NODERA_SHARE_CONFIG", None)
    subprocess.run(
        command, cwd=ROOT, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env
    )


def _run_all(args):
    # Keep at most --jobs futures alive. Do not submit another batch after an error.
    seeds = iter(founders(args.seeds, args.generations))
    workers = min(args.seeds, args.jobs)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(_run, args, seed) for seed in islice(seeds, workers)}
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                future.result()
            pending.update(pool.submit(_run, args, seed) for seed in islice(seeds, len(done)))


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _count(value):
    _check(type(value) is int and value >= 0, "invalid count")
    return value


def _row(report, args, seed):
    _check(report["schema_version"] == 1 and report["paired"] is True, "expected a paired civilization")
    _check(
        _count(report["generations"]) == args.generations and _count(report["runs"]) == args.generations * 2,
        "incomplete generation pairs",
    )
    _check(_count(report["early_turns"]) == 24, "unexpected early prediction window")
    data = dict(
        founder_seed=seed,
        generations=args.generations,
        agents=args.agents,
        turns=args.turns,
        shift_at=args.shift_at,
    )
    for period in PERIODS:
        block = report["transfer"][period]
        n = _count(block["eligible"])
        _check(n <= _count(block["pairs"]) == args.generations - 1, "invalid descendant coverage")
        data[f"{period}_eligible"] = n
        gap = block["mean_gap_pp"]
        if n:
            _check(
                type(gap) in (int, float) and math.isfinite(gap) and -100 <= gap <= 100, "invalid paired gap"
            )
        else:
            _check(gap is None, "missing pairs must have a null gap")
        data[f"{period}_mean_gap_pp"] = gap
        for key in ("wins", "ties", "losses"):
            data[f"{period}_{key}"] = _count(block[key])
        _check(block["wins"] + block["ties"] + block["losses"] == n, "invalid pair outcomes")
    for mode in MODES:
        summary = report["conditions"][mode]
        _check(_count(summary["runs"]) == args.generations, "incomplete condition")
        for key in COUNTS:
            data[f"{mode}_{key}"] = _count(summary[key])
        _check(summary["remixes"] <= summary["new_works"], "remixes exceed all new works")
    return data


def _timeline(args):
    # Retain six descendants at either end and the intervention and recovery generations.
    shown = set(range(2, min(8, args.generations + 1)))
    shown.update(range(max(2, args.generations - 5), args.generations + 1))
    if args.shift_at is not None:
        shown.update((args.shift_at, min(args.shift_at + 1, args.generations)))
    return {generation: Counter() for generation in sorted(shown)}


def _tally(counts, period, gap):
    if gap is not None:
        counts[f"{period}_founders"] += 1
        counts[f"{period}_sum"] += gap
        outcome = "wins" if gap > 0 else "losses" if gap < 0 else "ties"
        counts[f"{period}_{outcome}"] += 1


def _mean(counts, period):
    n = counts[f"{period}_founders"]
    return counts[f"{period}_sum"] / n if n else None


def _generations(file, args, seed, report, timeline, audit):
    """Read chronicle's ordered pairs one at a time, including generations omitted from the table."""
    reader = csv.DictReader(file, strict=True)
    columns = reader.fieldnames or []
    _check(columns and len(columns) == len(set(columns)), "missing or duplicate CSV headers")
    totals, pairs = {mode: Counter() for mode in MODES}, Counter()
    fields = PAIR_FIELDS
    for generation in range(1, args.generations + 1):
        pair = []
        for mode in MODES:
            row = next(reader, None)
            _check(row and None not in row and None not in row.values(), "missing or malformed generation")
            _check(
                row["condition"] == mode
                and int(row["generation"]) == generation
                and int(row["seed"]) == seed + generation - 1
                and int(row["agents"]) == args.agents
                and 1 <= int(row["last_turn"]) <= args.turns,
                "unexpected generation, condition, seed or configuration",
            )
            data = {key: _count(int(row[key])) for key in fields}
            _check(
                data["early_hits"] <= data["early_trials"] <= data["trials"]
                and 0 <= data["hits"] - data["early_hits"] <= data["trials"] - data["early_trials"]
                and data["remixes"] <= data["new_works"],
                "invalid generation counts",
            )
            totals[mode].update(data)
            pair.append((row, data))
        (left, a), (right, b) = pair
        # Only checked numeric values cross into the public audit file.
        audit.writerow([seed, generation, seed + generation - 1, *a.values(), *b.values()])
        shown = timeline.get(generation)
        if shown is not None:
            shown["retired"] += a["retired"]
        for period, prefix in (("early", "early_"), ("overall", "")):
            hits, trials, key = prefix + "hits", prefix + "trials", prefix + "gap_pp"
            n, m = a[trials], b[trials]
            gap = 100 * (a[hits] * m - b[hits] * n) / (n * m) if generation > 1 and n and m else None
            _check(
                not right[key] and (float(left[key]) == gap if gap is not None else not left[key]),
                "inconsistent generation gap",
            )
            _tally(pairs, period, gap)
            if shown is not None:
                _tally(shown, period, gap)
    _check(next(reader, None) is None, "extra generation")
    for mode in MODES:
        for key in fields:
            _check(totals[mode][key] == report["conditions"][mode][key], "generation totals disagree")
    for period in PERIODS:
        block = report["transfer"][period]
        _check(
            _mean(pairs, period) == block["mean_gap_pp"]
            and all(pairs[f"{period}_{key}"] == block[key] for key in ("wins", "ties", "losses")),
            "generation pairs disagree",
        )


def _read(args, seed, timeline, audit):
    # Only public aggregates are needed. Never copy a discovery, event or free-text field.
    path = args.out / "founders" / str(seed)
    try:
        report = json.loads((path / "civilization.json").read_text(encoding="utf-8"))
        row = _row(report, args, seed)
        with (path / "generations.csv").open(encoding="utf-8", newline="") as file:
            _generations(file, args, seed, report, timeline, audit)
        return row
    except (KeyError, ValueError, TypeError, OverflowError, OSError, csv.Error) as error:
        raise ValueError(f"invalid result for founder {seed}: {error}") from error


def _pp(value):
    if value is None:
        return "—"
    return f"{value:+.2f}%p" if value == 0 or abs(value) >= 0.005 else f"{value:+.3g}%p"


def _add(totals, row):
    for mode in MODES:
        for key in COUNTS:
            totals[f"{mode}_{key}"] += row[f"{mode}_{key}"]
    for period in PERIODS:
        _tally(totals, period, row[f"{period}_mean_gap_pp"])
        totals[f"{period}_pairs"] += row[f"{period}_eligible"]


def _markdown(args, totals, details, timeline):
    change = (
        f"{args.shift_at}세대부터 두 조건 모두 발신 기호가 나타내는 값을 서로 바꿨습니다."
        if args.shift_at is not None
        else "발신 기호의 규칙은 세대가 바뀌어도 유지했습니다."
    )
    lines = [
        "# NODERA · 앞 세대의 지식과 작품이 수위 예측에 도움이 됐을까요?",
        "",
        f"서로 다른 시작 시드 {args.seeds:,}개로 각각 {args.generations:,}세대를 관찰했습니다. "
        f"두 조건을 합쳐 {args.seeds * args.generations * 2:,}개 세계를 실행했습니다. "
        f"한 세계는 AI {args.agents:,}개로 시작하고 최대 {args.turns:,}턴 동안 진행했습니다.",
        "",
        "**계승**에서는 앞 세대의 검증된 해석 규칙과 공개 작품을 받습니다. "
        "**초기화**에서는 둘 다 받지 않습니다. 같은 세대의 두 조건은 환경 시드를 공유합니다. " + change,
        "",
        "## 첫 세대 이후의 예측 결과",
        "",
        "| 기간 | 비교한 시작 시드 | 비교한 세대 쌍 | 평균 차이 | 계승이 높음 / 같음 / 낮음 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for period, title in (("early", "첫 24턴"), ("overall", "전체 턴")):
        n = totals[f"{period}_founders"]
        mean = _mean(totals, period)
        outcomes = " / ".join(f"{totals[f'{period}_{k}']:,}" for k in ("wins", "ties", "losses"))
        lines.append(
            f"| {title} | {n:,}/{args.seeds:,} | {totals[f'{period}_pairs']:,} | "
            f"{_pp(mean)} | {outcomes if n else '—'} |"
        )
    lines += [
        "",
        "세대별로 계승 적중률에서 초기화 적중률을 뺐습니다. 양쪽 모두 채점한 예측이 있는 후속 세대만 "
        "평균한 뒤, 시작 시드마다 같은 비중을 주어 다시 평균했습니다. "
        "오른쪽 열은 각 시작 시드의 평균 차이가 양수, 0, 음수인 횟수입니다. "
        "‘—’는 비교할 자료가 없다는 뜻입니다.",
        "",
        "## 후속 세대별 예측 차이",
        "",
        "각 세대에서 비교 가능한 시작 시드에 같은 비중을 주었습니다. 폐기 건수는 계승 조건의 합계입니다.",
        "",
        "| 세대 | 첫 24턴 평균 | 초반 높음 / 같음 / 낮음 | 전체 턴 평균 | 규칙 폐기 |",
        "| ---: | ---: | ---: | ---: | ---: |",
    ]
    for generation, counts in timeline.items():
        outcomes = " / ".join(f"{counts['early_' + k]:,}" for k in ("wins", "ties", "losses"))
        lines.append(
            f"| {generation} | {_pp(_mean(counts, 'early'))} | "
            f"{outcomes if counts['early_founders'] else '—'} | "
            f"{_pp(_mean(counts, 'overall'))} | {counts['retired']:,} |"
        )
    if len(timeline) < args.generations - 1:
        lines.extend(["", "후속 세대 중 처음과 마지막 여섯 세대만 표시했습니다."])
        if args.shift_at is not None:
            lines[-1] = "후속 세대 중 처음과 마지막 여섯 세대, 기호가 바뀐 세대와 그다음 세대를 표시했습니다."
    lines += [
        "",
        "## 규칙과 작품의 누적 건수",
        "",
        "| 조건 | 규칙 채택 | 규칙 폐기 | 규칙 계승 | 새 작품 | 그중 계승 작품에 대한 답가 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode, title in (("inherit", "계승"), ("reset", "초기화")):
        lines.append(f"| {title} | " + " | ".join(f"{totals[f'{mode}_{k}']:,}" for k in COUNTS) + " |")
    lines += [
        "",
        "누적 건수에는 첫 세대도 포함했습니다. 답가는 물려받은 작품을 직접 변형해 "
        "새로 등록한 경우만 셌습니다.",
        "",
    ]
    if details:
        lines += [
            "## 시작 시드별 차이",
            "",
            "| 시작 시드 | 첫 24턴 | 전체 턴 | 채택 | 폐기 | 계승 답가 |",
            "| ---: | ---: | ---: | ---: | ---: | ---: |",
            *details,
            "",
            "채택·폐기·답가 건수는 계승 조건의 합계입니다.",
            "",
        ]
    lines += [
        "[시드별 요약](study.csv)과 [세대 쌍별 원자료](pairs.csv)에서 두 조건의 적중 건수와 채점 건수를 확인할 수 있습니다.",
        "",
        "같은 시작 시드의 세대들은 서로 영향을 줍니다. 이 비교로 규칙과 작품 각각의 효과를 분리할 수 없습니다. "
        "결과는 이 가상 환경의 수위 예측에만 해당하며 일반 지능이 높아졌다는 근거로 쓰기 어렵습니다.",
    ]
    return "\n".join(lines) + "\n"


def study(args):
    _check(
        args.seeds >= 1 and args.generations >= 2 and args.jobs >= 1, "need seeds, jobs and >=2 generations"
    )
    _check(8 <= args.agents <= 1024 and args.turns >= 1, "expected 8..1024 agents and >=1 turn")
    _check(args.shift_at is None or 2 <= args.shift_at <= args.generations, "shift outside descendants")
    args.out = args.out.absolute()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out / "founders").mkdir()
    _run_all(args)
    _publish(args)


def _publish(args):
    """Rebuild the public files from completed founders without launching new worlds."""
    totals, details = Counter(), []
    timeline = _timeline(args)
    with TemporaryDirectory(dir=args.out, prefix=".study-") as tmp:
        stage = Path(tmp)
        with (
            (stage / "study.csv").open("w", newline="", encoding="utf-8") as output,
            (stage / "pairs.csv").open("w", newline="", encoding="utf-8") as checks,
        ):
            audit = csv.writer(checks, lineterminator="\n")
            audit.writerow(
                [
                    "founder_seed",
                    "generation",
                    "seed",
                    *(f"{mode}_{key}" for mode in MODES for key in PAIR_FIELDS),
                ]
            )
            writer = None
            for seed in founders(args.seeds, args.generations):
                row = _read(args, seed, timeline, audit)
                if writer is None:
                    writer = csv.DictWriter(output, fieldnames=list(row), lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
                _add(totals, row)
                if args.seeds <= 32:
                    details.append(
                        f"| {seed} | {_pp(row['early_mean_gap_pp'])} | "
                        f"{_pp(row['overall_mean_gap_pp'])} | {row['inherit_accepted']} | "
                        f"{row['inherit_retired']} | {row['inherit_remixes']} |"
                    )
        (stage / "study.md").write_text(_markdown(args, totals, details, timeline), encoding="utf-8")
        for name in ("pairs.csv", "study.csv", "study.md"):
            (stage / name).replace(args.out / name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=8)
    parser.add_argument("--generations", type=int, default=4)
    parser.add_argument("--agents", type=int, default=12)
    parser.add_argument("--turns", type=int, default=96)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--store", choices=("sqlite", "postgres"), default="sqlite")
    parser.add_argument("--shift-at", type=int)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--share-config", type=Path, help="send only the completed combined study")
    args = parser.parse_args(argv)
    try:
        study(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Study failed: {error}", file=sys.stderr)
        return 1
    print(args.out / "study.md")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from nodera.sharing import completed

    return completed(args.out, args.share_config)


if __name__ == "__main__":
    sys.exit(main())
