"""Explain aggregate reports offline. Never quote names, paths, identifiers or supplied prose."""

import csv
import hashlib
import json
import math
import os
import re
from collections import Counter
from itertools import groupby
from pathlib import Path

from . import loom, metrics

_RESEARCH = {"learning-record.json", "research-record.json"}
_FILES = {
    *_RESEARCH,
    "commons.json",
    "commons-study.csv",
    "frontier.json",
    "civilization.json",
    "summary.json",
    "t18-summary.json",
    "comparison.csv",
    "study.csv",
}
_ARMS = ("shared", "isolated", "reset")
_CONDITIONS = ("base", "shuffle", "solo")
_POLICIES = ("adaptive", "idle", "t18")
_STOPS = ("turn_limit", "budget_exhausted", "time_limit", "memory_limit", "safety_stop")
_MAX = 2**53 - 1
_JSON_LIMIT = 4 << 20
_CSV_LIMIT = 16 << 20


def _check(ok):
    if not ok:
        raise ValueError


def _int(value, low=0, high=_MAX):
    _check(type(value) is int and low <= value <= high)
    return value


def _number(value, low=-100, high=100):
    _check(type(value) in (float, int) and math.isfinite(value) and low <= value <= high)
    return value


def _unique(pairs):
    obj = dict(pairs)
    _check(len(obj) == len(pairs))
    return obj


def _lines(file):
    total = 0
    while line := file.readline(16_385):
        total += len(line)
        _check(total <= _CSV_LIMIT and len(line) <= 16_384 and b"\0" not in line)
        yield line.decode("utf-8")


def _rows(reader, headers):
    # CSV reports have no multiline fields. Parse one physical row at a time.
    for line in reader:
        cells = next(csv.reader([line], strict=True))
        _check(len(cells) == len(headers))
        yield dict(zip(headers, cells, strict=True))


def _integer(value):
    _check(re.fullmatch(r"-?[0-9]{1,16}", value))
    return _int(int(value), -_MAX)


def _decimal(value):
    _check(len(value) <= 32 and re.fullmatch(r"-?[0-9]+(?:[.][0-9]+)?(?:[eE][+-]?[0-9]+)?", value))
    return _number(float(value), -_MAX, _MAX)


class _Brief:
    """Keep the chat digest short. The structured response retains all supported details."""

    def __init__(self, language):
        self.language = language
        self.details = []

    def __call__(self, ko, en):
        return ko if self.language == "ko" else en

    def detail(self, title, text):
        self.details.append(dict(title=title, text=text))

    def gap(self, number):
        if number is None:
            return self("비교 불가", "unavailable")
        return _signed(number) + self("%p", " pp")

    def finish(self, kind, title, summary, evidence, impact, caution, next_step):
        digest = [title, summary, *("• " + line for line in evidence), impact, caution, next_step]
        while len("\n".join(digest)) > 850 and len(digest) > 6:
            del digest[-4]
        text = "\n".join(digest)
        _check(len(text) <= 850)
        return dict(
            kind=kind,
            language=self.language,
            title=title,
            summary=summary,
            evidence=evidence,
            impact=impact,
            caution=caution,
            next_step=next_step,
            details=self.details,
            text=text,
        )


def _plural(n, noun, plural=None):
    return f"{n:,} {noun if n == 1 else plural or noun + 's'}"


def _signed(value):
    if not value:
        return "0.00"
    return f"{value:+.2f}" if abs(value) >= 0.005 else f"{value:+.3g}"


def _source(path):
    path = Path(path).absolute()
    _check(not any(p.is_symlink() for p in (path, *path.parents)))
    if path.is_dir():
        (path,) = [path / name for name in _FILES if (path / name).exists()]
    _check(path.name in _FILES and not path.is_symlink() and path.is_file())
    limit = _CSV_LIMIT if path.suffix == ".csv" else _JSON_LIMIT
    _check(0 < path.stat().st_size <= limit)
    return path, limit


def bilingual(directory):
    """Make both handouts from a single verified commons history on completion."""
    path, _ = _source(directory)
    if path.name == "commons.json":
        from . import commons

        history = commons.verify(path)
        return {lang: _commons(_Brief(lang), history) for lang in ("ko", "en")}
    return {lang: explain(path, lang) for lang in ("ko", "en")}


def _read(path, b):
    path, limit = _source(path)
    if path.name == "commons.json":
        from . import commons

        return _commons(b, commons.verify(path))
    flags = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with open(path, "rb", opener=lambda filename, mode: os.open(filename, mode | flags)) as file:
        if path.suffix == ".csv":
            lines = _lines(file)
            headers = next(csv.reader([next(lines)], strict=True))
            _check(1 <= len(headers) <= 160 and len(headers) == len(set(headers)))
            rows = _rows(lines, headers)
            if path.name == "commons-study.csv":
                return _commons_study(b, rows, set(headers))
            if path.name == "comparison.csv":
                return _experiment(b, rows, set(headers))
            if "arm" in headers:
                return _frontier_study(b, rows, set(headers))
            return _civilization_study(b, rows, set(headers))
        raw = file.read(limit + 1)
    _check(len(raw) <= limit)
    data = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique,
        parse_constant=_number,
        parse_float=lambda s: _number(float(s), -_MAX, _MAX),
    )
    _check(isinstance(data, dict))
    if path.name == "summary.json" and data.keys() & {"protocol_commit", "cohorts", "series"}:
        return _published(b, raw, data)
    if path.name in ("summary.json", "t18-summary.json"):
        return _world(b, data)
    _check(_int(data["schema_version"]) == 1)
    if path.name in _RESEARCH:
        from . import research

        return _research(b, research.status(data))
    return _frontier(b, data) if path.name == "frontier.json" else _civilization(b, data)


def explain(path: Path, language="ko") -> dict:
    """Read one recognized public aggregate. Report failures without disclosing the input."""
    if language not in ("ko", "en"):
        raise ValueError("Choose ko or en.")
    b = _Brief(language)
    try:
        return _read(path, b)
    except (
        OSError,
        ValueError,
        TypeError,
        LookupError,
        AttributeError,
        OverflowError,
        RecursionError,
        StopIteration,
        csv.Error,
    ):
        raise ValueError(
            b(
                "읽을 수 있는 실험 집계 파일 하나를 선택해 주세요. 형식과 크기를 확인해 주세요.",
                "Choose one supported aggregate report and check its format and size.",
            )
        ) from None


def _published(b, raw, data):
    """Only pinned study summaries qualify. Never open a neighbouring trial or source file."""
    from . import academy

    digest = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    (study,) = [
        item["id"]
        for item in academy.findings()["items"]
        if item["id"]
        in {
            "relay",
            "confirmation",
            "transfer",
            "induction",
            "panel",
            "alphabet",
            "refinement",
            "partnership",
            "synthesis",
            "council",
            "novel",
            "unseen",
            "repertoire",
            "apprentice",
            "revision",
            "teaming",
            "generalization",
            "workshop",
            "bounds",
            "blindfold",
            "paired",
            "inheritance",
            "skills",
            "ensemble",
            "tours",
            "remaining",
            "reconsider",
            "advice",
            "strings",
            "concepts",
            "deliberate",
            "tutoring",
            "transmission",
            "measurements",
            "adaptation",
            "elapsed",
            "vintages",
            "scalinglaw",
            "frontierclock",
            "outlook",
            "workers",
            "replication",
            "batches",
            "circuits",
            "socketpool",
            "decisions",
            "reasoning",
            "fleet",
            "sustained",
        }
        and item["evidence_sha256"] == digest
    ]
    scope = b(
        "공개 요약 파일의 일치 여부만 확인했습니다. 원자료와 개별 기록은 확인하지 않았습니다.",
        "Only the published summary was matched. Raw data and individual records were not checked.",
    )
    if study in {
        "inheritance",
        "skills",
        "ensemble",
        "tours",
        "remaining",
        "reconsider",
        "advice",
        "strings",
        "concepts",
        "deliberate",
        "tutoring",
        "transmission",
        "measurements",
        "adaptation",
        "elapsed",
        "vintages",
        "scalinglaw",
        "frontierclock",
        "outlook",
        "workers",
        "replication",
        "batches",
        "circuits",
        "socketpool",
        "decisions",
        "reasoning",
        "fleet",
        "sustained",
    }:
        return _progress(b, study, data, scope)
    if study in {"generalization", "workshop", "bounds", "blindfold", "paired"}:
        return _learning(b, study, data, scope)
    if study in {"apprentice", "revision", "teaming"}:
        return _teaching(b, study, data, scope)
    if study in {"council", "novel", "unseen", "repertoire"}:
        return _followup(b, study, data, scope)
    if study in {"synthesis", "partnership"}:
        return _joint_study(b, study, data, scope)
    if study in {"induction", "panel", "alphabet", "refinement"}:
        return _human_comparison(b, study, data, scope)
    if study == "transfer":
        return _transfer_brief(b, data, scope)

    followup = study == "confirmation"
    groups = data["cohorts"]
    headings = b(
        ("계층형 A", "계층형 B", "혼합형 A", "혼합형 B"), ("Layered A", "Layered B", "Mixed A", "Mixed B")
    )
    size = sum(c["comparisons"]["original"]["pairs"] for c in groups)
    passed = 0
    evidence = []
    for key, method in (
        ("original", b("기존 방식", "original policy")),
        ("ledger", b("공동 장부", "shared ledger")),
    ):
        comparisons = [c["comparisons"][key] for c in groups]
        wins, ties, losses = (sum(m[k] for m in comparisons) for k in ("improved", "tied", "worse"))
        evidence.append(
            b(
                f"{method} 대비 {wins:,}승, {ties:,}동점, {losses:,}패입니다.",
                f"Against the {method}, Relay had {wins:,} wins, {ties:,} ties and {losses:,} losses.",
            )
        )
        for name, m in zip(headings, comparisons, strict=True):
            ok = m["passes"] if followup else m["result"] == "supports"
            passed += ok
            w, t, loss = m["improved"], m["tied"], m["worse"]
            b.detail(
                f"{name} · {method}",
                b(
                    f"{w}승, {t}동점, {loss}패입니다. 평균 대기는 {m['mean_gain']:.3f}세대 줄었습니다.",
                    f"{w} wins, {t} ties and {loss} losses. Mean waiting time fell by {m['mean_gain']:.3f} generations.",
                )
                + f" p = {m['sign_p']:.5g}. "
                + (b("기준 충족", "Passed") if ok else b("기준 미충족", "Did not pass")),
            )
    return b.finish(
        "research",
        b("릴레이 후속 검증", "Relay follow-up study")
        if followup
        else b("릴레이 첫 실험", "Initial Relay study"),
        b(
            f"모의 세계 {size:,}개에서 검증된 풀이 32개를 모으기까지의 대기를 비교했습니다. 사전 기준 충족 비율은 {passed}/8입니다.",
            f"Across {size:,} simulated worlds, {passed}/8 comparisons met the planned criteria for reaching 32 verified solutions.",
        ),
        evidence,
        b(
            "후속 검증은 통과했습니다. 첫 실험은 전체 기준에 미달했습니다(7/8). 두 실험은 별도로 판정했습니다.",
            "The follow-up passed. The first study fell short at 7/8. The decisions are separate.",
        )
        if followup
        else b(
            "전체 기준에 미달했습니다. 혼합형 B에서 공동 장부 대비 19승, 39동점, 6패로 p값 0.01463이 기준 0.00625를 넘었습니다.",
            "The study failed overall. Mixed B versus the ledger had 19 wins, 39 ties and 6 losses. The p-value of 0.01463 exceeded 0.00625.",
        ),
        b(
            "모자이크 과제의 대기 세대를 셌습니다. 실제 소요 시간은 측정하지 않았습니다. ",
            "The simulation counted generations on mosaic tasks. It did not measure elapsed time. ",
        )
        + scope,
        b("집단별 동점과 패배도 살펴보세요.", "Check the ties and losses in each group."),
    )


def _progress(b, study, data, scope):
    from fractions import Fraction

    if study in ("fleet", "sustained"):
        title = b("가상 머신 여덟 대에서 나눠 푼 결과", "Splitting a batch across eight virtual machines")
        n = data["distinct"]["worlds"]
        speed = data["speedup"]
        peak = data["peak_workers"]
        summary = b(
            f"서로 다른 세계 {n:,}개를 세 번씩 풀고 한 대에서 계산한 결과와 대조했습니다.",
            f"Across three runs of {n:,} distinct worlds, the partitioned outputs matched a serial run.",
        )
        evidence = [
            b("한 대의 계산 합계 → 여덟 대의 경과 시간", "Serial work → parallel wall span"),
            f"{data['serial_work_ns'] / 1e9:.2f} → {data['parallel_span_ns'] / 1e9:.2f} s · {speed:.2f}×",
            b(f"동시 계산 최대 {peak}대", f"Peak concurrency of {peak} workers"),
        ]
        decision = (
            b(
                "동시 실행과 시간 단축 기준을 모두 충족했습니다.",
                "Both concurrency and speed criteria passed.",
            )
            if data["criterion_met"]
            else b(
                "여덟 대의 계산이 한꺼번에 겹치지 않아 미달했습니다.",
                "The eight workers never computed simultaneously. The study fell short.",
            )
        )
        limit = b(
            "준비 시간은 제외했습니다. 세계별로 독립된 일괄 처리입니다. ",
            "Independent batch jobs. Setup time is excluded. ",
        )
    elif study == "socketpool":
        title = b("작업자 연결이 끊긴 뒤의 복구", "Recovery after worker disconnects")
        summary = b(
            "작업자 6회 교체와 응답 유실 24건을 겪고도 1,920건 모두 원래 계산과 일치했습니다.",
            "All 1,920 results matched the reference despite 24 missing replies and six worker replacements.",
        )
        rates = data["conditions"]
        evidence = [
            b("작업자 1개 · 8개 · 장애가 있는 8개", "One worker · eight · eight with faults"),
            " · ".join(f"{rates[k]['jobs_per_second']:.2f}" for k in ("1", "8", "F"))
            + b(" 건/초", " jobs/s"),
        ]
        decision = b(
            "두 여덟 작업자 조건 모두 처리량이 늘었습니다.",
            "Throughput improved in both eight-worker conditions.",
        )
        limit = b(
            "한 장비의 TCP 실험입니다. 조정자 중단은 시험하지 않았습니다. ",
            "Local TCP only. The coordinator remained online. ",
        )
    elif study == "decisions":
        title = b("무게와 목표값을 함께 지키는 선택", "Meeting a target within a weight limit")
        summary = b(
            "여섯 물품 중 무엇을 담을 수 있는지 판정하는 56문제를 비교했습니다.",
            "We compared 56 decisions about feasible selections from six items.",
        )
        evidence = [
            b(
                "프로그램 56개 · 개인 최고 53개 · 다수결 54개",
                "Program 56 · best individual 53 · majority 54",
            ),
            b("참여자 20명 평균 정답률 78.39%", "Mean participant accuracy 78.39% across 20 people"),
        ]
        decision = b(
            "두 난이도에서 개인 평균을 넘었습니다. 쉬운 문제에서는 최고점과 동점입니다.",
            "The program beat the mean in both groups and tied the top score on easier items.",
        )
        limit = b(
            "사람이 풀이법을 정해 준 전용 프로그램입니다. ",
            "The program used a supplied task-specific method. ",
        )
    elif study == "reasoning":
        title = b("그림의 빈칸을 채운 두 답안", "Two attempts at visual matrix reasoning")
        summary = b(
            "25문제에서 고정 프로그램은 7개를 맞혀 사람 평균에 미달했습니다.",
            "The fixed program answered 7 of 25 correctly, below the human mean.",
        )
        evidence = [
            b("사람 400건 · 평균 12.31개 · 최고 24개", "400 records · mean 12.31 · best 24"),
            b("별도의 도구 사용 Codex 에이전트 23개", "Separate tool-assisted Codex agent 23"),
        ]
        decision = b(
            "주 기준은 미달했습니다. 에이전트는 두 구간 모두 평균을 넘었습니다.",
            "The primary criterion failed. The agent beat the mean in both blocks.",
        )
        limit = b(
            "에이전트는 한 번만 시험했고 시간과 사전 노출을 통제하지 못했습니다. ",
            "One agent run. Time and prior exposure were uncontrolled. ",
        )
    elif study in ("workers", "batches"):
        batched = study == "batches"
        title = (
            b("네 작업자가 후보를 모아서 검토한 결과", "Four workers checking larger batches")
            if batched
            else b("네 작업자가 자주 정보를 교환한 결과", "Frequent exchanges between four workers")
        )
        summary = (
            b(
                "한 세대에 한 번 공유하자 두 유형의 평균 시간이 줄었습니다.",
                "Sharing once a generation reduced mean time in both families.",
            )
            if batched
            else b(
                "새 조합부터 살피면 계층형은 더 빨랐지만 혼합형은 더 느렸습니다.",
                "Checking new pairs first saved time on layered tasks and took longer on mixed tasks.",
            )
        )
        evidence = []
        for family, label in (("layered", b("계층형", "Layered")), ("mixed", b("혼합형", "Mixed"))):
            group = data["families"][family]
            arms = group["arms"]
            alternative = arms["batched" if batched else "frontier"]["mean_ms"]
            wins = group["wins"]
            line = f"{label} · {arms['ledger']['mean_ms']:.2f} → {alternative:.2f} ms"
            evidence.append(line + b(f" · {wins}/32개에서 단축", f" · faster on {wins}/32 seeds"))
        decision = (
            b(
                "256회 모두 기한을 지켰고 두 유형 모두 통과했습니다.",
                "All 256 runs met the deadline. Both comparisons passed.",
            )
            if batched
            else b(
                "256회 모두 기한을 지켰지만 혼합형의 단축 기준에 미달했습니다.",
                "All 256 runs met the deadline. Mixed tasks missed the time reduction criterion.",
            )
        )
        limit = b(
            "한 장비에서 전송 시간을 포함해 측정했습니다. ",
            "Measured on one machine including local communication. ",
        )
    elif study == "replication":
        title = b("제조업 가동률을 예측하는 두 가지 단서", "Two clues for manufacturing capacity forecasts")
        summary = b(
            "전년 1월 값에 30년 평균을 5% 섞었을 때의 평균절대오차입니다.",
            "Mean absolute error before and after giving the 30-year mean a 5% weight.",
        )
        evidence = []
        for period in ("1987-2006", "2007-2026"):
            rates = data["periods"][period]["mae"]
            evidence.append(f"{period} · {rates['prior']:.4f} → {rates['blend5']:.4f}" + b(" %p", " pp"))
        decision = b(
            "두 기간 모두 전년 값이나 평균을 단독으로 쓸 때보다 정확했습니다.",
            "In both periods the blend beat either input used alone.",
        )
        limit = b(
            "과거 39건의 재현이며 비교용 25%가 더 정확했습니다. ",
            "In this 39-year replay a 25% weight did even better. ",
        )
    elif study == "circuits":
        title = b("도시를 한 바퀴 도는 짧은 길 찾기", "Finding a shorter closed tour")
        summary = b(
            "기록 2,820개에서 배치마다 사람이 남긴 최단 거리와 비교했습니다.",
            "Each route was compared with the best recorded human route for its layout across 2,820 tours.",
        )
        evidence = []
        for key, size in (("A", "10–31"), ("B", "40–51")):
            g = data["groups"][key]
            wins, ties, losses = g["wins"], g["ties"], g["losses"]
            evidence.append(
                b(
                    f"도시 {size}개 · {wins}승 {ties}무 {losses}패",
                    f"{size} cities · {wins} wins, {ties} ties, {losses} "
                    + ("loss" if losses == 1 else "losses"),
                )
            )
        decision = b(
            "평균 경로는 짧아졌지만 15개 중 7승으로 과반에 미달했습니다.",
            "Mean savings were positive. Seven wins on 15 layouts missed the majority threshold.",
        )
        limit = b("풀이 시간은 기록에 없습니다. ", "The archive lacks solving times. ")
    elif study in ("elapsed", "frontierclock"):
        faster = study == "frontierclock"
        title = (
            b("새 조합만 배정하는 탐색", "Scheduling only newly available pairs")
            if faster
            else b("빠른 공유와 실제 시간", "Sharing discoveries and elapsed time")
        )
        summary = (
            b(
                "두 유형 모두 장부보다 실제 시간이 줄었습니다.",
                "The new method took less time than the ledger in both families.",
            )
            if faster
            else b(
                "필요한 세대는 줄었지만 실제 시간은 두 유형 모두 늘었습니다.",
                "The relay needed fewer generations but took longer in both families.",
            )
        )
        evidence = []
        for family, label in (("layered", b("계층형", "Layered")), ("mixed", b("혼합형", "Mixed"))):
            block = data["families"][family]
            arms = block["arms"]
            other = arms["frontier" if faster else "relay"]["mean_ms"]
            line = f"{label} · {arms['ledger']['mean_ms']:.2f} → {other:.2f} ms"
            wins = block["wins"]
            evidence.append(line + b(f" · {wins}/64회 단축", f" · faster on {wins}/64 seeds"))
        decision = (
            b(
                "512회 모두 시간 안에 목표를 채웠고 두 유형의 평균 단축 기준도 충족했습니다.",
                "All 512 runs met the deadline and both time comparisons passed.",
            )
            if faster
            else b("시간 단축 기준에 미달했습니다.", "The time criterion failed.")
        )
        limit = b("한 장비에서 측정했습니다. ", "Measured on one machine. ")
        if faster:
            limit += b("새 방식은 더 일찍 멈출 수 있습니다. ", "The new method can stop earlier. ")
    elif study == "scalinglaw":
        title = b("여덟 개의 예시로 몸무게 추정하기", "Estimating body mass from eight examples")
        ext = data["external"]
        summary = b(
            "새 펭귄 자료에서 오차가 다섯 분할 모두 줄었습니다.",
            "Error fell in all five splits of the new penguin data.",
        )
        change = ext["comparisons"]["local"]["relative_reduction"]
        line = f"{ext['mae']['local']:.2f} g → {ext['mae']['soft']:.2f} g"
        evidence = [
            b(
                f"342마리 평균절대오차 {line} · {change:.2%} 감소",
                f"Mean absolute error on 342 birds fell {change:.2%}, {line}.",
            )
        ]
        decision = b(
            "사전 기준을 충족했지만 100회 중 30회는 오차가 커졌습니다.",
            "The test passed, with higher error in 30 of 100 runs.",
        )
        limit = b(
            "전복 자료로 32개 설정을 비교하고 골랐습니다. ",
            "32 settings were explored on abalone before this test. ",
        )
    elif study == "vintages":
        title = b("당시 자료로 1년 뒤 실업률 예측하기", "Forecasting from historical releases")
        summary = b(
            "30년 평균을 25% 섞었을 때 두 기간 중 한 곳만 개선됐습니다.",
            "A 25% weight on the 30-year mean improved one of two periods.",
        )
        evidence = []
        for period, report in data["periods"].items():
            mae = report["mae"]
            evidence.append(
                f"{period} · "
                + b("전년 값 → 혼합", "Prior → blend")
                + f" · {mae['prior']:.4f} → {mae['blend']:.4f} "
                + b("%p", "pp")
            )
        decision = b(
            "두 기간 모두 개선한다는 기준에 미달했습니다.", "The requirement to improve both periods failed."
        )
        limit = b("미국 1월 자료로 한 과거 재현입니다. ", "This replay covers U.S. January observations. ")
    elif study == "outlook":
        title = b("전문가 전망에 관측값을 섞은 결과", "Blending an expert forecast with past observations")
        summary = b(
            "두 기간 모두 전문가 중앙값만 썼을 때 평균절대오차가 가장 작았습니다.",
            "The expert median had the lowest mean absolute error in both periods.",
        )
        values = data["periods"]["full"]["methods"]
        evidence = [
            b(
                "226분기 · 전문가, 절반 결합, 과거 성적에 따른 선택 순서",
                "226 quarters · experts, equal blend and feedback selection",
            ),
            " · ".join(f"{values[k]['mae_pp']:.4f}" for k in ("median", "half", "feedback"))
            + b(" %p", " pp"),
        ]
        decision = b("두 규칙 모두 기준에 미달했습니다.", "Both rules missed their criteria.")
        limit = b(
            "공개된 미국 실업률 전망을 비교했습니다. ", "Limited to public U.S. unemployment forecasts. "
        )
    elif study == "tutoring":
        title = b("수학 연습에서 상세 풀이의 효과", "Worked solutions in mathematics practice")
        primary, secondary = [100 * data[k]["gain_difference"] for k in ("primary", "secondary")]
        summary = b(
            "검수한 ChatGPT 풀이를 볼 수 있었던 집단의 점수 상승 폭이 더 컸습니다.",
            "Learners offered screened ChatGPT solutions improved more than controls.",
        )
        evidence = [
            b(
                f"채점과 정답만 제공한 집단 대비 +{primary:.2f}%p, 네 단원 모두 양수입니다.",
                f"Gain vs feedback and answers alone was +{primary:.2f} percentage points across four lessons.",
            ),
            b(
                f"사람이 작성한 풀이 대비 +{secondary:.2f}%p입니다.",
                f"Gain vs human-authored solutions was +{secondary:.2f} percentage points.",
            ),
        ]
        decision = b("첫 비교만 사전 기준을 충족했습니다.", "Only the first comparison passed its criteria.")
        limit = b(
            "외부 실험 394명 중 274명이 완료했습니다. 노데라 자체 효과는 아직 모릅니다. ",
            "274 of 394 completed this external study. NODERA's own effect remains unknown. ",
        )
    elif study == "transmission":
        title = b("다른 학습자에게 식을 전해도 될까?", "Sharing a formula between learners")
        summary = b(
            "맞는 식 64개를 재사용하고 맞지 않는 식 64개를 거절했습니다.",
            "All 64 matching rules were reused and 64 incompatible rules rejected.",
        )
        saved = data["saved_probes"] / data["solo_probes"]
        evidence = [
            b(
                f"제공자 포함 후보 검사 17,314 → 11,603회로 {saved:.2%} 절감했습니다.",
                f"Probes including the donor fell from 17,314 to 11,603, saving {saved:.2%}.",
            ),
            b("맞지 않는 식으로 31회가 추가됐습니다.", "Mismatched advice added 31 checks."),
        ]
        decision = b(
            "받는 쪽은 두 조건 모두 1,024개를 맞혀 기준을 충족했습니다.",
            "Recipients got 1,024 correct in both modes. The study passed.",
        )
        limit = b(
            "합성 자료를 썼고 시간은 재지 않았습니다. ", "Synthetic examples only. Runtime was unmeasured. "
        )
    elif study == "measurements":
        title = b("나무와 다이아몬드에 같은 예측식 쓰기", "Predicting timber volume and diamond weight")
        summary = b(
            "두 자료 모두 자체 학습은 선형 회귀보다 오차가 작았습니다.",
            "Local power laws beat ordinary linear regression in both datasets.",
        )
        evidence = [
            b(
                "다른 분야의 식을 그대로 쓰면 오차가 나무 26.77%, 다이아몬드 0.58% 늘었습니다.",
                "Direct transfer raised error by 26.77% for trees and 0.58% for diamonds.",
            )
        ]
        decision = b(
            "자체 학습은 통과했고 전이 기준에는 미달했습니다.",
            "The local comparison passed. Transfer missed its target.",
        )
        limit = b(
            "다이아몬드는 연속 지수 회귀가 더 정확했습니다. ", "Continuous powers did better for diamonds. "
        )
    elif study == "adaptation":
        title = b("예시 8개로 다른 분야의 식 검토하기", "Checking a borrowed rule with eight labels")
        summary = b(
            "검토 후 예전 두 자료의 손실은 사라졌지만 새 자료에서는 자체 학습보다 오차가 컸습니다.",
            "Review repaired two earlier losses but trailed local learning on the new dataset.",
        )
        evidence = [
            b(
                "전복 4,175건을 반복 평가했습니다. 오차가 2.84% 늘었고 7승 66무 27패였습니다.",
                "Across repeated splits of 4,175 abalone, error rose 2.84% with 7 wins, 66 ties and 27 losses.",
            )
        ]
        decision = b(
            "다섯 분할 모두 개선되지 않아 기준에 미달했습니다.",
            "No fold improved on local learning. The criterion failed.",
        )
        limit = b("반복해서 같은 자료를 사용했습니다. ", "Repeated runs share observations. ")
    elif study == "advice":
        title = b("오목에서 추천을 본 뒤 바뀐 답", "What changed after reviewing a suggested Gomoku move?")
        summary = b(
            "외부 실험에서 같은 40명의 정답 수가 두 조건 모두 늘었습니다.",
            "All 40 external participants improved on balance in both time conditions.",
        )
        evidence = []
        for key, label in (
            ("unlimited", b("제한 없음", "No limit")),
            ("seven_seconds", b("7초", "Seven seconds")),
        ):
            v = data["conditions"][key]
            initial, recoveries, losses = v["initial"], v["recoveries"], v["losses"]
            evidence.append(
                b(
                    f"{label} · {initial:,} → {v['final']:,} / 2,400. 고친 답 {recoveries}건, 잃은 정답 {losses}건.",
                    f"{label} · {initial:,} → {v['final']:,} / 2,400. {recoveries} corrections and {losses} losses.",
                )
            )
        decision = b(
            "두 시간 조건 모두 사전 기준을 통과했습니다.", "Both time conditions passed the criteria."
        )
        limit = b(
            "조언 없이 재검토한 대조군이 없고 노데라 참여자가 아닙니다. ",
            "No unaided second review was observed. These participants did not use NODERA. ",
        )
    elif study == "strings":
        title = b("표의 예시에서 변환 규칙 찾기", "Learning spreadsheet transformations")
        summary = b(
            "주 평가 79과제 중 완전 해결이 36개에서 42개로 늘었습니다.",
            "Complete solutions rose from 36 to 42 on the 79 primary tasks.",
        )
        evidence = [
            b(
                "전체 100과제 중 49개를 풀었습니다. 가린 값 361개 중 209개가 맞았습니다.",
                "Across all 100 tasks, 49 were solved and 209/361 held-out values were correct.",
            )
        ]
        decision = b(
            "기존 정답을 잃지 않고 여러 연산을 조합하는 기준을 통과했습니다.",
            "Composition passed the criteria and retained every prior hit.",
        )
        limit = b(
            "같은 과제에서 가리는 예시를 바꿔 가며 평가했습니다. ",
            "Held-out folds within each task overlap. ",
        )
    elif study == "concepts":
        title = b("처음 평가한 그림 160문제", "First evaluation of 160 ConceptARC tasks")
        summary = b(
            "기존 답을 유지하면 확장 전후 모두 32개를 완전히 풀었습니다.",
            "Keeping prior answers yielded 32 complete solutions in both versions.",
        )
        evidence = [
            b(
                "시험 그림 480개 중 정답은 184개에서 185개로 늘었습니다.",
                "Individual hits rose from 184 to 185 out of 480.",
            )
        ]
        decision = b(
            "완전히 푼 문제가 늘어야 하는 조건에 미달했습니다.",
            "The required increase in whole solutions was missed.",
        )
        limit = b("기존에 낸 오답은 그대로 유지됐습니다. ", "Existing mistakes could not be revised. ")
    elif study == "deliberate":
        title = b("다른 풀이와 비교해 다시 고른 답", "Reviewing a proposed answer")
        summary = b(
            "기권할 때만 다른 풀이를 쓰는 방식보다 두 자료 모두 정답이 늘었습니다.",
            "Review beat fallback on both external sets.",
        )
        evidence = []
        for name, label in (("linear", b("한 줄", "Short rows")), ("mini", b("작은 격자", "Mini grids"))):
            block = data[name]
            change = block["vs_fallback"]
            n, m = change["gained"], change["lost"]
            line = f"{label} · {block['fallback']['solved']} → {block['review']['solved']} / {block['tasks']}"
            evidence.append(line + b(f" (회복 {n}, 손실 {m})", f" ({n} gained, {m} lost)"))
        decision = b(
            "주 평가는 통과했지만 이전 160문제 재평가는 미달했습니다.",
            "The primary comparison passed. The 160-task repeat missed its target.",
        )
        limit = b("286개 긴 입력에는 비교 대상이 없습니다. ", "No baseline covered the 286 longer rows. ")
    elif study == "inheritance":
        title = b("AI가 물려받은 풀이", "Inheriting earlier AI programs")
        summary = b(
            "314문제 중 79개를 풀었습니다. 41개가 늘고 잃은 정답은 없었습니다.",
            "The fixed selector solved 79/314 tasks, gaining 41 with no losses.",
        )
        evidence = [
            b(
                "이전 팀이 풀이를 작성한 42개는 모두 해결했습니다.",
                "All 42 previously authored tasks were solved.",
            )
        ]
        decision = b(
            "재사용은 통과했고 나머지 242문제에서는 새로 푼 문제가 없었습니다.",
            "Reuse passed. There were no additional successes across the other 242 tasks.",
        )
        limit = b("05번은 정답을 확인한 뒤 고쳤습니다. ", "Case 05 was repaired after seeing the answer. ")
    elif study == "skills":
        title = b("새 그림에서 규칙 다시 쓰기", "Known rules on fresh examples")
        summary = b(
            "완전 해결이 35개에서 128개로 늘었습니다.", "Complete solutions increased from 35 to 128."
        )
        evidence = [b("시험 그림 256개 모두 정답이었습니다.", "All 256 query grids were correct.")]
        decision = b(
            "네 종류 모두 사전 기준을 통과했습니다.", "All four families passed the registered thresholds."
        )
        limit = b("생성기가 네 규칙을 알고 있었습니다. ", "The generator knew the four rules. ")
    elif study == "ensemble":
        title = b("최근 관측과 추세를 섞은 예측", "Blending persistence and trend")
        summary = b(
            "연간 예측 400건을 계산했습니다. 주요 8구간 중 7개에서 두 기준을 모두 앞섰습니다.",
            "Across 400 annual forecasts, the blend beat both references in 7 of 8 primary periods.",
        )
        evidence = [
            b(
                "1996~2020년 대서양 허리케인 수는 30년 평균이 더 정확했습니다.",
                "For 1996–2020 Atlantic hurricanes the trailing 30-year mean did better.",
            )
        ]
        decision = b(
            "모든 구간에서 앞서야 하는 채택 기준에 미달했습니다.",
            "The requirement to improve in every period failed.",
        )
        limit = b("수정된 과거 기록을 사용했습니다. ", "This replay used revised historical observations. ")
    elif study == "tours":
        title = b("여섯 배치의 왕복 경로", "Six closed routes")
        summary = b(
            "사람의 최단 기록보다 2곳에서 짧고 4곳에서 같았습니다.",
            "Two tours beat the best recorded order and four tied.",
        )
        evidence = [
            b(
                "거리의 합은 38,640에서 36,360으로 줄었습니다.",
                "Distance totals were 38,640 for people and 36,360 for the tool.",
            )
        ]
        decision = b(
            "과반 승리 기준에 미달했습니다. 최초 계산은 5곳에서 최단 거리를 인증했습니다.",
            "The majority criterion failed. The registered method certified 5 optima.",
        )
        limit = b("같은 여섯 배치를 다시 사용했습니다. ", "This reuses the same six layouts. ")
    elif study == "reconsider":
        gained = len(data["gained"])
        lost = len(data["lost_inputs"])
        title = b("놓친 네 문제 다시 검토하기", "Revisiting four misses")
        summary = b(
            f"문제별 정오를 확인한 뒤 네 문제 중 {gained}개를 고쳤습니다.",
            f"After correctness feedback, new programs repaired {gained} of four tasks.",
        )
        evidence = [b(f"잃은 기존 정답은 입력 {lost}개입니다.", f"Previously correct inputs lost: {lost}.")]
        decision = (
            b("수정 기준을 충족했습니다.", "The repair criterion passed.")
            if data["criterion_met"]
            else b("수정 기준에 미달했습니다.", "The repair criterion failed.")
        )
        limit = b("첫 시도와 분리한 사후 수정입니다. ", "Targeted repairs are separate from the first pass. ")
    else:
        title = b("남은 평가 54문제", "All 54 remaining tasks")
        n = data["solved"]
        summary = b(
            f"새 풀이를 작성해 54개 중 {n}개를 완전히 풀었습니다.",
            f"New task-specific programs solved {n}/54 completely.",
        )
        evidence = []
        for key, label in (
            ("all_visits", b("전체", "All visits")),
            ("submitted", b("제출만", "Submitted only")),
        ):
            v = data[key]
            first, upper = [float(Fraction(v[k])) for k in ("first", "upper")]
            evidence.append(
                b(
                    f"{label} · AI {first:.2%}, 사람 상한 {upper:.2%}.",
                    f"{label} · AI {first:.2%}, human upper bound {upper:.2%}.",
                )
            )
        decision = (
            b("세 기준을 통과했습니다.", "All three criteria passed.")
            if data["criterion_met"]
            else b("일부 기준에 미달했습니다.", "At least one criterion failed.")
        )
        limit = b(
            "문제별로 작성한 프로그램과 외부 기록을 비교했습니다. ",
            "This compares per-task programs with archived attempts. ",
        )
    return b.finish(
        "research",
        title,
        summary,
        evidence,
        decision,
        limit + scope,
        b("채점표와 검증 조건을 함께 확인하세요.", "Read the criteria alongside the results."),
    )


def _learning(b, study, data, scope):
    from fractions import Fraction

    if study == "generalization":
        return b.finish(
            "research",
            b("고정된 프로그램으로 다시 푼 284문제", "A fixed library on 284 earlier misses"),
            b(
                "훈련 8/197, 평가 0/87로 두 묶음 모두 개선한다는 기준은 미달했습니다.",
                "Training 8/197, evaluation 0/87. The requirement to improve in both splits failed.",
            ),
            [b("기존 30개 정답은 모두 유지했습니다.", "All 30 classroom successes were retained.")],
            b(
                "훈련에서 세 후보까지 허용하면 9문제를 풀었습니다.",
                "Allowing three proposals solved nine training tasks.",
            ),
            b(
                "공개 문제이며 이전 단계의 실패는 알려져 있었습니다. ",
                "Public tasks with known prior failures. ",
            )
            + scope,
            b("새 코드를 작성한 별도 결과와 비교하세요.", "Compare with the separately generated programs."),
        )
    if study == "workshop":
        return b.finish(
            "research",
            b("AI가 문제마다 새 풀이를 쓴 결과", "New AI programs for a random sample"),
            b(
                "예시와 시험 입력을 본 AI가 추첨한 18문제에서 입력 22개를 모두 맞혔습니다.",
                "AI authors saw examples and queries and solved all 22 inputs across 18 randomly selected tasks.",
            ),
            [
                b(
                    "같은 문제에서 고정 풀이기는 1개를 완전히 풀었습니다.",
                    "The fixed library solved one of the same tasks.",
                )
            ],
            b(
                "AI가 새 코드를 쓰는 시간과 비용이 추가됩니다.",
                "Generating new code takes additional time and resources.",
            ),
            b("전체 284개의 성공률로 볼 수 없습니다. ", "Do not extrapolate the score to all 284 tasks. ")
            + scope,
            b("시험 입력을 가린 결과도 확인하세요.", "Inspect the separate demonstration-only study."),
        )
    if study == "bounds":
        return b.finish(
            "research",
            b("사람의 첫 정답률을 어디까지 알 수 있을까?", "Bounding the human first-answer rate"),
            b(
                "고정 프로그램은 기록이 있는 훈련 72문제와 평가 83문제 모두에서 평균이 사람 하한보다 낮았습니다.",
                "The fixed library fell below the human lower bound on average in both matched sets of 72 and 83 tasks.",
            ),
            [
                b(
                    "평가에서 프로그램 0%, 사람 43.18~68.69%였습니다.",
                    "Evaluation means were 0% for the program and 43.18–68.69% for people.",
                )
            ],
            b(
                "사람의 여러 제출 중 첫 답은 일부만 알 수 있습니다.",
                "Submission order is missing from the archive.",
            ),
            b("외부 자료의 입력별 비교입니다. ", "Input-level comparison on an external archive. ") + scope,
            b("미제출을 제외한 결과도 살펴보세요.", "Check the sensitivity to dropping empty visits."),
        )
    paired = study == "paired"
    solved = data["solved"]
    scores = []
    for key, label in (
        ("all_visits", b("미제출 포함", "All visits")),
        ("submitted", b("미제출 제외", "Submitted only")),
    ):
        values = data[key]
        rate, lo, hi = [float(Fraction(values[k])) for k in ("first", "lower", "upper")]
        scores.append(
            b(
                f"{label} · AI {rate:.2%}, 사람 {lo:.2%}~{hi:.2%}.",
                f"{label} · AI {rate:.2%}, human {lo:.2%}–{hi:.2%}.",
            )
        )
    return b.finish(
        "research",
        b("시험 입력도 보고 만든 풀이", "Programs written with query inputs")
        if paired
        else b("예시만 보고 만든 풀이", "Programs written from demonstrations alone"),
        b(f"24문제 중 {solved}개를 완전히 풀었습니다.", f"All inputs were correct for {solved} of 24 tasks."),
        scores,
        b("사전 기준을 모두 통과했습니다.", "All registered thresholds were met.")
        if data["criterion_met"]
        else b("사전 기준을 모두 충족하지는 못했습니다.", "At least one registered threshold failed."),
        b(
            "같은 공개 문제의 외부 기록과 문제별 코드를 비교했습니다. ",
            "Per-task programs compared with external records on the same public tasks. ",
        )
        + scope,
        b("두 조건과 각 문제의 답을 함께 살펴보세요.", "Inspect the answers in both conditions."),
    )


def _teaching(b, study, data, scope):
    if study == "teaming":
        lines = []
        for key, label in (
            ("amzbook", b("책 리뷰", "Books")),
            ("beer", b("맥주 리뷰", "Beer")),
            ("lsat", b("논리", "Logic")),
        ):
            stats = data["filter"]["families"][key]
            lines.append(
                b(
                    f"{label}에서 사람 {stats['human']:.2%}, 모델 {stats['model']:.2%}, 함께 {stats['team']:.2%}.",
                    f"{label} · human {stats['human']:.2%}, model {stats['model']:.2%}, team {stats['team']:.2%}.",
                )
            )
        return b.finish(
            "research",
            b("사람이 예측과 신뢰도를 본 효과", "People reviewing predictions and confidence"),
            b(
                "외부 연구의 판정 66,040건을 재분석했습니다. 세 과제 모두 도움을 받은 집단의 평균이 두 기준을 넘었습니다.",
                "In an external study of 66,040 decisions, the assisted group beat both baselines on average in all three tasks.",
            ),
            lines,
            b(
                "논리 문제에서는 모델이 맞고 사람이 틀린 경우도 240건입니다.",
                "On logic questions, 240 decisions missed answers the model got right.",
            ),
            b(
                "NODERA를 사용한 사람의 자료가 아닙니다. 서로 다른 집단을 비교했습니다. ",
                "Different groups in a study outside NODERA. ",
            )
            + scope,
            b(
                "직접 참여 실험에서 어떤 답을 바꾸는지 확인하세요.",
                "Check which answers people change in a live trial.",
            ),
        )
    if study == "apprentice":
        return b.finish(
            "research",
            b("AI가 글로 가르친 30가지 규칙", "Thirty lessons written by AI"),
            b(
                "예시를 본 AI가 남긴 글을 다른 AI가 코드로 옮겨 30문제 중 25개를 풀었습니다.",
                "Readers implemented written lessons and solved 25 of 30 selected tasks.",
            ),
            [
                b(
                    "훈련 13/15, 평가 12/15. 규칙을 바꿔 연결하면 0/30.",
                    "Training 13/15, evaluation 12/15. Rotating assignments yielded 0/30.",
                )
            ],
            b("다른 284문제에서는 0개를 풀었습니다.", "None of the 284 other tasks were solved."),
            b(
                "예시가 작은 과제를 골랐습니다. 협력의 인과 효과는 측정하지 않았습니다. ",
                "Selected for small examples. No causal estimate of cooperation. ",
            )
            + scope,
            b(
                "다섯 실패가 다음 시도에서 어떻게 달라졌는지 확인하세요.",
                "Compare the five misses with the second pass.",
            ),
        )
    return b.finish(
        "research",
        b("다음 AI가 고친 다섯 가지 풀이", "Five repairs by a later AI"),
        b(
            "두 번째 시도에서 다섯 실패를 모두 고치고 기존 정답 25개를 지켰습니다.",
            "The second pass repaired all five misses and kept the previous 25 successes.",
        ),
        [
            b(
                "수정한 다섯 문제의 시험 입력 8개를 모두 맞혔습니다.",
                "All 8 test inputs on the five revised tasks were correct.",
            )
        ],
        b(
            "다른 문제는 훈련 0/197, 평가 0/87입니다.",
            "Other tasks scored 0/197 in training and 0/87 in evaluation.",
        ),
        b(
            "실패 유형과 시험 입력을 본 뒤의 결과입니다. 첫 시도는 25/30입니다. ",
            "The reviser saw failure types and query inputs. First pass remains 25/30. ",
        )
        + scope,
        b("다른 문제에서도 풀리는지 따로 검증하세요.", "Test new tasks separately."),
    )


def _followup(b, study, data, scope):
    if study == "council":
        lines = []
        for key, label in (("training", b("훈련", "Training")), ("evaluation", b("평가", "Evaluation"))):
            block = data[key]["overall"]
            before, after = block["original"]["losses"], block["council"]["losses"]
            old, new = block["plurality_solved"], block["council"]["plurality_solved"]
            lines.append(
                b(
                    f"{label}에서 개인 정답 손실 {before}→{after}건, 집단 정답 {old}→{new}개.",
                    f"{label} lost {after} correct responses, down from {before}. Group hits rose from {old} to {new}.",
                )
            )
        return b.finish(
            "research",
            b("과반수의 답을 보호한 결과", "Protecting a strict majority"),
            b(
                "기존 자동 교체보다 개인 정답을 덜 잃고 사람 최빈 답보다 집단 정답이 늘었습니다.",
                "The rule lost fewer correct responses than the original override and beat human plurality in both splits.",
            ),
            lines,
            b(
                "항상 확장판을 쓰면 개인 정답률은 더 높았습니다.",
                "Always taking the extended proposal gave higher individual accuracy.",
            ),
            b("보관된 답을 다시 채점했습니다. ", "Previously scored archive. ") + scope,
            b("실제 참여자에게도 도움이 되는지 살펴보세요.", "Check whether live advice helps."),
        )
    if study == "novel":
        return b.finish(
            "research",
            b("네 규칙을 새 그림으로 확인하기", "Four rules on freshly generated puzzles"),
            b(
                "네 계열 모두 100문제씩 첫 답에 맞혔습니다.",
                "All four families scored 100 of 100 tasks on the first attempt.",
            ),
            [b("시험 입력 800개를 모두 맞혔습니다.", "All 800 query grids matched.")],
            b(
                "크기와 배치를 바꾸어도 같은 원리 안에서는 규칙이 통했습니다.",
                "The rules handled new layouts within the specified families.",
            ),
            b(
                "생성기와 풀이기가 같은 규칙 설명을 공유했습니다. ",
                "The generator and solver shared rule descriptions. ",
            )
            + scope,
            b("다른 출처의 문제 결과도 확인하세요.", "Read the external comparison as well."),
        )
    repair = study == "repertoire"
    return b.finish(
        "research",
        b("외부 문제를 다시 풀기", "Revisiting external misses")
        if repair
        else b("다른 출처의 그림 347문제", "347 tasks from another benchmark"),
        (
            b(
                "규칙 개발에 참고한 33개 중 23개를 풀었습니다.",
                "The new rules solved 23 of the 33 tasks examined during development.",
            )
            if repair
            else b(
                "기존 네 규칙을 추가해도 두 묶음에서 모든 입력을 맞힌 과제는 없었습니다.",
                "Neither solver completed a task on either split after overlap filtering.",
            )
        ),
        [
            b(
                "나머지 314개에서 모든 입력을 맞힌 과제는 0개입니다.",
                "Zero of the other 314 tasks were solved on all inputs.",
            )
            if repair
            else b(
                "훈련 233개와 평가 114개를 비교했습니다.", "We checked 233 training and 114 evaluation tasks."
            )
        ],
        b("다른 과제로의 전이 기준을 통과하지 못했습니다.", "The transfer test failed."),
        b("공개 문제에 대한 시험입니다. ", "Public benchmark. ") + scope,
        b("미공개 문제에서 재검증하세요.", "Test on fresh problems with unseen answers."),
    )


def _joint_study(b, study, data, scope):
    overall = data["training"]["overall"]
    if study == "partnership":
        h, p = overall["human_rate"], overall["partnership_rate"]
        good, bad = overall["corrections"], overall["regressions"]
        return b.finish(
            "research",
            b("사람의 첫 답을 바꿔 본 결과", "Replacing a person's first answer"),
            b(
                f"400문제의 첫 답 평균이 {h:.2%}에서 {p:.2%}로 올랐습니다.",
                f"Average accuracy on 400 tasks rose from {h:.2%} to {p:.2%}.",
            ),
            [
                b(
                    f"기록 4,736쌍에서 오답 {good}건을 고쳤고 정답 {bad}건을 잃었습니다.",
                    f"Of 4,736 recorded pairs, {good} were corrected and {bad} changed from right to wrong.",
                ),
                b(
                    "여러 사람의 최빈 답은 적용 전후 모두 88.50%였습니다.",
                    "Human plurality scored 88.50% with or without the rule.",
                ),
            ],
            b(
                "기존 프로그램이 답을 낸 70문제에서만 교체했습니다. 각 절반에서 기준을 넘었습니다.",
                "The original program replaced answers on 70 tasks. Both halves passed.",
            ),
            b(
                "과거 기록을 재생했습니다. 실시간 협업 효과는 모릅니다. ",
                "Archived responses cannot show how people would use live advice. ",
            )
            + scope,
            b("정답을 잃은 경우도 살펴보세요.", "Review where the rule discarded a correct answer."),
        )
    old, new = overall["base_first"], overall["extended_first"]
    solved = sum(item["first"] for item in data["recovery"])
    return b.finish(
        "research",
        b("놓친 그림 네 문제 다시 풀기", "Revisiting four missed puzzles"),
        b(
            f"예시를 보고 규칙을 추가한 뒤 첫 답에 {solved}/4개를 맞혔습니다.",
            f"Rules designed from the demonstrations solved {solved}/4 on the first attempt.",
        ),
        [
            b(
                f"별도 400문제에서 모든 입력을 첫 답에 맞힌 과제는 {old}개에서 {new}개로 늘었습니다.",
                f"On another 400 tasks, first guesses correct on every input rose from {old} to {new}.",
            ),
            b(
                "다섯 개의 추가 정답은 모두 별도 공간 규칙에서 나왔습니다.",
                "Separate spatial rules accounted for all five additional successes.",
            ),
        ],
        b(
            "네 문제에서 배운 규칙이 새 묶음에서도 통한다는 근거는 없습니다.",
            "The four targeted rules added no correct tasks on that split.",
        ),
        b("공개 문제를 이용한 결과입니다. ", "Public tasks were used. ") + scope,
        b("새 문제의 정답을 가린 채 다시 시험하세요.", "Retest on unseen problems with hidden answers."),
    )


def _human_comparison(b, study, data, scope):
    if study == "induction":
        first = data["first"]
        title = b("그림에서 규칙 찾기", "Inferring a rule from grids")
        summary = b(
            f"400문제의 첫 답 정답률은 프로그램 {first['machine_rate']:.2%}, 사람 평균 {first['human_rate']:.2%}였습니다.",
            f"First-answer accuracy on 400 tasks was {first['machine_rate']:.2%} for the solver and {first['human_rate']:.2%} for people.",
        )
        evidence = [
            b("답을 내지 못한 374문제도 오답으로 셌습니다.", "All 374 abstentions counted as misses."),
            b(
                "세 번 이내에 사람만 맞힌 문제는 372개, 프로그램만 맞힌 문제는 1개였습니다.",
                "Within three attempts, only people solved 372 tasks and only the solver solved one.",
            ),
        ]
        impact = b(
            "사람은 과제마다 한 명이라도 맞히면 해결한 것으로 셌습니다. 주 지표는 과제별 정답률의 평균입니다.",
            "For coverage, one correct person suffices. The primary comparison averages the human hit rate on each task.",
        )
        caution = b(
            "각 과제의 첫 시험 입력만 비교했습니다.", "Only the first test input per task was evaluated."
        )
    elif study == "alphabet":
        view = data["views"]["all"]
        title = b("알파벳 계산의 정확도", "Accuracy on alphabet arithmetic")
        summary = b(
            f"28,210번의 판단에서 프로그램은 모두 맞혔고 참가자 평균은 {view['human_mean_pct']:.2f}%였습니다.",
            f"The rule was correct on all 28,210 judgments. People averaged {view['human_mean_pct']:.2f}%.",
        )
        evidence = [
            b("91명의 최고 기록은 99.68%였습니다.", "The best of 91 completers scored 99.68%."),
            b(
                "처음 본 식만 비교하면 세 사람도 만점이었습니다.",
                "Three people also scored 100% on first presentations.",
            ),
        ]
        impact = b(
            "사람이 미리 작성한 규칙으로 계산했습니다.",
            "The program followed an explicit, hand-written rule.",
        )
        caution = b(
            "규칙을 알아내는 능력과 속도는 평가하지 않았습니다.", "This did not test rule discovery or speed."
        )
    else:
        followup = study == "refinement"
        result = data["vs_human"]["overall"] if followup else data["overall"]
        title = (
            b("경로 개선 후속 시험", "Route search follow-up")
            if followup
            else b("가장 짧은 경로 기록과 비교", "Comparing the shortest recorded routes")
        )
        summary = b(
            f"같은 배치의 최단 기록보다 {result['shorter']}개에서 짧고 {result['tied']}개에서 같고 {result['longer']}개에서 길었습니다.",
            f"Against the best recorded orders, {result['shorter']} routes were shorter, {result['tied']} tied and {result['longer']} were longer.",
        )
        evidence = [
            b(
                "여러 식별자가 시도한 배치는 6개였습니다.",
                "Only six layouts had more than one participant identifier.",
            ),
            b(
                "기존 경로 도구는 여섯 배치 중 두 곳에서 앞섰습니다.",
                "The original planner won on two of six layouts.",
            )
            if followup
            else b(
                "각각 세 개로 나눈 두 묶음 모두 과반을 넘지 못했습니다.",
                "Neither three-layout half cleared the majority threshold.",
            ),
        ]
        impact = (
            b(
                "같은 배치를 다시 쓴 탐색적 후속 시험입니다.",
                "This exploratory follow-up reused the same layouts.",
            )
            if followup
            else b(
                "기존 자료를 더 엄격한 기준으로 다시 비교했습니다.",
                "The same archive was evaluated with a stricter reference.",
            )
        )
        caution = b(
            "이동 거리만 비교했습니다. 실제 게임에는 시간도 중요했습니다.",
            "This measures distance. The game also rewarded speed.",
        )
    return b.finish(
        "research",
        title,
        summary,
        evidence,
        impact,
        caution + " " + scope,
        b(
            "세 전용 도구의 결과로 일반 지능의 우위를 판단할 수 없습니다.",
            "These specialist results cannot establish superiority in general intelligence.",
        ),
    )


def _transfer_brief(b, data, scope):
    records = data["series"]
    labels = {
        "north": b("북반구 기온", "Northern Hemisphere temperature"),
        "south": b("남반구 기온", "Southern Hemisphere temperature"),
        "atlantic": b("대서양 허리케인 수", "Atlantic hurricane counts"),
    }
    for key, name in labels.items():
        unit = b("개", " hurricanes") if key == "atlantic" else "°C"
        for period in records[key]["blocks"]:
            fixed = period["fixed_windows"]
            errors = [
                f"{v:.4f}{unit}" for v in (period["coordinator_mae"], fixed["1"]["mae"], fixed["30"]["mae"])
            ]
            b.detail(
                f"{name} · {period['first_year']}–{period['last_year']}",
                b(
                    f"평균 절대 오차는 선택 방식 {errors[0]}, 전년도 값 {errors[1]}, 30년 평균 {errors[2]}입니다.",
                    f"Mean absolute errors were {errors[0]} for selection, {errors[1]} for last year and {errors[2]} for the 30-year mean.",
                ),
            )
    return b.finish(
        "research",
        b("지난 10년의 오차로 예측법을 고른 결과", "Choosing forecasts from ten years of past errors"),
        b(
            "세 자료를 두 기간씩 평가했습니다. 여섯 구간 모두 기준에 미달했습니다(0/6).",
            "Across three historical series and two periods each, 0/6 comparisons passed.",
        ),
        [
            b(
                "두 반구의 기온은 두 기간 모두 전년도 값을 쓸 때 평균 절대 오차가 더 작았습니다.",
                "For both hemispheres, last year's temperature had lower mean absolute error in both periods.",
            ),
            b(
                "대서양 허리케인 수는 두 기간 모두 30년 평균이 더 정확했습니다.",
                "For Atlantic hurricane counts, the 30-year mean was more accurate in both periods.",
            ),
        ],
        b(
            "각 구간에서 두 기준 방식보다 모두 오차가 작아야 했습니다.",
            "Selection had to beat both fixed methods in every period.",
        ),
        b(
            "수정된 과거 기록을 사용했습니다. 미래 예측의 정확도를 보장할 수 없습니다. ",
            "This replay used revised historical records. It cannot establish future accuracy. ",
        )
        + scope,
        b(
            "자료별로 관측 방법이 바뀐 시기를 확인하세요.",
            "Check when observation methods changed in each series.",
        ),
    )


def _research(b, status):
    """Share recomputed counts only, never source metadata, measurements, IDs or the notebook."""
    studies = status["studies"]
    _check(studies and status["outcome"] != "planned")
    pairs, wins, ties, losses = (
        sum(s[key] for s in studies) for key in ("pairs", "improved", "tied", "worse")
    )
    _check(wins + ties + losses == pairs)
    results = Counter(s["result"] for s in studies)
    support, opposition, uncertain = (results[key] for key in ("supports", "opposes", "inconclusive"))
    _check(support + opposition + uncertain == len(studies))
    b.detail(
        b("한 쌍을 비교하는 방법", "How pairs were scored"),
        b(
            "계획에서 정한 방향으로 후보 조건의 값이 달라지면 1승, 같으면 동점, 반대 방향이면 1패로 셌습니다.",
            "A win means the candidate moved in the planned direction relative to its matched control. Equal values tied. A change in the opposite direction counted as a loss.",
        ),
    )
    b.detail(
        b("회차별 판정 기준", "How each batch was assessed"),
        b(
            "전체 횟수에는 동점을 포함했습니다. 각 회차에서는 동점을 뺀 양측 부호 검정이 보정된 기준을 통과하고 평균 차이의 방향도 일치해야 우세로 판정했습니다.",
            "The totals include ties. Each batch excluded ties from its two-sided sign test. A decision required both the adjusted threshold and a mean difference in the same direction.",
        ),
    )
    return b.finish(
        "research",
        b("두 조건을 짝지어 비교한 연구 결과", "How did the candidate compare with the control?"),
        b(
            f"총 {len(studies)}회에 걸쳐 {pairs:,}쌍을 비교했습니다. 후보 조건을 기준으로 {wins:,}승, {ties:,}동점, {losses:,}패입니다.",
            f"Across {_plural(len(studies), 'batch', 'batches')} and {_plural(pairs, 'pair')}, the candidate recorded {_plural(wins, 'win')}, {_plural(ties, 'tie')} and {_plural(losses, 'loss', 'losses')}.",
        ),
        [
            b(
                f"회차별 판정은 후보 조건 우세 {support}회, 대조 조건 우세 {opposition}회, 판단 보류 {uncertain}회였습니다.",
                f"The candidate was favoured in {_plural(support, 'batch', 'batches')}, the control in {opposition}, and {uncertain} remained inconclusive.",
            ),
            b(
                "승패는 미리 정한 개선 방향을 따릅니다. 동점은 전체 비교 횟수에 포함했습니다.",
                "Wins follow the planned direction of improvement. Ties count towards the total.",
            ),
        ],
        b(
            "전체 승패와 회차별 판정을 함께 보면 반복한 결과가 엇갈리는지 확인할 수 있습니다.",
            "Compare the totals with the batch decisions to see whether repeated tests agree.",
        ),
        b(
            "등록한 두 조건의 차이만 평가했습니다. 계산이 기록과 일치해도 관측값이 정확한지, 다른 환경에서도 같은 결과가 나올지는 알 수 없습니다.",
            "Only the registered contrast was evaluated. Matching the recorded calculations cannot establish that the observations are accurate or that the findings generalize to other settings.",
        ),
        b(
            "새 관측값으로 같은 비교를 반복하고 불리하거나 불분명한 결과도 남겨 주세요.",
            "Repeat with new observations and retain adverse and inconclusive results.",
        ),
    )


# Reuse the same budget, continuity and count checks for a single frontier and a study.
_FRONTIER_COUNTS = ("solved", "new", "longest", "probes", "cross", "rejected")
_BRUSHES_EN = (
    "turn right",
    "mirror horizontally",
    "shift rows",
    "wave columns",
    "reverse alternate rows",
    "rotate quadrants",
    "interleave columns",
    "shift centre columns",
)


def _settings(row):
    return (_int(row["societies"], 1, 32), _int(row["budget"], 1, 4096), _int(row["total"], 1, 64))


def _frontier_row(row, previous, settings):
    societies, budget, total = settings
    g = _int(row["generation"], 1, 256)
    _check(g == previous.get("generation", 0) + 1)
    for arm in _ARMS:
        raw = row[arm]
        solved, new, longest, probes, cross, rejected = (_int(raw[k]) for k in _FRONTIER_COUNTS)
        start = previous[arm]["solved"] if previous and arm != "reset" else 0
        _check(solved == start + new <= total and probes == societies * budget and new + rejected <= probes)
        _check(2 <= longest <= 65536 if solved else longest == 0)
        _check(cross <= new and (not cross or (arm == "shared" and societies > 1 and g > 1)))
        _check("distinct" not in raw or _int(raw["distinct"]) <= probes)
        if g == 1:
            _check(all(raw[k] == row["shared"][k] for k in _FRONTIER_COUNTS))
    return [row[k]["solved"] for k in _ARMS]


def _generation(b, g, scores, mean=False):
    s, i, r = (f"{v:.2f}" if mean else str(v) for v in scores)
    b.detail(
        b(f"{g}세대", f"Generation {g}"),
        b(
            f"해결한 과제 수는 공유 {s}개, 독립 {i}개, 초기화 {r}개입니다.",
            f"Tasks solved with sharing {s}, own tools only {i}, and a fresh start {r}.",
        ),
    )


def _canvas(item):
    _check(isinstance(item, str) and re.fullmatch("[0-3]{64}", item))


def _tools(b, data, timeline, societies, total):
    _canvas(data["input"])
    if data.get("tapestry") is not None:
        _canvas(data["tapestry"])
    labels, steps = {}, {}
    _check(isinstance(data["primitives"], list) and len(data["primitives"]) == 8)
    for i, item in enumerate(data["primitives"], 1):
        key = f"p{i}"
        _check(item["id"] == key)
        labels[key] = b(loom.BRUSHES[i - 1][0], _BRUSHES_EN[i - 1])
        steps[key] = 1
    tools = data["tools"]
    _check(isinstance(tools, list) and len(tools) <= total)
    for item in [*data["primitives"], *tools]:
        _canvas(item["output"])
        if "order" in item:
            order = item["order"]
            _check(
                isinstance(order, list)
                and len(order) == 64
                and {_int(v, 0, 63) for v in order} == set(range(64))
            )
            _check("".join(data["input"][i] for i in order) == item["output"])
    found, cross, longest = Counter(), Counter(), Counter()
    last = 1
    for tool in tools:
        match = re.fullmatch(r"t([1-9][0-9]?)", tool["id"])
        _check(match and int(match[1]) <= total and tool["id"] not in labels)
        name = f"T{int(match[1])}"
        g = last = _int(tool["generation"], last, len(timeline))
        city = _int(tool["society"], 1, societies)
        left, right = tool["left"], tool["right"]
        length = _int(tool["steps"], 2, 65536)
        _check(length == steps[left] + steps[right] and type(tool["cross"]) is bool)
        labels[tool["id"]], steps[tool["id"]] = name, length
        found[g] += 1
        cross[g] += tool["cross"]
        longest[g] = max(longest[g], length)
        tag = (
            b("다른 문명에서 물려받은 도구를 썼습니다.", "It used a tool inherited from another society.")
            if tool["cross"]
            else ""
        )
        b.detail(
            b(f"{g}세대 · 문명 {city} · {name}", f"Generation {g} · Society {city} · {name}"),
            b(
                f"대표 설계도는 {labels[left]} → {labels[right]} 순서입니다. 기본 동작 {length:,}단계입니다.",
                f"The representative recipe applies {labels[left]} then {labels[right]}, totalling {length:,} basic steps.",
            )
            + (" " + tag if tag else ""),
        )
    peak = 0
    for row in timeline:
        g, counts = row["generation"], row["shared"]
        peak = max(peak, longest[g])
        _check((found[g], cross[g], peak) == (counts["new"], counts["cross"], counts["longest"]))
    return sum(cross.values())


def _frontier(b, data):
    settings = _settings(data)
    societies, budget, total = settings
    gens = _int(data["generations"], 1, 256)
    rows = data["timeline"]
    _check(isinstance(rows, list) and len(rows) == gens)
    previous = {}
    for row in rows:
        s, i, r = _frontier_row(row, previous, settings)
        _generation(b, row["generation"], (s, i, r))
        previous = row
    cross = _tools(b, data, rows, societies, total)
    if s == i:
        effect = b(
            "공유와 독립이 같은 수의 과제를 풀었습니다.",
            "Sharing and local inheritance solved the same number of tasks.",
        )
    else:
        effect = b(
            f"공유한 쪽이 자기 도구만 물려받은 쪽보다 {abs(s - i)}개 {'더' if s > i else '덜'} 풀었습니다.",
            f"Sharing solved {abs(s - i)} {'more' if s > i else 'fewer'} {'task' if abs(s - i) == 1 else 'tasks'} than keeping only local tools.",
        )
    return b.finish(
        "frontier",
        b("발명 도구를 공유하면 어떤 차이가 날까요?", "What changed when societies shared tools?"),
        b(
            f"{gens}세대가 끝날 때 그림 변환 과제 {total}개 중 공유 {s}개, 독립 {i}개, 초기화 {r}개를 풀었습니다.",
            f"By generation {gens}, sharing solved {s} of {total} picture tasks, local inheritance {i} and starting fresh {r}.",
        ),
        [
            b(
                f"세 조건 모두 문명 {societies}곳에 세대마다 각각 {budget:,}회씩 탐색 기회를 줬습니다.",
                f"All three conditions gave each of the {_plural(societies, 'society', 'societies')} {_plural(budget, 'attempt')} per generation.",
            ),
            b(
                f"공유 도구 중 {cross}개는 다른 문명이 앞선 세대에 만든 도구를 조합했습니다.",
                f"{_plural(cross, 'shared invention')} used earlier tools from another society.",
            ),
            effect,
        ],
        b(
            "수업에서는 두 도구를 어떤 순서로 쓰면 목표 그림이 될지 먼저 추측하고, 설계도를 열어 확인해 보세요.",
            "In class, ask learners to predict which two tools could make the target picture, then reveal the recipe.",
        )
        if s
        else b(
            "수업에서는 기본 동작 두 개를 고르고 적용 순서를 바꿨을 때 그림이 어떻게 달라질지 예측해 보세요.",
            "In class, reverse the order of two basic operations and ask learners to predict the picture.",
        ),
        b(
            "한 번의 실험입니다. 설계도가 길수록 효율이 높다는 뜻은 아닙니다.",
            "This is one run. Longer recipes need not be more efficient.",
        ),
        b(
            "시작 조건을 바꿔 공유 쪽이 뒤처지는 경우도 세어 보세요.",
            "Repeat with different starting conditions and count how often sharing falls behind.",
        ),
    )


def _frontier_study(b, rows, headers):
    _check(headers == {"seed", "generation", "societies", "budget", "total", "arm", *_FRONTIER_COUNTS})
    n = wins = losses = prev_seed = 0
    settings = generations = None
    totals = Counter()
    for seed, suite in groupby(rows, key=lambda row: _integer(row["seed"])):
        _check(seed > prev_seed)
        prev_seed = seed
        previous = {}
        for g, group in groupby(suite, key=lambda row: _integer(row["generation"])):
            row = {"generation": g}
            for entry in group:
                arm = entry.pop("arm")
                _check(arm in _ARMS and arm not in row)
                values = {k: _integer(v) for k, v in entry.items()}
                settings = settings or _settings(values)
                _check(settings == _settings(values))
                row[arm] = values
            s, i, r = _frontier_row(row, previous, settings)
            totals.update({(g, k): v for k, v in zip(_ARMS, (s, i, r), strict=True)})
            previous = row
        generations = generations or g
        _check(generations == g)
        wins += s > i
        losses += s < i
        n += 1
    _check(n)
    for g in range(1, generations + 1):
        scores = [totals[g, k] / n for k in _ARMS]
        _generation(b, g, scores, True)
    s, i, r = scores
    societies, budget, total = settings
    return b.finish(
        "frontier_study",
        b("여러 출발점에서 비교한 발명 성과", "Tool sharing across starting conditions"),
        b(
            f"시작 조건 {n:,}개를 비교했습니다. {g}세대 말 공유와 독립의 평균 차이는 {_signed(s - i)}개입니다.",
            f"Across {n:,} starting conditions, the mean gap at generation {g} was {_signed(s - i)} tasks for sharing versus local inheritance.",
        ),
        [
            b(
                f"{total}개 과제 중 공유는 평균 {s:.2f}개, 독립은 {i:.2f}개, 초기화는 {r:.2f}개를 풀었습니다.",
                f"Of {total} tasks, sharing averaged {s:.2f}, local inheritance {i:.2f} and starting fresh {r:.2f}.",
            ),
            b(
                f"공유 쪽이 앞선 경우 {wins:,}회, 동점 {n - wins - losses:,}회, 뒤진 경우 {losses:,}회입니다.",
                f"Sharing beat local inheritance {wins:,} times, tied {n - wins - losses:,} times and lost {losses:,} times.",
            ),
            b(
                f"문명 {societies}곳에 매 세대 각각 {budget:,}회씩 탐색 기회를 줬습니다.",
                f"Every condition gave each of the {_plural(societies, 'society', 'societies')} {_plural(budget, 'attempt')} per generation.",
            ),
        ],
        b(
            "팀의 도구 공유 방식을 시험할 때, 팀별 작업 시간을 같게 두고 공유가 오히려 손해였던 경우도 따로 기록해 보세요.",
            "For a team pilot, give groups equal time and record cases where a shared library costs more time than it saves.",
        ),
        b(
            "같은 그림 변환 과제의 결과입니다. 다른 종류의 문제까지 일반화하기 어렵습니다.",
            "The results apply to these picture transformations. Other tasks could give different results.",
        ),
        b(
            "탐색 예산을 줄여 공유와 독립의 차이가 유지되는지 확인해 보세요.",
            "Reduce the search budget and check whether the gap persists.",
        ),
    )


# The founder generation has no predecessor. Its forecasts never enter transfer gaps.
_PERIODS = ("early", "overall")
_CULTURE = ("accepted", "retired", "inherited", "new_works", "remixes")
_OUTCOMES = ("eligible", "mean_gap_pp", "wins", "ties", "losses")


def _outcome(record, possible):
    eligible = _int(record["eligible"], 0, possible)
    wins, ties, losses = (_int(record[k]) for k in ("wins", "ties", "losses"))
    _check(wins + ties + losses == eligible)
    gap = record["mean_gap_pp"]
    if not eligible:
        _check(gap is None)
    else:
        _number(gap)
        _check((wins or gap <= 0) and (losses or gap >= 0))
    return gap


def _culture(row):
    for key in _CULTURE:
        _int(row[key])
    _check(row["remixes"] <= row["new_works"])


def _civil_details(b, data, gens, paired):
    timeline = data["timeline"]
    expected = sorted(set(range(1, min(5, gens + 1))) | set(range(max(1, gens - 3), gens + 1)))
    _check(isinstance(timeline, list) and len(timeline) == len(expected))
    negative = []
    for g, row in zip(expected, timeline, strict=True):
        _check(g == _int(row["generation"]))
        _culture(row)
        a, d, h, n, r = (row[k] for k in _CULTURE)
        gap = row["early_gap_pp"]
        if gap is not None:
            _check(g > 1 and paired)
            if _number(gap) < 0:
                negative.append((gap, g))
        detail = b(
            f"규칙 {h}개를 물려받고 {a}개를 채택하고 {d}개를 폐기했습니다. 새 작품 {n:,}개 중 답가는 {r:,}개입니다.",
            f"Rules inherited {h}, adopted {a}, retired {d}. Of {n:,} new works, {r:,} reworked inherited pieces.",
        )
        if gap is not None:
            detail += b(f" 초반 예측 차이는 {b.gap(gap)}입니다.", f" Early accuracy gap {b.gap(gap)}.")
        b.detail(b(f"{g}세대", f"Generation {g}"), detail)
    states = {
        "accepted": b("채택", "adopted"),
        "rejected": b("기각", "rejected"),
        "retired": b("폐기", "retired"),
    }
    discoveries = data["discoveries"]
    _check(isinstance(discoveries, list) and len(discoveries) <= 48)
    for rule in discoveries:
        g = _int(rule["generation"], 1, gens)
        _check(rule["condition"] in data["conditions"])
        state = states[rule["state"]]
        _check(re.fullmatch(r"[0-3]{2}", rule["word"]) and rule["word"][0] < rule["word"][1])
        low, high = map(int, rule["word"])
        if _int(rule["meaning"], 0, 1):
            low, high = high, low
        trials = _int(rule["trials"], 1, 12)
        support = _int(rule["support"], 0, trials)
        roots = _int(rule["roots"], 1, trials)
        if rule["condition"] == "inherit":
            b.detail(
                b(f"{g}세대 · 기호 해석 {state}", f"Generation {g} · Rule {state}"),
                b(
                    f"낮은 수위의 기호는 {low}, 높은 수위의 기호는 {high}입니다. {roots}개 계보가 검증한 예측 {trials}건 중 {support}건을 맞혔습니다.",
                    f"Read {low} as low water and {high} as high water. Across {roots} witness lineages, {support} of {trials} forecasts were correct.",
                ),
            )
    return min(negative) if negative else None


def _civilization(b, data):
    gens = _int(data["generations"], 1)
    paired = data["paired"]
    _check(type(paired) is bool and _int(data["early_turns"]) == 24)
    modes = {"inherit", "reset"} if paired else {"inherit"}
    _check(set(data["conditions"]) == modes and _int(data["runs"]) == len(modes) * gens)
    for mode in modes:
        record = data["conditions"][mode]
        _check(_int(record["runs"]) == gens)
        _culture(record)
        _check(_int(record["hits"]) <= _int(record["trials"]))
    totals = data["conditions"]["inherit"]
    a, d, _, n, r = (totals[k] for k in _CULTURE)
    early, overall = (data["transfer"][k] for k in _PERIODS)
    gaps = []
    for period in (early, overall):
        _check(_int(period["pairs"]) == (gens - 1 if paired else 0))
        gaps.append(_outcome(period, period["pairs"]))
    first, all_turns = gaps
    dip = _civil_details(b, data, gens, paired)
    evidence = [
        b(
            f"계승 조건에서 규칙 {a:,}개를 채택하고 {d:,}개를 폐기했습니다.",
            f"The inheriting group adopted {a:,} rules and retired {d:,}.",
        ),
        b(
            f"새 작품 {n:,}개 중 {r:,}개는 물려받은 작품을 바꿔 만든 답가입니다.",
            f"Of {n:,} new works, {r:,} reworked inherited pieces.",
        ),
    ]
    if all_turns is None:
        summary = b(
            f"{gens:,}세대를 관찰했습니다. 초기화 조건과 비교할 수 있는 후속 세대가 없습니다.",
            f"Across {gens:,} generations, there were no scored descendant pairs to compare with a fresh start.",
        )
        impact = b(
            "수업에서는 옛 규칙을 채택하고 폐기한 근거를 찾아보세요. 이 기록만으로 계승 효과를 판단하기는 어렵습니다.",
            "Ask learners what evidence justified each rule change. The record alone cannot establish a benefit from inheritance.",
        )
        next_step = b(
            "초기화 조건과 함께 두 세대 이상 실행해 양쪽의 예측을 채점해 보세요.",
            "Run at least two generations with a fresh-start control and score both groups.",
        )
    else:
        count = overall["eligible"]
        summary = b(
            f"후속 세대 {count:,}쌍에서 계승 쪽의 수위 예측 적중률은 초기화 대비 평균 {b.gap(all_turns)}입니다.",
            f"Across {_plural(count, 'descendant pair')}, the mean river forecast accuracy gap was {b.gap(all_turns)} for inheritance versus starting fresh.",
        )
        if first is not None:
            evidence.insert(
                0,
                b(
                    f"각 세대 첫 24턴의 평균 차이는 {b.gap(first)}입니다.",
                    f"The mean gap in the first 24 turns was {b.gap(first)}.",
                ),
            )
        if dip:
            gap, g = dip
            loss = _signed(gap).lstrip("-")
            evidence.insert(
                0,
                b(
                    f"{g}세대 초반에는 계승 쪽의 적중률이 {loss}%p 낮았습니다.",
                    f"Early in generation {g}, inheritance trailed by {loss} pp.",
                ),
            )
        else:
            wins, losses = overall["wins"], overall["losses"]
            evidence.append(
                b(
                    f"전체 턴에서 계승 쪽이 앞선 세대는 {wins:,}개, 뒤진 세대는 {losses:,}개입니다.",
                    f"Over full generations, inheritance led in {_plural(wins, 'pair')} and trailed in {_plural(losses, 'pair')}.",
                )
            )
        impact = b(
            "팀 인수인계 연습에서 옛 규칙마다 최근 사례를 하나 붙이고, 어떤 결과가 나오면 규칙을 폐기할지 정해 보세요.",
            "For a team handover exercise, test each inherited rule on a recent case and agree on what would retire it.",
        )
        next_step = b(
            "기호의 뜻이 바뀔 때 옛 규칙을 얼마나 빨리 폐기하는지 확인해 보세요.",
            "Reverse the symbols and check how quickly outdated rules are retired.",
        )
    return b.finish(
        "civilization",
        b("앞 세대의 지식과 작품은 도움이 됐을까요?", "Did inherited rules and art help?"),
        summary,
        evidence,
        impact,
        b(
            "같은 계보의 세대는 서로 영향을 줍니다. 규칙과 작품의 효과는 분리할 수 없습니다.",
            "Generations are linked. The effects of rules and art cannot be separated here.",
        ),
        next_step,
    )


def _civilization_study(b, rows, headers):
    expected = {"founder_seed", "generations", "agents", "turns", "shift_at"}
    expected.update(f"{p}_{k}" for p in _PERIODS for k in _OUTCOMES)
    expected.update(f"{m}_{k}" for m in ("inherit", "reset") for k in _CULTURE)
    _check(headers == expected)
    prev = n = retired = new = remixes = 0
    settings = None
    eligible, sums, losses, pairs = Counter(), Counter(), Counter(), Counter()
    for row in rows:
        seed = _integer(row["founder_seed"])
        _check(seed > prev)
        prev = seed
        g, agents, turns = (_int(_integer(row[k]), 1) for k in ("generations", "agents", "turns"))
        shift = _int(_integer(row["shift_at"]), 2, g) if row["shift_at"] else None
        current = (g, agents, turns, shift)
        settings = settings or current
        _check(settings == current)
        for p in _PERIODS:
            block = {k: _integer(row[p + "_" + k]) for k in ("eligible", "wins", "ties", "losses")}
            token = row[p + "_mean_gap_pp"]
            block["mean_gap_pp"] = _decimal(token) if token else None
            gap = _outcome(block, g - 1)
            if gap is not None:
                eligible[p] += 1
                sums[p] += gap
                losses[p] += block["losses"]
                pairs[p] += block["eligible"]
        for mode in ("inherit", "reset"):
            totals = {k: _integer(row[mode + "_" + k]) for k in _CULTURE}
            _culture(totals)
            if mode == "inherit":
                retired += totals["retired"]
                new += totals["new_works"]
                remixes += totals["remixes"]
        n += 1
    _check(n)
    means = {p: sums[p] / eligible[p] if eligible[p] else None for p in _PERIODS}
    for p, label in (("early", b("첫 24턴", "First 24 turns")), ("overall", b("전체 턴", "All turns"))):
        b.detail(
            label,
            b(
                f"시작 조건 {eligible[p]:,}개에서 후속 세대 {pairs[p]:,}쌍을 비교했습니다. 계승 쪽이 뒤진 경우는 {losses[p]:,}회입니다.",
                f"{pairs[p]:,} scored pairs across {eligible[p]:,} starting conditions. Inheritance trailed in {losses[p]:,} pairs.",
            ),
        )
    b.detail(
        b("물려받은 작품의 변화", "Reworking older art"),
        b(
            f"계승 조건의 새 작품 {new:,}개 중 물려받은 작품을 바꾼 답가는 {remixes:,}개입니다.",
            f"In inheriting groups, {remixes:,} of {new:,} new works reworked inherited pieces.",
        ),
    )
    change = (
        b(f"{shift}세대부터 기호의 뜻이 바뀌었습니다.", f"Symbol meanings reversed in generation {shift}.")
        if shift
        else b("기호의 뜻은 유지됐습니다.", "Symbol meanings stayed constant.")
    )
    early, overall = (b.gap(means[p]) for p in _PERIODS)
    return b.finish(
        "civilization_study",
        b("여러 계보에서 본 지식의 계승", "Inheritance across lineages"),
        b(
            f"시작 조건 {n:,}개에서 각 {g:,}세대를 관찰했습니다. {change}",
            f"We followed {n:,} starting conditions for {g:,} generations each. {change}",
        ),
        [
            b(
                f"계승과 초기화의 후속 세대 적중률 차이 평균은 첫 24턴 {early}, 전체 {overall}입니다.",
                f"Mean descendant accuracy gaps for inheritance versus reset were {early} in the first 24 turns and {overall} overall.",
            ),
            b(
                f"계승 조건에서 규칙 {retired:,}개를 폐기했습니다.",
                f"Inheriting groups retired {retired:,} rules.",
            ),
            b(
                f"초반을 비교한 {pairs['early']:,}쌍 중 {losses['early']:,}쌍은 계승 쪽이 뒤졌습니다.",
                f"Inheritance trailed early in {losses['early']:,} of {pairs['early']:,} scored pairs.",
            )
            if pairs["early"]
            else b(
                "비교할 초반 예측이 없어 계승 효과를 판단할 수 없습니다.",
                "There were no early pairs to measure an inheritance effect.",
            ),
        ],
        b(
            "실험을 설계할 때 규칙이 바뀐 직후의 점수와 적응한 뒤의 점수를 따로 기록하세요. 전체 평균에 가려진 손실을 찾을 수 있습니다.",
            "When planning a trial, score the period just after a rule change separately. A full-run average can hide early losses.",
        ),
        b(
            "시작 조건별 평균에 같은 비중을 뒀습니다. 규칙과 작품의 개별 효과는 알 수 없습니다.",
            "Each eligible lineage has equal weight. The effects of rules and art are mixed.",
        ),
        b(
            "기호의 뜻이 유지된 경우와 바뀐 경우를 같은 세대끼리 비교해 보세요.",
            "Compare matching generations under stable and reversed symbol meanings.",
        ),
    )


def _score(success, total, rate):
    _check(_int(success) <= _int(total))
    _check(_number(rate, 0, 1) == success / total if total else rate is None)
    return success, total


def _ratio(b, success, total):
    return (
        f"{success:,}/{total:,} ({success / total:.2%})" if total else b("채점 없음", "no scored forecasts")
    )


def _replay(b, actual, shuffled, n):
    if not n:
        return b(
            "기호 수신 뒤에 채점한 예측이 없어 섞은 기호와 비교할 수 없습니다.",
            "No scored forecasts followed a signal, so the symbol comparison is unavailable.",
        )
    gap = b.gap(100 * (actual - shuffled) / n)
    return b(
        f"같은 예측 {n:,}건을 다시 시험해 원래 기호로 {actual:,}건, 섞은 기호로 {shuffled:,}건을 맞혔습니다. 차이는 {gap}입니다.",
        f"Of {n:,} matched replays, original symbols got {actual:,} right and shuffled symbols {shuffled:,}, a gap of {gap}.",
    )


_SERVICE_NAMES = (
    "Memory cleanup",
    "Repeated failures",
    "Counterexamples",
    "Past decisions",
    "Model changes",
    "Imagined trials",
    "Signal agreement",
    "Missing conditions",
    "Shared experience",
    "Reminders",
    "Works and listening",
    "Forks and letters",
    "Signals",
)


def _world(b, data):
    policy, condition = data["policy"], data["condition"]
    _check(policy in _POLICIES and condition in _CONDITIONS and data["reason"] in _STOPS)
    turns, spent, remaining = (_int(data[k]) for k in ("last_turn", "spent", "remaining"))
    _check(_int(data["base_cost"]) + sum(_int(v["cost"]) for v in data["services"].values()) == spent)
    _check(set(data["services"]) == set(metrics.SERVICES))
    used = 0
    for sid, ko, en in zip(metrics.SERVICES, metrics._NAMES, _SERVICE_NAMES, strict=True):
        item = data["services"][sid]
        calls = _int(item["uses"])
        cost = _int(item["cost"])
        _check(_int(item["users"]) <= calls and type(item["enabled"]) is bool)
        _check(item["enabled"] or calls == cost == 0)
        used += calls > 0
        b.detail(
            b(ko, en),
            b(f"{calls:,}회 사용해 {cost:,}점을 썼습니다.", f"Uses {calls:,}. Points spent {cost:,}.")
            if item["enabled"]
            else b("이 실행에서는 사용할 수 없었습니다.", "Disabled in this run."),
        )

    def score(item):
        return _score(item["numerator"], item["denominator"], item["rate"])

    overall, sky, river = (score(data["predictions"][k]) for k in ("overall", "sky", "river"))
    _check(overall == (sky[0] + river[0], sky[1] + river[1]))
    signal = data["signals"]
    a, n = score(signal["actual"])
    s, m = score(signal["shuffled"])
    _check(n == m <= _int(signal["delivered"]) and n <= overall[1])
    _check(
        math.isclose(_number(signal["delta"], -1, 1), (a - s) / n, abs_tol=1e-12)
        if n
        else signal["delta"] is None
    )
    works = _int(data["works"]["count"])
    listens = _int(data["works"]["listens"])
    mode = {
        "base": b("기본", "standard"),
        "shuffle": b("기호 무작위화", "randomized symbols"),
        "solo": b("단독 탐색", "solo"),
    }[condition]
    b.detail(
        b("예측 환경", "Forecast setting"),
        b(
            f"{mode} 조건에서 하늘의 빛은 {_ratio(b, *sky)}, 강의 수위는 {_ratio(b, *river)}입니다.",
            f"Mode · {mode}. Sky brightness {_ratio(b, *sky)}. Water level {_ratio(b, *river)}.",
        ),
    )
    b.detail(
        b("예산과 작품", "Budget and works"),
        b(
            f"{spent:,}점을 쓰고 {remaining:,}점이 남았습니다. 작품 {works:,}개를 만들고 {listens:,}회 감상했습니다.",
            f"Points spent {spent:,}, remaining {remaining:,}. New works {works:,}, listens {listens:,}.",
        ),
    )
    scripted = policy == "t18"
    return b.finish(
        "world",
        b("T18 · 13개 서비스를 따라가는 시연", "T18 · A scripted tour of 13 services")
        if scripted
        else b("한 세계의 예측 기록", "Forecasts in one world"),
        b(
            f"{turns:,}턴 동안 13개 서비스 중 {used}개를 사용했습니다. 전체 예측 결과는 {_ratio(b, *overall)}입니다.",
            f"Across {turns:,} turns, agents used {used} of 13 services. Overall forecast results · {_ratio(b, *overall)}.",
        ),
        [
            b(
                f"행동에 {spent:,}점을 쓰고 {remaining:,}점이 남았습니다.",
                f"Agents spent {spent:,} points and had {remaining:,} left.",
            ),
            _replay(b, a, s, n),
        ],
        b(
            "수업에서 같은 기호를 수위 예측에 쓸 때와 작품의 재료로 쓸 때 각각 무엇을 평가해야 할지 토론해 보세요.",
            "Ask a class how they would judge the same symbols as forecasting clues and as the material for a work of art.",
        )
        if scripted
        else b(
            "예측 모델을 점검할 때 하늘과 강을 따로 채점해 보세요. 전체 적중률에 가려진 약점을 찾는 방법입니다.",
            "When evaluating a predictor, score sky and river separately to look for weaknesses hidden by the overall rate.",
        ),
        b(
            "행동을 미리 정했으므로 AI가 스스로 고른 기능의 효과는 알 수 없습니다.",
            "Actions were prescribed. This cannot measure the value of independently chosen services.",
        )
        if scripted
        else b(
            "한 세계의 성적만으로 특정 기능의 효과를 판단하기 어렵습니다.",
            "One world cannot establish whether a particular service caused a change.",
        ),
        b(
            "같은 시작 조건에서 AI가 행동을 직접 고르는 실험과 비교해 보세요.",
            "Compare an adaptive run under the same starting conditions.",
        )
        if scripted
        else b(
            "기본, 기호 무작위화, 단독 탐색을 같은 시작 조건에서 비교해 보세요.",
            "Compare standard, randomized-symbol and solo runs under matched starts.",
        ),
    )


# Match the public comparison export. Only numerical values reach the prose renderer.
_COMPARISON_COUNTS = set(
    """
last_turn spent remaining base_cost policy_choices random_choices forced_choices
overall_hits overall_scored sky_hits sky_scored river_hits river_scored delivered paired_turns
actual_hits shuffled_hits works listens answered_works author_listens distinct_roots duplicate_deliveries
dejavu_failures dejavu_followups mirror_failures mirror_followups instinct_failures instinct_followups
""".split()
) | {
    f"{sid}_{k}"
    for sid in metrics.SERVICES
    for k in ("uses", "users", "cost", "opportunities", "reselected", "eligible")
}
_RATES = set(
    """
overall_accuracy sky_accuracy river_accuracy actual_accuracy shuffled_accuracy signal_delta
repetition_accuracy variation_accuracy preservation rollback
""".split()
) | {f"{sid}_reselection_rate" for sid in metrics.SERVICES}


def _comparison_row(row):
    _check(row["policy"] in _POLICIES and row["reason"] in _STOPS[:2] and not row["disabled"])
    _check(_decimal(row["elapsed_seconds"]) >= 0)
    counts = {key: _int(_integer(row[key])) for key in _COMPARISON_COUNTS}
    rates = {
        key: _number(_decimal(row[key]), -1 if key == "signal_delta" else 0, 1) if row[key] else None
        for key in _RATES
    }
    for area in ("overall", "river", "sky"):
        _score(counts[area + "_hits"], counts[area + "_scored"], rates[area + "_accuracy"])
    for key in ("_hits", "_scored"):
        _check(counts["overall" + key] == counts["sky" + key] + counts["river" + key])
    n = counts["paired_turns"]
    _check(n <= counts["delivered"] and n <= counts["overall_scored"])
    for key in ("actual", "shuffled"):
        _score(counts[key + "_hits"], n, rates[key + "_accuracy"])
    delta = rates["signal_delta"]
    _check(
        delta is not None
        and math.isclose(delta, (counts["actual_hits"] - counts["shuffled_hits"]) / n, abs_tol=1e-12)
        if n
        else delta is None
    )
    return counts


def _experiment(b, rows, headers):
    _check(
        headers
        == {
            "seed",
            "condition",
            "run_id",
            "policy",
            "disabled",
            "reason",
            "elapsed_seconds",
            *_COMPARISON_COUNTS,
            *_RATES,
        }
    )
    totals = {mode: Counter() for mode in _CONDITIONS}
    seeds, previous = 0, None
    for seed, group in groupby(rows, key=lambda row: _integer(row["seed"])):
        _check(previous is None or seed > previous)
        previous = seed
        policies, seen = set(), set()
        for row in group:
            condition = row["condition"]
            _check(condition in _CONDITIONS and condition not in seen)
            policies.add(row["policy"])
            seen.add(condition)
            totals[condition].update(_comparison_row(row))
        _check(seen == set(_CONDITIONS) and len(policies) == 1)
        seeds += 1
    _check(seeds > 0)
    base = totals["base"]
    labels = [b("기본", "Standard"), b("기호 무작위화", "Randomized symbols"), b("단독 탐색", "Solo")]
    for label, record in zip(labels, totals.values(), strict=True):
        ratio = _ratio(b, record["overall_hits"], record["overall_scored"])
        river = _ratio(b, record["river_hits"], record["river_scored"])
        b.detail(
            label,
            b(
                f"전체 예측 {ratio}, 강의 수위 예측 {river}입니다.",
                f"All forecasts {ratio}. River forecasts {river}.",
            ),
        )
    a, s, n = (base[k] for k in ("actual_hits", "shuffled_hits", "paired_turns"))
    if not n:
        effect = b(
            "비교 가능한 수신 사례가 없어 기호의 유용성은 판단할 수 없습니다.",
            "There were no comparable receptions to assess the value of symbols.",
        )
    elif a == s:
        effect = b("두 방식이 맞힌 건수는 같습니다.", "The replay methods had the same number of hits.")
    else:
        effect = b(
            f"원래 기호를 쓸 때 {abs(a - s):,}건 {'더' if a > s else '덜'} 맞혔습니다.",
            f"Original symbols yielded {abs(a - s):,} {'more' if a > s else 'fewer'} correct {'forecast' if abs(a - s) == 1 else 'forecasts'}.",
        )
    return b.finish(
        "experiment",
        b("기호가 예측에 도움이 됐을까요?", "Did symbols help forecasts?"),
        b(
            f"시작 조건 {seeds:,}개에서 총 {3 * seeds:,}회 실행했습니다. 기본 실행의 수신 시점은 고정하고 기호 값만 섞었습니다.",
            f"Across {_plural(seeds, 'matched start')} and {3 * seeds:,} runs, the replay kept delivery times fixed and shuffled symbol values in standard runs.",
        ),
        [
            _replay(b, a, s, n),
            effect,
            b(
                f"기본 실행에서 기호 {base['delivered']:,}개를 전달하고 작품 {base['works']:,}개를 만들었습니다.",
                f"Standard runs delivered {base['delivered']:,} symbols and produced {base['works']:,} works.",
            ),
        ],
        b(
            "알림 기능을 평가할 때 같은 시각에 실제 내용과 무작위 내용을 받아 본 경우를 비교해 보세요. 내용 자체의 가치를 묻는 실험입니다.",
            "To test an alert system offline, replay the same delivery times with real and random messages to isolate the value of the content.",
        ),
        b(
            "실행마다 한 번만 섞었습니다. 우연한 차이가 생길 수 있습니다.",
            "Each run used one shuffle. Chance can affect the difference.",
        ),
        b(
            "시작 조건을 더 늘려 적중률 차이의 방향이 유지되는지 보세요.",
            "Try more matched starts and check whether the direction of the gap holds.",
        ),
    )


# Commons and local use the same designs. Comparing their water use isolates
# transfers and their later effect on reserves, including losses at individual villages.
_WATER_ARMS = {
    "commons": ("공동 운영", "Common rules"),
    "local": ("물 이전 없음", "No transfers"),
    "independent": ("자체 설계 계승", "Local designs only"),
    "fresh": ("세대마다 설계 초기화", "Fresh designs each generation"),
}


def _commons(b, report):
    if "protection" in report["config"]:
        return _overflow(b, report)
    config, rows = report["config"], report["timeline"]
    villages, gens = config["villages"], report["generations"]
    total = {arm: sum(r[arm]["unmet"] for r in rows) for arm in _WATER_ARMS}
    sent = sum(r["commons"]["sent"] for r in rows)
    worst = min(r["commons"]["worst"] for r in rows)
    losses = []
    for i in range(villages):
        shared, local = (sum(r[arm]["villages"][i]["served"] for r in rows) for arm in ("commons", "local"))
        losses.append(local - shared)
        b.detail(
            b(f"{i + 1}번 마을", f"Village {i + 1}"),
            b(
                f"누적 공급량은 공동 운영에서 {shared:,}단위, 물을 옮기지 않을 때 {local:,}단위였습니다. 차이는 {shared - local:+,}단위입니다.",
                f"Total water used was {shared:,} units under common rules and {local:,} with no transfers. The difference was {shared - local:+,} units.",
            ),
        )
    harmed = sum(x > 0 for x in losses)
    if harmed:
        village = losses.index(max(losses)) + 1
        effect = b(
            f"누적 공급량이 줄어든 마을은 {harmed}곳입니다. 감소폭이 가장 큰 {village}번 마을은 {max(losses):,}단위 덜 받았습니다.",
            f"{_plural(harmed, 'village')} received less water overall. Village {village} had the largest loss at {_plural(max(losses), 'unit')}.",
        )
    else:
        effect = b(
            "누적 공급량이 줄어든 마을은 없었습니다.",
            "No village received less water over the full run.",
        )
    for arm, label in _WATER_ARMS.items():
        learned = sum(r[arm]["learned"] for r in rows)
        reused = sum(r[arm]["reused"] for r in rows)
        b.detail(
            b(*label),
            b(
                f"누적 부족량 {total[arm]:,}단위, 새 설계 채택 {learned:,}회, 다른 마을의 설계 활용 {reused:,}회입니다.",
                f"Total shortfall was {_plural(total[arm], 'unit')}. Villages adopted new designs {learned:,} times and used another village’s design {reused:,} times.",
            ),
        )
    for entry in config["charters"]:
        g, rules = entry["generation"], entry["rules"]
        priority = rules["priority"] or b("없음", "none")
        withheld = ", ".join(map(str, rules["withhold"])) or b("없음", "none")
        b.detail(
            b(f"{g}세대부터 적용한 규칙", f"Rules from generation {g}"),
            b(
                f"물 나눔 {'허용' if rules['sharing'] else '중지'}, 비축 {rules['reserve']}단위, 먼저 도울 충족률 기준 {rules['minimum']}%, 우선 마을 {priority}, 물을 내놓지 않는 마을 {withheld}.",
                f"Transfers {'enabled' if rules['sharing'] else 'disabled'}. Reserve {rules['reserve']} units, priority threshold {rules['minimum']}%, preferred village {priority}, villages exempt from giving {withheld}.",
            ),
        )
    adverse = 0
    for row in rows:
        g, arm, local = row["generation"], row["commons"], row["local"]
        lost = sum(
            common["served"] < own["served"]
            for common, own in zip(arm["villages"], local["villages"], strict=True)
        )
        adverse += bool(lost)
        label = b(f"{g}세대", f"Generation {g}") + (b(" · 가뭄", " · Drought") if row["drought"] else "")
        b.detail(
            label,
            b(
                f"부족량은 공동 운영 {arm['unmet']:,}단위, 물 이전 없음 {local['unmet']:,}단위입니다. 공동 운영에서 공급량이 줄어든 마을은 {lost}곳입니다.",
                f"Shortfall was {arm['unmet']:,} units under common rules and {local['unmet']:,} with no transfers. {_plural(lost, 'village')} received less under common rules.",
            ),
        )
    return b.finish(
        "commons",
        b("물을 나눌 때 각 마을의 몫은 어떻게 달라졌을까요?", "How did sharing water affect each village?"),
        b(
            f"마을 {villages}곳의 {gens}세대 누적 물 부족량은 공동 운영에서 {total['commons']:,}단위, 같은 설계로 물을 옮기지 않을 때 {total['local']:,}단위였습니다.",
            f"Across {_plural(gens, 'generation')} and {villages} villages, the water shortfall was {total['commons']:,} units under common rules and {total['local']:,} with the same designs and no transfers.",
        ),
        [
            effect,
            b(
                f"한 마을이라도 물을 덜 받은 세대는 {gens}세대 중 {adverse}세대였습니다.",
                f"At least one village received less in {adverse} of {_plural(gens, 'generation')}.",
            ),
            b(
                f"마을 사이에 물 {sent:,}단위가 이동했습니다. 한 마을이 한 세대에 충족한 수요의 최저 비율은 {worst}%였습니다.",
                f"Villages transferred {_plural(sent, 'unit')}. The lowest share of demand met by any village in one generation was {worst}%.",
            ),
        ],
        b(
            "수업에서 마을별로 역할을 나눠 보세요. 비축한 물을 언제 이웃에게 내줄지 각자 기준을 정해 보세요.",
            "In class, assign each group a village and ask when it would release stored water to a neighbour.",
        ),
        b(
            "한 번의 모의실험입니다. 지금 나눈 물은 다음 세대의 비축량에도 영향을 줍니다.",
            "This is one simulation. A transfer today can change the next generation’s reserves.",
        ),
        b(
            "같은 날씨에서 비축 기준을 바꾸고 마을별 부족량을 다시 비교해 보세요.",
            "Try a different reserve under the same weather and compare each village’s shortfall.",
        ),
    )


_WATER_COUNTS = {
    "need",
    "served",
    "unmet",
    "worst",
    "sent",
    "learned",
    "reused",
    "drought_need",
    "drought_served",
    "drought_worst",
    "drought_sent",
    "commons_gain",
    "villages_worse",
}


def _water_pair(group):
    """Check one four-arm group from the fixed six-village, twelve-generation study."""
    arms = {}
    for record in group:
        arm = record["arm"]
        _check(arm in _WATER_ARMS and arm not in arms)
        data = {k: _integer(record[k]) for k in _WATER_COUNTS}
        _check(all(n >= 0 for k, n in data.items() if k != "commons_gain"))
        need, served, sent = data["need"], data["served"], data["sent"]
        dry_need, dry_served, dry_sent = (data["drought_" + k] for k in ("need", "served", "sent"))
        _check(72 * 67 <= need <= 72 * 89 and need % 12 == 0 and need == 6 * dry_need)
        _check(need == served + data["unmet"] and dry_sent <= dry_served <= dry_need)
        _check(0 <= sent - dry_sent <= served - dry_served <= need - dry_need)
        _check(data["worst"] <= data["drought_worst"] <= 100)
        for low, amount, demand in (
            (data["worst"], served, need),
            (data["drought_worst"], dry_served, dry_need),
        ):
            _check(low * demand <= 100 * amount and (low == 100) == (amount == demand))
        _check(data["learned"] <= 72 and data["reused"] <= 72)
        _check(arm in ("commons", "local") or not data["reused"])
        _check(arm != "local" or not sent)
        arms[arm] = data
    _check(arms.keys() == _WATER_ARMS.keys())
    common = arms["commons"]
    _check(common["villages_worse"] == 0)
    _check(all(common[k] == arms["local"][k] for k in ("learned", "reused")))
    for data in arms.values():
        gain, losses = data["commons_gain"], data["villages_worse"]
        _check(data["need"] == common["need"] and gain == common["served"] - data["served"])
        _check(losses <= min(6, common["unmet"], data["served"]))
        _check(losses > 0 if gain < 0 else losses < 6)
    return arms


def _commons_study(b, rows, headers):
    _check(headers == {"seed", "arm", *_WATER_COUNTS})
    n = last = hidden = 0
    sums = {arm: Counter() for arm in _WATER_ARMS}
    for seed, group in groupby(rows, key=lambda row: _integer(row["seed"])):
        _check(seed > last)
        last = seed
        paired = _water_pair(group)
        for arm, data in paired.items():
            sums[arm].update(data)
            gain = data["commons_gain"]
            sums[arm].update(
                wins=int(gain > 0), losses=int(gain < 0), affected=int(data["villages_worse"] > 0)
            )
        hidden += paired["local"]["commons_gain"] > 0 and paired["local"]["villages_worse"] > 0
        n += 1
    _check(n)
    for arm, label in _WATER_ARMS.items():
        data = sums[arm]
        shortfall = data["unmet"] / n
        drought = (data["drought_need"] - data["drought_served"]) / n
        text = b(
            f"평균 부족량은 전체 {shortfall:,.2f}단위, 가뭄 두 세대에 {drought:,.2f}단위였습니다.",
            f"Mean shortfall was {shortfall:,.2f} units in total, including {drought:,.2f} in the two drought generations.",
        )
        if arm != "commons":
            text += b(
                f" 이 조건보다 공동 운영에서 공급량이 줄어든 마을이 나온 경우는 {n:,}회 중 {data['affected']:,}회입니다.",
                f" In {data['affected']:,} of {_plural(n, 'run')}, at least one village received less under common rules than under this condition.",
            )
        b.detail(b(*label), text)
    local = sums["local"]
    wins, losses = local["wins"], local["losses"]
    difference = _signed(local["commons_gain"] / n)
    return b.finish(
        "commons_study",
        b(
            "전체 공급이 늘어도 손해를 본 마을이 있을까요?",
            "Can a village lose out when total water use rises?",
        ),
        b(
            f"마을 6곳의 12세대 기록을 시작 조건 {n:,}개에서 비교했습니다. 같은 설계로 물을 옮기지 않을 때보다 공동 운영의 총공급량은 평균 {difference}단위 차이 났습니다.",
            f"Across {_plural(n, 'run')} of six villages over 12 generations, the mean change in total water supplied was {difference} units under common rules versus identical designs with no transfers.",
        ),
        [
            b(
                f"총공급량이 늘어난 {wins:,}회 중 {hidden:,}회는 누적 공급량이 줄어든 마을이 있었습니다.",
                f"In {hidden:,} of the {_plural(wins, 'run')} with a total gain, at least one village received less water overall.",
            )
            if wins
            else b(
                "총공급량이 늘어난 경우는 없었습니다.",
                "No run showed an increase in total supply.",
            ),
            b(
                f"같은 마을끼리 비교한 {6 * n:,}건 중 {local['villages_worse']:,}건에서 공급량이 줄었습니다.",
                f"Supply fell in {local['villages_worse']:,} of {6 * n:,} matched village comparisons.",
            ),
            b(
                f"총공급량이 같은 경우는 {n - wins - losses:,}회, 줄어든 경우는 {losses:,}회였습니다.",
                f"Total supply tied in {_plural(n - wins - losses, 'run')} and fell in {_plural(losses, 'run')}.",
            ),
        ],
        b(
            "팀이 자원을 나눌 때 전체 성과와 함께 각 팀의 손실도 기록해 보세요.",
            "When teams pool resources, track each team’s losses alongside the overall result.",
        ),
        b(
            "이 집계만으로 어느 마을이 언제 어려웠는지 알 수 없습니다.",
            "These simulation totals cannot identify which village struggled or when.",
        ),
        b(
            "개별 실험에서 물을 보낸 뒤 비축량과 다음 세대의 부족량을 확인하세요.",
            "Open a single run to check reserves after a transfer and shortfalls in the next generation.",
        ),
    )


def _overflow(b, report):
    from .protection import summary

    stats = summary(report)
    n, better, loss = stats["comparisons"], stats["improvements"], stats["losses"]
    moved, delta = stats["gain_vs_local"], stats["difference_vs_commons"]
    rows = report["timeline"]
    for i in range(report["config"]["villages"]):
        gain = sum(r["protected"]["villages"][i]["received"] for r in rows)
        sent = sum(r["protected"]["villages"][i]["sent"] for r in rows)
        b.detail(
            b(f"{i + 1}번 마을", f"Village {i + 1}"),
            b(
                f"넘칠 물 {sent}단위를 보냈고 부족할 때 {gain}단위를 받았습니다.",
                f"Sent {sent} units of overflow and received {gain} units when short.",
            ),
        )
    for r in rows:
        g = r["generation"]
        p, c, local = (r[key]["unmet"] for key in ("protected", "commons", "local"))
        b.detail(
            b(f"{g}세대", f"Generation {g}"),
            b(
                f"부족량은 넘치는 물만 나눌 때 {p}, 일반 나눔 {c}, 물 이전 없음 {local}단위였습니다.",
                f"Shortage was {p} units with overflow only, {c} under ordinary sharing and {local} without transfers.",
            ),
        )
    return b.finish(
        "commons",
        b("넘치는 물만 나누면 어떻게 될까요?", "What if villages share only overflow?"),
        b(
            f"같은 설계로 물을 나누지 않을 때보다 총 {moved}단위를 더 공급했습니다.",
            f"Sharing only overflow supplied {moved} additional units compared with no transfers under the same designs.",
        ),
        [
            b(
                f"마을과 세대를 짝지은 {n}건에서 공급 증가 {better}건, 감소 {loss}건, 비축량 차이 {stats['stock_changes']}건입니다.",
                f"In {n} village-generation comparisons, supply rose in {better}, fell in {loss} and closing stocks differed in {stats['stock_changes']}.",
            ),
            b(
                f"일반 나눔과 비교한 총공급 차이는 {delta:+}단위입니다.",
                f"Total supply changed by {delta:+} units versus ordinary sharing.",
            ),
        ],
        b(
            "현재의 지원과 다음 세대의 비축을 함께 검토하세요.",
            "Consider present relief alongside future storage.",
        ),
        b(
            "같은 집수량과 수요를 가정한 모의실험입니다. 마을 안의 분배는 다루지 않습니다.",
            "This simulation holds collection and demand fixed and omits distribution within each village.",
        ),
        b(
            "가뭄 동안 일반 나눔으로 더 많은 사람을 도울 수 있었는지 비교해 보세요.",
            "Compare shortages under ordinary sharing during the drought.",
        ),
    )
