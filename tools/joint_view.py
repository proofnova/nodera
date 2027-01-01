"""Build or check the offline Korean viewer from the two public aggregate summaries."""

import argparse
import base64
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOCKS = (
    ("training", "first_half", 200),
    ("training", "second_half", 200),
    ("training", "overall", 400),
    ("evaluation", "overall", 400),
)


def _check(condition):
    if not condition:
        raise ValueError("unexpected joint study summary")


def _unique(pairs):
    result = dict(pairs)
    _check(len(result) == len(pairs))
    return result


def _read(path):
    _check(path.is_file() and not path.is_symlink() and path.stat().st_size <= 2**21)
    data = json.loads(path.read_bytes(), object_pairs_hook=_unique)
    _check(isinstance(data, dict) and type(data["criterion_met"]) is bool)
    return data


def _count(value, limit=10**7):
    _check(type(value) is int and 0 <= value <= limit)
    return value


def _rate(value, signed=False):
    _check(type(value) in (float, int) and math.isfinite(value) and (-1 if signed else 0) <= value <= 1)
    return value


def _partnership(block, n):
    _check(_count(block["tasks"]) == n)
    row = {
        k: _count(block[k])
        for k in ("participants", "pairs", "answered", "abstained", "corrections", "regressions")
    }
    _check(
        row["answered"] + row["abstained"] == n and row["corrections"] + row["regressions"] <= row["pairs"]
    )
    for key in ("human_rate", "machine_rate", "partnership_rate", "gain"):
        row[key] = _rate(block[key], key == "gain")
    row["tasks"] = n
    if "criterion_met" in block:
        _check(type(block["criterion_met"]) is bool)
        row["criterion_met"] = block["criterion_met"]
    plurality = block.get("plurality")
    if plurality is not None:
        row["plurality"] = {
            k: _count(plurality[k], n)
            for k in ("human_solved", "partnership_solved", "corrections", "regressions")
        }
    return row


def _synthesis(block, n):
    _check(_count(block["tasks"]) == n)
    row = {
        k: _count(block[k], n)
        for k in ("tasks", "base_first", "extended_first", "base_three", "extended_three")
    }
    for k in ("added_targeted", "losses"):
        if k in block:
            row[k] = _count(block[k], n)
    return row


def _recovery(row):
    task = row["task"]
    _check(isinstance(task, str) and re.fullmatch(r"[0-9a-f]{8}\.json", task))
    rule = row.get("rule")
    _check(rule is None or (isinstance(rule, str) and len(rule) <= 128))
    first, three = row["first"], row["three"]
    _check(all(type(v) in (int, bool) and v in (0, 1) for v in (first, three)) and first <= three)
    return dict(
        task=task, participants=_count(row["participants"]), rule=rule, first=int(first), three=int(three)
    )


def data(root):
    """Only copy the display fields. No trial files, submissions, targets or participant IDs are read."""
    root = Path(root)
    try:
        p = _read(root / "partnership" / "summary.json")
        s = _read(root / "synthesis" / "summary.json")
        _check(
            type(s["transfer_met"]) is bool and isinstance(s["recovery"], list) and len(s["recovery"]) == 4
        )
        items = [_recovery(r) for r in s["recovery"]]
        _check(len({r["task"] for r in items}) == 4)
        return dict(
            partnership=dict(
                criterion_met=p["criterion_met"], blocks=[_partnership(p[a][b], n) for a, b, n in BLOCKS]
            ),
            synthesis=dict(
                criterion_met=s["criterion_met"],
                transfer_met=s["transfer_met"],
                recovery=items,
                blocks=[_synthesis(s[a][b], n) for a, b, n in BLOCKS],
            ),
        )
    except (ValueError, LookupError, TypeError, OverflowError, RecursionError) as error:
        raise ValueError("check the partnership and synthesis summaries") from error


def _digest(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode("ascii")


def render(root=ROOT / "reports"):
    raw = json.dumps(data(root), ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    raw = raw.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return (
        PAGE.replace("__STYLE_HASH__", _digest(STYLE))
        .replace("__SCRIPT_HASH__", _digest(SCRIPT))
        .replace("__STYLE__", STYLE)
        .replace("__SCRIPT__", SCRIPT)
        .replace("__DATA__", raw)
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="verify that the existing page matches the summaries"
    )
    args = parser.parse_args(argv)
    try:
        root = ROOT / "reports"
        page = root / "partnership" / "explorer.html"
        html = render(root)
        if page.is_symlink():
            raise ValueError("refusing a linked output file")
        if args.check:
            if not page.is_file() or page.read_bytes().replace(b"\r\n", b"\n") != html.encode():
                raise ValueError("missing or stale explorer.html")
        else:
            page.write_text(html, encoding="utf-8", newline="\n")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("Checked" if args.check else "Saved", page)


STYLE = """
:root{--navy:#0d2335;--ink:#162f40;--dim:#536b79;--green:#066955;--blue:#435da9;--line:#dbe5e7;--muted:#ecf2f4;--red:#a14525;
font:15px/1.65 "Pretendard","Noto Sans CJK KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;
color:var(--ink);background:#f3f6f6;letter-spacing:-.025em;font-variant-numeric:tabular-nums}
*{box-sizing:border-box}body,p,h1,h2,h3,ul,figure{margin:0}body{word-break:keep-all;overflow-wrap:anywhere}
svg{display:block}a{color:inherit;text-underline-offset:4px}button{cursor:pointer;border:1px solid var(--line);border-radius:9px;
background:white;font:inherit;letter-spacing:inherit;color:inherit;line-height:1.45;padding:8px 14px;font-size:14px;min-width:0}
button:hover:not(:disabled){border-color:#197769}button:disabled{opacity:.52;cursor:default}
button[aria-pressed=true],button.primary{background:#163c4e;border-color:#163c4e;color:white}
:focus-visible{outline:3px solid #288bd2;outline-offset:3px}summary{cursor:pointer;color:var(--green);font-weight:600}
h1,h2,h3{font-weight:740;line-height:1.38;letter-spacing:-.045em}h1{font-size:clamp(28px,3.1vw,43px)}
h2{font-size:clamp(20px,2vw,26px)}h3{font-size:18px}.wrap{width:min(92vw,1230px);margin:auto}
.row,.brand,nav,.tabs,.links,.tally,.numbers,.actions,.stage,.source{display:flex;align-items:center;gap:12px}
.row,nav,.source{justify-content:space-between}.row,.links,.actions,.source{flex-wrap:wrap}
header{background:var(--navy);color:white}nav{min-height:62px;border-bottom:1px solid #294459}
.brand{font:700 18px/1 Arial,sans-serif;letter-spacing:.2em;color:#c9fae9}.brand svg{width:28px;color:#9ee9d6}
.links{font-size:13px;gap:24px;color:#d1e3e4}.links a{text-decoration:none}.links a:hover{text-decoration:underline}
.hero{display:grid;grid-template-columns:1.6fr 1fr;align-items:center;gap:45px;padding:27px 0 31px}
.hero p{margin:9px 0 0;color:#cedfe6;font-size:15px}.tag{color:#90dfc8;font:650 12px/1.5 system-ui;letter-spacing:.14em;margin-bottom:9px}
#art{width:100%;height:184px}.sheet{border-radius:18px;background:white;border:1px solid var(--line);box-shadow:0 3px 12px #1c394209;
padding:clamp(18px,2.3vw,29px);margin-bottom:21px;min-width:0}
main{padding:23px 0 14px}section{scroll-margin-top:10px}.eyebrow{font-size:13px;color:#096955;font-weight:730;margin-bottom:6px}
.hint,small,.foot{font-size:13px;color:var(--dim)}.intro{font-size:14px;color:var(--dim);margin:8px 0 17px}.pill{font-weight:670;font-size:13px;
color:#8f3e1d;background:#ffebd9;display:inline-block;border-radius:7px;padding:4px 10px}.pill.yes{background:#d8f4e9;color:#076656}
.tabs{gap:5px;padding:4px;background:#ecf1f3;border-radius:12px}.tabs button{background:transparent;border:1px solid transparent;font-weight:560;color:#415868}
.tabs button[aria-pressed=true]{background:white;color:#064f43;border-color:#d7e2e2;box-shadow:0 1px 4px #102f4020}
.split{display:grid;grid-template-columns:1.4fr 1fr;gap:clamp(20px,3vw,42px);align-items:center;margin:21px 0 17px}.split>*{min-width:0}
.bars{display:grid;gap:12px;margin:19px 0 18px}.bar{display:grid;grid-template-columns:90px minmax(0,1fr) 78px;align-items:center;gap:13px;font-weight:600;font-size:15px}
.bar strong{text-align:right;font:700 20px/1.4 Arial,sans-serif;color:#193947}
meter{display:block;appearance:none;width:100%;height:18px;border-radius:6px;overflow:hidden;border:none;background:#edf1f3;--bar:#4c728e}
meter::-webkit-meter-bar{background:#edf1f3;border:none;height:18px;border-radius:6px}meter::-webkit-meter-optimum-value{background:var(--bar);border-radius:6px}
meter::-moz-meter-bar{background:var(--bar);border-radius:6px}#machine{--bar:var(--blue)}#combined{--bar:#128371}
#scope{font-size:14px;color:var(--dim)}#scope b{color:var(--ink)}.take{background:#f0f6f6;border-radius:13px;padding:19px 22px}
.take h3{font-size:16px;color:#365461}#delta{font:700 26px/1.4 Arial,sans-serif;letter-spacing:-.045em}
.tally{gap:0;align-items:stretch;margin:15px 0 8px;border-top:1px solid #d5e3e5;padding-top:12px}
.tally>div{flex:1;min-width:0}.tally>div+div{padding-left:20px;border-left:1px solid #d5e3e5}.tally strong{font-size:25px;line-height:1.5}
.tally b{font-size:14px;display:block}.up{color:var(--green)}.down{color:var(--red)}.tally small{display:block}
.note{padding:13px 16px;background:#f5f7f8;color:#3b5462;border-radius:10px;font-size:14px}.note b{color:var(--ink)}
details{font-size:14px;margin-top:15px}details p{margin-top:8px;color:var(--dim)}
.four{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:11px;margin:15px 0 10px}
.task{border:1px solid var(--line);background:#fafcfc;padding:14px 16px;border-radius:12px}
.task h3{font:700 17px/1.5 ui-monospace,monospace;letter-spacing:.005em}.task .pill{font-size:11px;padding:2px 7px}
.task p{margin-top:10px;font-size:14px;font-weight:660}.task small{display:block}.task .row{gap:4px}
.sub{margin-top:21px;padding-top:21px;border-top:1px solid var(--line)}.sub .intro{margin-bottom:10px}
table{border-collapse:collapse;width:100%;text-align:right;line-height:1.4;font-size:14px}th,td{padding:11px 12px;border-bottom:1px solid #e2e9eb}
th{font-weight:550}thead th{font-size:13px;color:#526976;background:#f4f7f8}th:first-child{text-align:left}
td:last-child{font-weight:700}.compact{display:none}.verdict{margin-top:14px}.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.two p{color:var(--dim);font-size:14px;margin-top:6px}.two div{min-width:0}.micro{font-size:13px;border:1px solid var(--line);padding:10px 14px;border-radius:10px}
.stage{gap:24px;justify-content:space-around;align-items:stretch}.stage>div,.example{display:flex;align-items:center;justify-content:center;gap:12px;min-width:0}
.example{background:#f3f7f8;border-radius:12px;padding:12px;flex:1}.example svg,.answers svg,#given svg{width:83px;height:auto}
.stage .ask{font-size:14px;font-weight:660;color:#3f596b}.answers{display:flex;gap:10px;flex:1.2;justify-content:center}
.answers button{display:flex;flex-direction:column;align-items:center;gap:5px;padding:11px 14px;border-radius:12px;font-weight:640}
.answers button[aria-pressed=true]{box-shadow:inset 0 0 0 2px #0d796c;background:#e3f5f0;color:#075c4f}
.actions{margin-top:16px;gap:8px}.actions span{font-size:14px;color:var(--dim)}.actions button{font-size:13px}
#feedback{margin-top:14px}.source{margin:8px 1px 12px;font-size:13px;color:var(--dim)}
[hidden]{display:none!important}
@media(max-width:1020px){.wrap{width:95vw}.hero{gap:18px}.split{grid-template-columns:1.14fr 1fr;gap:20px}.bar{font-size:14px;gap:7px;grid-template-columns:75px 1fr 68px}.bar strong{font-size:17px}
 .four{grid-template-columns:1fr 1fr}.take{padding:15px}.stage{gap:12px}.stage .ask{flex-wrap:wrap}.answers button{padding:10px}.example svg,.answers svg{width:73px}}
@media(max-width:810px){.split{grid-template-columns:1fr;gap:16px}.hero{grid-template-columns:1fr 29%;gap:12px}.hero p{font-size:13px}
 .stage{display:grid;grid-template-columns:1fr 1fr}.answers{grid-column:1/-1}.tabs{gap:3px}.tabs button{padding:8px 10px;font-size:13px}.take{padding:15px 20px}.tally{margin:10px 0 8px}}
@media(max-width:590px){.wrap{width:calc(100% - 26px)}nav{min-height:53px}.brand{font-size:15px;letter-spacing:.15em;gap:8px}.brand svg{width:24px}.links{gap:13px;font-size:12px}.links a:first-child{display:none}
 .hero{display:block;position:relative;padding:22px 0 24px}.hero h1{font-size:clamp(21px,5vw,27px);max-width:74%}.hero p{font-size:13px;margin-top:13px}.tag{font-size:10px;letter-spacing:.08em}.hero #art{width:28%;height:84px;position:absolute;right:0;top:21px}
 main{padding-top:14px}.sheet{padding:16px 14px;border-radius:14px;margin-bottom:15px}.intro,.note,details,.two p{font-size:13px}.intro{margin:8px 0 12px}
 .row{gap:7px}.eyebrow,.pill,small,.hint{font-size:12px}h2{font-size:19px}h3{font-size:16px}.pill{padding:4px 7px}
 #blocks{display:grid;grid-template-columns:1fr 1fr;width:100%}.tabs button{padding:7px 5px;font-size:13px}
 .bars{margin:14px 0;gap:12px}.bar{grid-template-columns:64px minmax(0,1fr) 62px;gap:8px;font-size:13px}.bar strong{font-size:16px}
 .split{gap:12px;margin:15px 0}.take{padding:14px}#delta{font-size:22px}.take h3{font-size:14px}.tally b{font-size:13px}.tally strong{font-size:21px}
 .tally>div+div{padding-left:12px}#scope{font-size:13px}.note{padding:11px 12px}.task{padding:11px 10px}.task h3{font-size:14px}.task p{margin-top:7px;font-size:13px}
 .four{gap:8px}.task .row{align-items:flex-start;flex-direction:column}.sub{margin-top:15px;padding-top:16px}.two{grid-template-columns:1fr;gap:8px}
 .long{display:none}.compact{display:inline}th,td{padding:10px 3px;font-size:13px}thead th{font-size:12px}.stage{gap:8px}.example svg,.answers svg{width:clamp(41px,12vw,67px)}
 .stage>div,.example{gap:6px}.example{padding:9px 5px}.stage .ask{font-size:13px;flex-direction:column}.answers button{padding:9px 14px}.stage .answers{justify-content:space-around;gap:6px}.answers button{flex:1}
 .actions{gap:6px}.actions span{flex-basis:100%}.source{font-size:12px}.stage #given svg{width:clamp(54px,16vw,74px)}
}
@media(max-width:360px){.wrap{width:calc(100% - 18px)}.sheet{padding:14px 11px}.hero h1{font-size:20px;max-width:76%}.hero #art{width:24%;top:10px}.task .pill{font-size:10px}
 .tally>div+div{padding-left:8px}.bar{gap:5px;grid-template-columns:61px minmax(0,1fr) 59px}.bar strong{font-size:15px}th,td{font-size:12px}.actions button{padding:7px 9px}}
@media print{#practice,.links{display:none}.sheet{break-inside:avoid;box-shadow:none}}
"""


PAGE = """<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-__STYLE_HASH__'; script-src 'sha256-__SCRIPT_HASH__'">
<title>사람의 답과 프로그램의 답 · NODERA</title>
<style>__STYLE__</style></head>
<body>
<header><div class="wrap">
<nav aria-label="페이지 이동">
 <div class="brand"><svg viewBox="0 0 34 38" fill="currentColor" aria-hidden="true"><path d="M17 3 31 11V27L17 35 3 27V11Z M3 11 31 27 M3 27 31 11 M17 3V35" stroke="currentColor" stroke-width="1.7" fill="none"/><circle cx="17" cy="3" r="2.7"/><circle cx="31" cy="11" r="2.7"/><circle cx="31" cy="27" r="2.7"/><circle cx="17" cy="35" r="2.7"/><circle cx="3" cy="27" r="2.7"/><circle cx="3" cy="11" r="2.7"/><circle cx="17" cy="19" r="4.2"/></svg>NODERA</div>
 <div class="links"><a href="#joint">답 바꾸기</a><a href="#synthesis">규칙 확장</a><a href="#practice">직접 해보기</a></div>
</nav>
<div class="hero"><div>
 <div class="tag">HUMAN + PROGRAM &nbsp; / &nbsp; ARC-AGI-1</div>
 <h1>사람의 답을 바꾸면<br>정답이 더 늘어날까요?</h1>
 <p>프로그램이 답을 내면 그 답을 쓰고, 답을 내지 않으면 사람이 처음 낸 답을 남겼습니다. 공개된 그림 문제와 제출 기록으로 이 선택을 다시 해 봤습니다.</p>
</div>
<svg id="art" viewBox="0 0 418 188" aria-hidden="true">
 <defs>
  <pattern id="dot" width="17" height="17" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#386071"/></pattern>
  <g id="square"><rect width="24" height="24" rx="4"/></g>
  <g id="mosaic">
   <rect width="129" height="129" rx="16" stroke="#5b899c" fill="#193b51"/>
   <g fill="#31586d"><use href="#square" x="12" y="12"/><use href="#square" x="39" y="12"/><use href="#square" x="66" y="12"/><use href="#square" x="93" y="12"/>
    <use href="#square" x="12" y="39"/><use href="#square" x="39" y="39"/><use href="#square" x="66" y="39"/><use href="#square" x="93" y="39"/>
    <use href="#square" x="12" y="66"/><use href="#square" x="39" y="66"/><use href="#square" x="66" y="66"/><use href="#square" x="93" y="66"/>
    <use href="#square" x="12" y="93"/><use href="#square" x="39" y="93"/><use href="#square" x="66" y="93"/><use href="#square" x="93" y="93"/></g>
  </g>
  <path id="star" d="M0-7 1.5-1.5 7 0 1.5 1.5 0 7-1.5 1.5-7 0-1.5-1.5Z" fill="#ffda9a"/>
 </defs>
 <rect x="0" y="3" width="418" height="182" fill="url(#dot)"/>
 <path d="M112 49H182Q192 49 201 65L213 87Q219 96 240 96H282M112 144H182Q192 144 201 127L213 105Q219 96 240 96" stroke="#7eb9b5" stroke-width="2" fill="none" stroke-dasharray="5 5"/>
 <g transform="translate(64 8) scale(.62)"><use href="#mosaic"/><g fill="#92e6c8"><use href="#square" x="12" y="39"/><use href="#square" x="39" y="39"/><use href="#square" x="39" y="66"/><use href="#square" x="66" y="66"/></g></g>
 <g transform="translate(64 102) scale(.62)"><use href="#mosaic"/><g fill="#a3b4ff"><use href="#square" x="39" y="12"/><use href="#square" x="66" y="12"/><use href="#square" x="66" y="39"/><use href="#square" x="93" y="39"/></g></g>
 <g transform="translate(269 30)"><use href="#mosaic"/><g fill="#95e6c6"><use href="#square" x="39" y="12"/><use href="#square" x="66" y="12"/><use href="#square" x="66" y="39"/></g><g fill="#ffd590"><use href="#square" x="93" y="39"/></g></g>
 <g fill="#88e6c9"><circle cx="31" cy="40" r="10"/><path d="M12 67Q14 51 31 51T50 67Z"/></g>
 <g fill="none" stroke="#b1c0ff" stroke-width="3"><rect x="13" y="129" width="36" height="29" rx="8"/><path d="M31 129V120M7 138V149M55 138V149"/></g>
 <g fill="#b1c0ff"><circle cx="25" cy="143" r="3"/><circle cx="37" cy="143" r="3"/><circle cx="31" cy="119" r="3"/></g>
 <circle cx="229" cy="96" r="12" stroke="#95e6c6" fill="#112d42"/><path d="M225 90 232 96 225 102" fill="none" stroke="#9ff3d4" stroke-width="3"/>
 <use href="#star" x="175" y="95"/><use href="#star" x="255" y="26"/><use href="#star" x="400" y="170"/>
</svg>
</div></div></header>
<main class="wrap">
<noscript>저장한 파일을 자바스크립트가 켜진 브라우저에서 열어 주세요.</noscript>
<section class="sheet" id="joint" aria-labelledby="joint-heading">
 <div class="eyebrow">01 &nbsp; / &nbsp; 첫 답 비교</div>
 <div class="row"><h2 id="joint-heading">사람이 맞힌 답까지 바뀌었을까요?</h2><strong id="joint-status" class="pill"></strong></div>
 <p class="intro">이미 제출된 첫 답에 같은 규칙을 적용했습니다. 실시간 협업의 효과는 측정하지 않았습니다. 사람과 프로그램 모두 각 문제의 첫 번째 시험 입력만 채점했습니다.</p>
 <div class="row">
  <div id="blocks" class="tabs" role="group" aria-label="비교 구간 선택">
   <button aria-pressed="false">훈련 앞 200</button><button aria-pressed="false">훈련 뒤 200</button>
   <button aria-pressed="true">훈련 전체 400</button><button aria-pressed="false">기존 평가 400</button>
  </div>
  <span class="hint" id="counts"></span>
 </div>
 <div class="split">
  <div>
   <div class="row"><h3>문제별 평균 정답률</h3><span class="hint" id="block-result"></span></div>
   <div class="bars">
    <label class="bar">사람<meter id="human" min="0" max="1"></meter><strong id="human-pct"></strong></label>
    <label class="bar">프로그램<meter id="machine" min="0" max="1"></meter><strong id="machine-pct"></strong></label>
    <label class="bar">결합<meter id="combined" min="0" max="1"></meter><strong id="combined-pct"></strong></label>
   </div>
   <p id="scope"></p>
  </div>
  <div class="take" aria-live="polite" aria-atomic="true">
   <div class="row"><h3>결합 후 정답률 변화</h3><strong id="delta"></strong></div>
   <div class="tally">
    <div><b class="up">교정 · 오답 → 정답</b><strong class="up" id="fixed"></strong></div>
    <div><b class="down">정답 손실 · 정답 → 오답</b><strong class="down" id="harmed"></strong></div>
   </div>
   <p class="hint" id="pair-note"></p>
  </div>
 </div>
 <p class="note" id="decision"></p>
 <details><summary>사람들이 가장 많이 낸 답을 쓴다면?</summary>
   <p id="plurality"></p><p>문제마다 같은 그림을 가장 많이 제출한 쪽을 한 답으로 골랐습니다. 동률이면 행별 숫자 순서가 가장 앞선 답을 택했습니다. 이 보조 비교는 주 판정을 바꾸지 않습니다.</p></details>
 <details><summary>정답률 변화와 건수 차이는 왜 다를까요?</summary>
 <p>정답률은 문제별로 맞힌 참가자 비율을 구한 뒤 문제마다 같은 가중치를 주어 평균했습니다. 교정과 정답 손실은 사람 한 명이 한 문제에 낸 첫 답을 한 건으로 셌습니다. 문제마다 응답자가 달라 두 건수의 차이만으로 정답률 변화를 계산할 수 없습니다.</p>
 <p>프로그램이 답을 내지 않으면 단독 정답률에서는 오답으로 셉니다. 결합할 때는 사람의 답을 유지합니다. 두 답의 정답 여부는 선택이 끝난 뒤에만 확인했습니다. 응답하지 않은 문제는 사람의 분모에 넣지 않았습니다.</p></details>
</section>
<section class="sheet" id="synthesis" aria-labelledby="synth-heading">
 <div class="eyebrow">02 &nbsp; / &nbsp; 프로그램 규칙 확장</div>
 <div class="row"><h2 id="synth-heading">남은 네 문제에 다시 도전했습니다</h2><strong class="pill" id="recovery-status"></strong></div>
 <p class="intro">이전 프로그램의 후보와 공개된 참가자 답 중 세 번 안에 첫 시험 입력의 정답과 일치한 그림이 없던 네 문제입니다. 개발자는 예시와 질문을 보고 규칙을 설계했습니다. 위의 첫 답 비교에는 확장 전 프로그램을 썼습니다.</p>
 <div class="four" id="cards"></div>
 <p class="hint" id="recovery-note"></p>
 <p class="hint">310f3251 문제에는 성공으로 표시됐지만 정답 그림과 다른 제출이 두 건 있었습니다. 여기서는 크기와 모든 칸의 직접 일치를 기준으로 삼았습니다. 관측된 소수의 답만으로 사람의 한계를 판단할 수 없습니다.</p>
 <div class="sub">
  <div class="row"><h3>다른 문제에서도 더 풀었을까요?</h3><strong class="pill" id="transfer-status"></strong></div>
  <p class="intro">여기서는 한 문제에 시험 입력이 여러 개라면 모두 맞혀야 합니다. 기존 프로그램이 답을 내지 않았을 때만 확장 규칙이 새 답을 제안합니다.</p>
  <div class="row"><div class="tabs" role="group" aria-label="확장 프로그램의 시도 횟수"><button id="first" aria-pressed="true">첫 답</button><button id="three" aria-pressed="false">세 번 이내</button></div><span class="hint" id="horizon"></span></div>
  <table aria-label="모든 시험 입력을 맞힌 문제 수"><thead><tr><th scope="col">구간</th><th scope="col">문제 수</th><th scope="col">기존</th><th scope="col">확장</th><th scope="col">순증감</th></tr></thead><tbody id="transfer"></tbody></table>
  <p class="note verdict">전이 기준은 첫 답으로 훈련 앞 200문제와 뒤 200문제에서 각각 한 문제 이상 더 풀고, 이전에 맞혔던 문제를 잃지 않는 것입니다. 기존 답을 그대로 보존하므로 손실 방지는 설계상 보장됩니다.</p>
  <p id="targeted" class="hint verdict"></p>
  <p class="hint">전이 비교는 네 문제에서 착안한 규칙과 그 밖의 공간 규칙을 합친 확장판 전체를 평가했습니다. 개별 규칙마다 효과가 있었다고 해석할 수 없습니다. 기존 평가 400문제는 참고용이며 훈련 결과와 합산하지 않습니다.</p>
 </div>
</section>
<section class="sheet" id="practice" aria-labelledby="practice-heading">
 <div class="eyebrow">03 &nbsp; / &nbsp; 직접 해보기</div>
 <div class="row"><h2 id="practice-heading">내가 고른 답이 바뀐다면?</h2><span class="pill">설명용 가상 문제</span></div>
 <p class="intro">색칠한 칸을 모두 오른쪽으로 한 칸 옮기세요. 오른쪽 끝을 넘으면 같은 줄 맨 왼쪽으로 돌아갑니다. 먼저 내 답을 고른 뒤, 예시 프로그램의 답이 어떤 결과를 내는지 확인해 보세요.</p>
 <div class="stage">
  <div class="example" id="example" aria-label="그림 이동 예시"></div>
  <div class="ask">문제 그림<div id="given"></div></div>
  <div class="answers" role="group" aria-label="내 답 선택" id="answers"></div>
 </div>
 <div class="actions"><span id="your-answer">답 하나를 고르세요.</span><button class="primary" id="reveal" disabled>결과 확인</button><button id="again">다음 그림</button></div>
 <p class="note" id="feedback" aria-live="polite" hidden></p>
 <p class="hint verdict">웹페이지 안에서 만든 가상 그림과 단순한 예시 규칙입니다. 선택은 저장하거나 전송하지 않으며 위 연구 결과에 포함되지 않습니다.</p>
</section>
<div class="source"><span>자료 · ARC-AGI-1 및 H-ARC 공개 기록</span><span>NODERA · A civilization of intelligence</span></div>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>__SCRIPT__</script>
</body></html>
"""


SCRIPT = """
"use strict";
const $=id=>document.getElementById(id);
const text=(id,value)=>$(id).textContent=value;
const {partnership:p,synthesis:s}=JSON.parse($("data").textContent);
const pct=x=>(x*100).toFixed(2)+"%";
const fmt=n=>n.toLocaleString("ko-KR");
const sign=n=>n>0?"+":n<0?"−":"";
const delta=n=>sign(n)+Math.abs(n*100).toFixed(2)+"%p";
function el(tag,value="",cls=""){
  const item=document.createElement(tag);
  item.textContent=value;
  if(cls) item.className=cls;
  return item;
}
function verdict(id,name,ok){
  $(id).classList.toggle("yes",ok);
  text(id,name+(ok?" 충족":" 미충족"));
}
verdict("joint-status","결합 기준",p.criterion_met);
verdict("recovery-status","재도전 기준",s.criterion_met);
verdict("transfer-status","전이 기준",s.transfer_met);
const buttons=Array.from($("blocks").children);
function display(i){
  const d=p.blocks[i];
  buttons.forEach((b,j)=>b.setAttribute("aria-pressed",i===j));
  text("counts","참가자 "+fmt(d.participants)+"명 · 첫 답 "+fmt(d.pairs)+"건");
  text("block-result",i<2 ? (d.criterion_met==null?"주 평가 구간":d.criterion_met?"이 구간 기준 충족":"이 구간 기준 미충족") : i===2?"두 구간 종합":"참고용 재분석");
  for(const [id,v] of [["human",d.human_rate],["machine",d.machine_rate],["combined",d.partnership_rate]]){
    $(id).value=v;
    text(id+"-pct",pct(v));
  }
  text("scope",d.tasks+"문제 중 "+d.answered+"문제에서 프로그램의 답을 썼습니다. 프로그램이 응답하지 않은 "+d.abstained+"문제에서는 사람의 답을 유지했습니다.");
  text("delta",delta(d.gain));
  $("delta").className=d.gain>0?"up":d.gain<0?"down":"";
  text("fixed",fmt(d.corrections)+"건");
  text("harmed",fmt(d.regressions)+"건");
  text("pair-note","사람의 첫 답을 기준으로 비교했습니다. 참가자 한 명이 한 문제에 낸 첫 답을 한 건으로 셌습니다.");
  const a=p.blocks[0],b=p.blocks[1];
  text("decision","훈련 앞 200문제와 뒤 200문제를 따로 판정합니다. 두 구간 모두 결합 정답률이 사람보다 1%p 이상 높고 프로그램 단독보다도 높아야 합니다. 사람 대비 변화는 앞 "+delta(a.gain)+", 뒤 "+delta(b.gain)+"입니다."+
    (i===3?" 기존 평가 자료는 이미 결과를 알고 있었으므로 판정에서 제외했습니다.":""));
  const v=d.plurality;
  $("plurality").parentElement.hidden=!v;
  if(v) text("plurality",d.tasks+"문제 중 가장 많이 제출된 답으로 "+v.human_solved+"문제를 맞혔고, 프로그램 답을 우선하면 "+
    v.partnership_solved+"문제를 맞혔습니다. 정답으로 바뀐 문제는 "+v.corrections+"개, 오답으로 바뀐 문제는 "+v.regressions+"개입니다.");
}
buttons.forEach((b,i)=>b.onclick=()=>display(i));
display(2);
function ruleName(rule){
  if(!rule) return "제안한 규칙 없음";
  if(rule==="tiled_shadow") return "그림자 무늬 반복";
  if(rule==="border_motifs") return "테두리에 무늬 찍기";
  if(rule.startsWith("overlap_")) return "그림을 포개기";
  if(rule.startsWith("detour_")) return "장애물을 돌아가기";
  return "그 밖의 공간 규칙";
}
for(const r of s.recovery){
  const card=el("article","","task"), head=el("div","","row");
  const status=r.first?"첫 답 정답":r.three?"세 번 안에 정답":"미해결";
  head.append(el("h3",r.task.split(".")[0]),el("span",status,r.first?"pill yes":"pill"));
  card.append(head,el("p",ruleName(r.rule)),el("small","기존 참가자 "+r.participants+"명"));
  $("cards").append(card);
}
const recovered=key=>s.recovery.reduce((n,r)=>n+r[key],0);
text("recovery-note","첫 답으로 "+recovered("first")+"개, 후보 세 개 이내로 "+recovered("three")+"개를 맞혔습니다. 네 문제 모두 첫 답이 맞아야 재도전 기준을 충족합니다.");
function compare(mode){
  for(const k of ["first","three"]) $(k).setAttribute("aria-pressed",k===mode);
  text("horizon",mode==="first"?"사전 판정 기준 · 입력당 첫 답":"참고 지표 · 입력당 후보 최대 세 개");
  $("transfer").replaceChildren(...s.blocks.map((d,i)=>{
    const r=el("tr"), title=el("th",["훈련 앞","훈련 뒤","훈련 전체","기존 평가"][i]);
    title.scope="row";
    const initial=d["base_"+mode], extended=d["extended_"+mode], diff=extended-initial;
    r.append(title,el("td",d.tasks),el("td",initial),el("td",extended),el("td",sign(diff)+Math.abs(diff),diff>0?"up":diff<0?"down":""));
    return r;
  }));
}
$("first").onclick=()=>compare("first");
$("three").onclick=()=>compare("three");
compare("first");
const train=s.blocks[2];
if(train.added_targeted!=null && train.losses!=null){
  text("targeted","훈련 전체에서 첫 답으로 새롭게 맞힌 "+(train.extended_first-train.base_first+train.losses)+
    "문제 중 네 가지 재도전 규칙으로 맞힌 문제는 "+train.added_targeted+"개였습니다. 기존 정답을 잃은 문제는 "+train.losses+"개입니다.");
}

// A wholly synthetic illustration. Nothing from either research archive is used in this exercise.
function svg(tag,attrs){
  const n=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
  return n;
}
function picture(cells){
  const labels=cells.map(([x,y])=>(y+1)+"행 "+(x+1)+"열").join(", ");
  const g=svg("svg",{viewBox:"0 0 80 80",role:"img","aria-label":"4행 4열 그림. 색칠한 칸은 "+labels});
  for(let i=0;i<16;i++){
    const x=i%4,y=Math.floor(i/4),filled=cells.some(([a,b])=>a===x&&b===y);
    g.append(svg("rect",{x:x*20+1,y:y*20+1,width:18,height:18,rx:3,fill:filled?"#126f68":"#dbe5ea"}));
  }
  return g;
}
const shift=(cells,dx)=>cells.map(([x,y])=>[(x+dx+4)%4,y]);
const examples=[[[3,0],[1,1],[2,2]],[[0,1],[1,1],[1,2]],[[0,1],[3,1],[1,2]]];
const sample=[[0,0],[2,1],[2,2]];
$("example").append(picture(sample),el("b","→"),picture(shift(sample,1)));
let round=0,selected=-1;
const letters=["A","B","C"];
function practice(){
  const cells=examples[round], target=shift(cells,1), correct=[1,2,0][round];
  const options=[cells,shift(cells,-1)];
  options.splice(correct,0,target);
  // A simple illustrative selector sometimes drops a cell or declines to answer.
  const program=round===2?-1:cells.some(([x])=>x===3)?0:correct;
  if(program>=0 && program!==correct) options[program]=cells.filter(([x])=>x<3).map(([x,y])=>[x+1,y]);
  $("given").replaceChildren(picture(cells));
  selected=-1;
  $("feedback").hidden=true;
  $("reveal").disabled=true;
  text("your-answer","그림 "+(round+1)+" / 3 · 내 답을 고르세요.");
  const choices=options.map((option,i)=>{
    const button=el("button");
    button.append(picture(option),letters[i]);
    button.setAttribute("aria-pressed","false");
    button.onclick=()=>{
      selected=i;
      choices.forEach((b,j)=>b.setAttribute("aria-pressed",i===j));
      text("your-answer","내 답 "+letters[i]+" · 예시 프로그램 "+(program<0?"응답 없음":letters[program]));
      $("reveal").disabled=false;
    };
    return button;
  });
  $("answers").replaceChildren(...choices);
  $("reveal").onclick=()=>{
    if(selected<0) return;
    choices.forEach(b=>b.disabled=true);
    $("reveal").disabled=true;
    const kept=program===-1?selected:program;
    const verdict=selected===correct?(kept===correct?"정답을 유지했습니다.":"맞힌 답이 오답으로 바뀌었습니다. 정답 손실에 해당합니다."):
      kept===correct?"오답이 정답으로 바뀌었습니다. 이 경우가 교정입니다.":"결합한 답도 오답입니다.";
    text("feedback","정답은 "+letters[correct]+"입니다. "+(program===-1?"프로그램이 답하지 않아 내 답을 남겼습니다. ":
      "프로그램의 "+letters[program]+" 답을 썼습니다. ")+(round===0?"예시 프로그램은 오른쪽 끝을 넘은 칸을 지웠습니다. ":"")+verdict);
    $("feedback").hidden=false;
  };
}
$("again").onclick=()=>{round=(round+1)%examples.length;practice()};
practice();
"""


if __name__ == "__main__":
    main()
