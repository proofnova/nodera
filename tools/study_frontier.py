"""Run independent, paired frontier simulations and publish checked aggregate counts."""

import argparse
import csv
import json
import os
import sqlite3
import subprocess
import sys
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
ARMS = {"shared": "공유", "isolated": "독립", "reset": "초기화"}
FIELDS = ("solved", "new", "longest", "probes", "cross", "rejected")


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _run(args, seed):
    command = [
        sys.executable,
        "-m",
        "nodera",
        "frontier",
        "--seed",
        str(seed),
        "--generations",
        str(args.generations),
        "--societies",
        str(args.societies),
        "--budget",
        str(args.budget),
        "--store",
        args.store,
        "--out",
        str(args.out / "founders" / str(seed)),
    ]
    env = os.environ.copy()
    env.pop("NODERA_SHARE_CONFIG", None)
    subprocess.run(
        command, cwd=ROOT, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env
    )


def _run_all(args):
    """Only replace completed workers after checking the entire finished batch."""
    seeds = iter(range(1, args.seeds + 1))
    jobs = min(args.jobs, args.seeds)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        pending = {pool.submit(_run, args, seed) for seed in islice(seeds, jobs)}
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                future.result()
            pending.update(pool.submit(_run, args, seed) for seed in islice(seeds, len(done)))


def _object(pairs):
    data = dict(pairs)
    _check(len(data) == len(pairs), "duplicate JSON key")
    return data


def _metrics(raw, arm, previous, probes, total):
    counts = {key: raw[key] for key in FIELDS}
    _check(all(type(n) is int and n >= 0 for n in counts.values()), "invalid metric")
    _check(counts["probes"] == probes, "unequal search budget")
    _check(counts["solved"] <= total and counts["new"] <= probes, "impossible solved count")
    _check(counts["new"] + previous == counts["solved"], "inconsistent cumulative discoveries")
    _check(
        2 <= counts["longest"] <= 65536 if counts["solved"] else counts["longest"] == 0,
        "inconsistent recipe length",
    )
    _check(
        counts["cross"] <= counts["new"] and (arm == "shared" or not counts["cross"]),
        "impossible cross-society discovery",
    )
    _check(counts["rejected"] <= probes, "too many rejected candidates")
    return counts


def _canvas(value):
    return isinstance(value, str) and len(value) == 64 and set(value) <= set("0123")


def _suite(report):
    entries = report["primitives"]
    _check(isinstance(entries, list) and len(entries) == 8 and _canvas(report["input"]), "invalid task input")
    primitives = {}
    for item in entries:
        key, name = item["id"], item["name"]
        _check(
            isinstance(key, str)
            and key
            and key not in primitives
            and isinstance(name, str)
            and name
            and _canvas(item["output"]),
            "invalid primitive",
        )
        primitives[key] = name
    _check(isinstance(report["tools"], list), "missing tool list")
    return report["total"], primitives


def _read(args, seed):
    path = args.out / "founders" / str(seed) / "frontier.json"
    try:
        with path.open(encoding="utf-8") as file:
            report = json.load(file, object_pairs_hook=_object)
        expected = dict(
            schema_version=1,
            seed=seed,
            generations=args.generations,
            societies=args.societies,
            budget=args.budget,
        )
        for key, value in expected.items():
            _check(type(report[key]) is int and report[key] == value, f"mismatched {key}")
        total = report["total"]
        _check(type(total) is int and total > 0, "invalid task count")
        timeline = report["timeline"]
        _check(isinstance(timeline, list) and len(timeline) == args.generations, "incomplete timeline")
        probes = args.societies * args.budget
        previous = dict.fromkeys(ARMS, 0)
        for generation, row in enumerate(timeline, 1):
            _check(
                set(row) == {"generation", *ARMS}
                and type(row["generation"]) is int
                and row["generation"] == generation,
                "missing or unexpected generation or arm",
            )
            for arm in ARMS:
                counts = _metrics(row[arm], arm, previous[arm], probes, total)
                row[arm] = counts
                if arm != "reset":
                    previous[arm] = counts["solved"]
            if args.societies == 1:
                _check(row["shared"]["cross"] == 0, "cross-society discovery in a single society")
            if generation == 1:
                _check(row["shared"] == row["isolated"] == row["reset"], "unequal founding conditions")
        return _suite(report), timeline
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise ValueError(f"invalid frontier result for seed {seed}: {exc}") from exc


def _delta(pairs, final):
    for control, result in pairs.items():
        gap = final["shared"]["solved"] - final[control]["solved"]
        result["sum"] += gap
        result["wins" if gap > 0 else "losses" if gap < 0 else "ties"] += 1


def _comparison(control, score, seeds):
    gap = score["sum"] / seeds
    if not gap:
        return f"공유 조건과 {ARMS[control]} 조건은 평균적으로 같은 수의 과제를 풀었습니다."
    difference = f"{abs(gap):.2f}" if abs(gap) >= 0.005 else f"{abs(gap):.3g}"
    return f"공유 조건은 {ARMS[control]} 조건보다 평균 {difference}개 {'더' if gap > 0 else '덜'} 풀었습니다."


def _markdown(args, total, pairs, db):
    yield "# NODERA · 다른 사회의 도구를 이어받으면 더 많은 과제를 풀까요?"
    yield ""
    yield (
        f"{args.generations}세대가 끝났을 때 "
        + _comparison("isolated", pairs["isolated"], args.seeds)
        + " "
        + _comparison("reset", pairs["reset"], args.seeds)
    )
    yield ""
    yield (
        f"시드 1부터 {args.seeds:,}까지 각각 세 조건을 함께 실행했습니다. "
        f"조건마다 {args.societies}개 사회가 세대당 각각 {args.budget:,}회씩 "
        f"총 {args.societies * args.budget:,}회 후보를 비교했습니다. "
        f"과제는 {total:,}개이며, 여러 사회가 같은 과제를 풀어도 한 번만 셉니다."
    )
    yield ""
    yield "- **공유**에서는 모든 사회가 앞 세대의 도구를 함께 씁니다."
    yield "- **독립**에서는 각 사회가 직접 발견한 도구만 다음 세대에 전합니다."
    yield "- **초기화**에서는 세대마다 기본 동작으로 다시 시작합니다."
    yield ""
    yield "## 마지막 세대의 해결 건수 차이"
    yield ""
    yield "같은 시드끼리 공유 조건의 해결 건수에서 비교 조건의 건수를 뺀 뒤, 시드마다 같은 비중으로 평균했습니다."
    yield ""
    yield "| 비교 | 평균 차이 | 공유가 많음 | 같음 | 공유가 적음 |"
    yield "| --- | ---: | ---: | ---: | ---: |"
    for control, score in pairs.items():
        mean = score["sum"] / args.seeds
        delta = f"{mean:+.2f}" if mean == 0 or abs(mean) >= 0.005 else f"{mean:+.3g}"
        yield (
            f"| 공유 − {ARMS[control]} | {delta}개 | "
            f"{score['wins']:,} | {score['ties']:,} | {score['losses']:,} |"
        )
    yield ""
    yield "## 세대별로 몇 개를 풀었나요?"
    yield ""
    yield (
        "세대가 끝날 때 사용할 수 있는 도구로 푼 과제 수를 시드별로 평균했습니다. "
        "공유와 독립은 앞 세대의 성과를 포함하고, 초기화는 해당 세대의 성과만 표시합니다."
    )
    yield ""
    yield "| 세대 | 공유 | 독립 | 초기화 |"
    yield "| ---: | ---: | ---: | ---: |"
    for generation, shared, isolated, reset in db.execute("""
        SELECT generation,
               avg(CASE WHEN arm='shared' THEN solved END),
               avg(CASE WHEN arm='isolated' THEN solved END),
               avg(CASE WHEN arm='reset' THEN solved END)
        FROM samples GROUP BY generation ORDER BY generation
    """):
        yield f"| {generation} | {shared:.2f} | {isolated:.2f} | {reset:.2f} |"
    yield ""
    yield "## 발견한 도구는 얼마나 길었나요?"
    yield ""
    yield (
        "시드마다 마지막 세대에 남은 도구 중 기본 동작을 가장 많이 쓰는 도구를 골랐습니다. "
        "아래는 그 동작 수의 중앙값입니다. 해결한 과제가 없는 경우 길이는 0입니다."
    )
    yield ""
    yield "| 조건 | 최대 길이의 중앙값 |"
    yield "| --- | ---: |"
    for arm, label in ARMS.items():
        values = db.execute(
            """
            SELECT longest FROM samples WHERE generation=? AND arm=?
            ORDER BY longest LIMIT ? OFFSET ?
        """,
            (args.generations, arm, 2 - args.seeds % 2, (args.seeds - 1) // 2),
        )
        lengths = [row[0] for row in values]
        yield f"| {label} | {sum(lengths) / len(lengths):,g}회 |"
    yield ""
    yield (
        "도구는 두 동작을 조합해 만들고, 처음과 다른 입력 무늬에서도 결과를 확인합니다. "
        "이 수치로 어떤 풀이가 가장 좋은지, 최소 몇 번의 동작이 필요한지는 알 수 없습니다. "
        "이 과제에서 관찰한 변화만으로 일반 지능의 향상이나 지수 성장을 입증할 수 없습니다."
    )
    yield ""
    yield "[시드별·세대별 전체 수치 보기](study.csv)"


def _publish(args):
    """Stage both artifacts. Keep one bounded timeline in memory and order statistics on disk."""
    pairs = {"isolated": Counter(), "reset": Counter()}
    with TemporaryDirectory(dir=args.out, prefix=".study-") as tmp:
        stage = Path(tmp)
        with closing(sqlite3.connect(stage / "samples.sqlite")) as db:
            db.executescript("""
                PRAGMA temp_store=FILE;
                CREATE TABLE samples(generation INTEGER, arm TEXT, solved INTEGER, longest INTEGER);
                CREATE INDEX lengths ON samples(generation, arm, longest);
            """)
            with (stage / "study.csv").open("w", newline="", encoding="utf-8") as output:
                writer = csv.writer(output, lineterminator="\n")
                writer.writerow(["seed", "generation", "societies", "budget", "total", "arm", *FIELDS])
                suite = None
                for seed in range(1, args.seeds + 1):
                    identity, timeline = _read(args, seed)
                    if suite is None:
                        suite = identity
                    _check(identity == suite, f"task suite differs at seed {seed}")
                    total = identity[0]
                    for row in timeline:
                        generation = row["generation"]
                        for arm in ARMS:
                            m = row[arm]
                            writer.writerow(
                                [
                                    seed,
                                    generation,
                                    args.societies,
                                    args.budget,
                                    total,
                                    arm,
                                    *(m[key] for key in FIELDS),
                                ]
                            )
                            db.execute(
                                "INSERT INTO samples VALUES (?,?,?,?)",
                                (generation, arm, m["solved"], m["longest"]),
                            )
                    _delta(pairs, timeline[-1])
            with (stage / "study.md").open("w", encoding="utf-8") as output:
                for line in _markdown(args, total, pairs, db):
                    print(line, file=output)
        for name in ("study.csv", "study.md"):
            (stage / name).replace(args.out / name)


def study(args):
    _check(args.seeds >= 1 and args.jobs >= 1, "expected positive seeds and jobs")
    _check(1 <= args.generations <= 256, "expected 1..256 generations")
    _check(1 <= args.societies <= 32, "expected 1..32 societies")
    _check(1 <= args.budget <= 4096, "expected 1..4096 comparisons per society")
    args.out = args.out.absolute()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out / "founders").mkdir()
    _run_all(args)
    _publish(args)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=12)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--generations", type=int, default=12)
    parser.add_argument("--societies", type=int, default=4)
    parser.add_argument("--budget", type=int, default=96)
    parser.add_argument("--store", choices=("sqlite", "postgres"), default="sqlite")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--share-config", type=Path, help="send only the completed combined study")
    args = parser.parse_args(argv)
    try:
        study(args)
    except (OSError, ValueError, sqlite3.Error, subprocess.CalledProcessError) as error:
        print(f"Study failed: {error}", file=sys.stderr)
        return 1
    print(args.out / "study.md")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from nodera.sharing import completed

    return completed(args.out, args.share_config)


if __name__ == "__main__":
    sys.exit(main())
