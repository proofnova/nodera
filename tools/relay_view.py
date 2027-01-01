"""Render the validated relay study as one self-contained, offline Korean explorer."""

import argparse
import base64
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "reports" / "relay"

if not __package__:
    sys.path.insert(0, str(ROOT))

from nodera import confirmation, relay  # noqa: E402


def _hash(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode("ascii")


def render(directory=SOURCE):
    initial = relay.load(directory)
    holdout = confirmation.load(Path(directory).parent / "confirmation")
    report = dict(initial=initial, holdout=confirmation.summary(holdout))
    data = json.dumps(report, separators=(",", ":"), sort_keys=True, ensure_ascii=True, allow_nan=False)
    data = data.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    return (
        PAGE.replace("__STYLE_HASH__", _hash(STYLE))
        .replace("__SCRIPT_HASH__", _hash(SCRIPT))
        .replace("__STYLE__", STYLE)
        .replace("__SCRIPT__", SCRIPT)
        .replace("__DATA__", data)
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new standalone HTML file")
    parser.add_argument(
        "--source",
        type=Path,
        default=SOURCE,
        help="relay study directory, next to the confirmation directory",
    )
    args = parser.parse_args(argv)
    try:
        html = render(args.source)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as output:
            output.write(html)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(args.out)


STYLE = """
:root{--ink:#183946;--muted:#526974;--dark:#112f3d;--teal:#086c60;--border:#d8e4e2;--mint:#d8f2e5;
--win:#077160;--tie:#d3dee2;--loss:#b45328;--paper:#f3f6f5;color:var(--ink);background:var(--paper);
font:15px/1.62 "Pretendard","Apple SD Gothic Neo","Noto Sans CJK KR","Malgun Gothic",system-ui,sans-serif;
font-variant-numeric:tabular-nums;letter-spacing:-.025em}
*{box-sizing:border-box}body,p,h1,h2,h3,fieldset{margin:0}body{word-break:keep-all;overflow-wrap:anywhere}
svg{display:block}button,select{cursor:pointer;font:inherit;letter-spacing:inherit;line-height:1.4;color:inherit;
border:1px solid var(--border);border-radius:9px;background:white;padding:7px 11px;min-width:0;max-width:100%}
button:disabled{opacity:.4;cursor:default}button:hover:not(:disabled){border-color:var(--teal)}
a{color:inherit;text-underline-offset:4px}a:hover{text-decoration-thickness:2px}
:is(button,select,summary,a,[tabindex]):focus-visible,input:focus-visible+span{outline:3px solid #2382c6;outline-offset:3px}
h1,h2,h3{line-height:1.38;font-weight:730;letter-spacing:-.045em}h1{font-size:clamp(28px,2.55vw,40px)}h2{font-size:22px}h3{font-size:17px}
.wrap{width:min(93vw,1380px);margin:auto}.row,.between,.key,.brand,nav,.step,.baseline,.facts{display:flex;align-items:center;gap:12px}
.between,nav,.step,.facts{justify-content:space-between}.between,.key{flex-wrap:wrap}.sr{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden;white-space:nowrap}
header{background:var(--dark);color:white}nav{min-height:58px;border-bottom:1px solid #b7e4dc25}.brand{font:700 18px/1 Arial,sans-serif;letter-spacing:.19em}
.brand svg{width:30px;color:#8ae7c4}.brand span{padding:4px 0 4px 15px;border-left:1px solid #507182;font:600 11px/1 system-ui;letter-spacing:.17em;color:#b2d2d4}
nav a{color:#cbe4e6;font-size:13px;text-decoration:none;margin-left:11px}nav a:hover{text-decoration:underline}
.hero{display:grid;grid-template-columns:1fr 34%;align-items:center;padding:20px 0 24px;gap:32px}
.hero p{color:#c6dcde;font-size:14px;max-width:740px;margin:9px 0 14px}.eyebrow{font:650 12px/1.5 system-ui;letter-spacing:.08em;color:#9ceacb;margin-bottom:8px}
#motif{width:100%;height:175px}.decision{font-size:13px;color:#c9e3df;gap:12px;flex-wrap:wrap}
.pill{font-weight:650;font-size:12px;border-radius:6px;display:inline-block;padding:3px 8px;background:#ffebd5;color:#8c401a}
.pill.pass{background:var(--mint);color:#0b6254}.decision .pill{font-size:14px;padding:4px 10px}
main{padding-top:22px}.muted,small,.tip,.hint{color:var(--muted);font-size:13px}.intro{margin:7px 0 14px}
.baseline{padding:4px;background:#e5eceb;border-radius:10px;gap:4px}.baseline span{display:block;padding:6px 14px;cursor:pointer;font-size:14px;color:var(--muted);font-weight:620;border-radius:8px}
.baseline input:checked+span{background:white;box-shadow:0 1px 5px #193e4d24;color:var(--teal)}
#cohorts{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px}
.sheet,.cohort{background:white;border:1px solid var(--border);box-shadow:0 2px 7px #16334309;border-radius:16px;min-width:0}
.cohort{text-align:left;padding:15px 17px;line-height:1.55}.cohort[aria-pressed=true]{border-color:#168277;box-shadow:inset 0 0 0 1px #168277;background:#f9fffb}
.cohort .name{font-size:17px;font-weight:730}.cohort .between{gap:6px}.score{display:block;margin:8px 0 7px;font-weight:670;font-size:14px}
.bar{width:100%;height:11px;overflow:hidden;border-radius:3px}.facts{font-size:13px;margin-top:7px;gap:6px}.win{color:var(--win)}.loss{color:var(--loss)}
.meta{font-size:12px;color:var(--muted);display:block;margin-top:5px}.cohort .check{visibility:hidden;color:var(--teal)}.cohort[aria-pressed=true] .check{visibility:visible}
.tip{margin:10px 0 20px}.panel{display:grid;overflow:hidden}
.chart,.seeds,.measure{padding:22px 25px;min-width:0}.seeds{background:#f9fbfa;border-right:1px solid var(--border);grid-column:1;grid-row:1}
.panel{grid-template-columns:370px minmax(0,1fr)}.chart{grid-column:2;grid-row:1}.seeds h3{font-size:19px}
.seeds p,.measure p{margin:9px 0 13px}.step{margin:13px 0 12px;gap:9px}.step button{border-radius:50%;padding:0;width:35px;height:35px;font:500 24px/1 Arial}
.step label{flex:1}.step select{font-size:16px;font-weight:650;text-align:center;padding:8px 10px;width:100%}
#grid{display:grid;grid-template-columns:repeat(8,1fr);gap:5px}.seed{padding:0;min-height:29px;aspect-ratio:1.08/1;border:1px solid transparent;font:700 15px/1 Arial;border-radius:6px}
.seed.win{background:var(--mint);color:#086456}.seed.tie{background:#e5ecef;color:#415c66}.seed.loss{background:#ffe6d1;color:#8c411e}
.seed[aria-pressed=true]{outline:2px solid var(--ink);outline-offset:1px}.seed:focus-visible{box-shadow:inset 0 0 0 3px white;outline:3px solid #2678b4}
.key{font-size:13px;margin-top:11px}.key b{margin-right:3px}.hint{font-size:12px}.seeds .foot{margin-bottom:0}
#effect{font-size:15px;font-weight:700}.chart h2{font-size:20px}.chart .intro{margin:6px 0 0}
#plot{width:100%;height:clamp(210px,17vw,268px);margin-top:7px;touch-action:pan-y}
#plot text{font-family:inherit;font-size:11px}.scroll{max-width:100%;overflow:auto}.scroll:focus-visible{outline-offset:-3px}
table{width:100%;border-collapse:collapse;text-align:right;font-size:13px;line-height:1.5;white-space:nowrap}
th,td{padding:6px 7px;border-bottom:1px solid #e0e8e7}th{font-weight:550}th:first-child,td:first-child{text-align:left}thead th{color:var(--muted);font-size:12px;vertical-align:bottom}
tr.relay{color:#086658;background:#e9f7ef;font-weight:700}tr.base{background:#fff4e9;color:#87401a}
#lines button{display:flex;align-items:center;gap:7px;border:none;background:none;padding:1px 0;font-size:13px;border-radius:3px;font-weight:600}
#lines button:hover,#lines button[aria-pressed=true]{text-decoration:underline;text-underline-offset:4px}
#lines svg{width:25px;height:10px}.chart .hint{margin:9px 0}
summary{font-weight:620;color:var(--teal);font-size:13px;cursor:pointer}details table{margin-top:8px}
.switches{margin-top:24px}.columns{display:grid;grid-template-columns:1fr 1fr;gap:16px}.measure h3{font-size:18px}.measure td,.measure th{padding:9px 5px}
.measure p:last-child{margin-bottom:0}.guide{margin:25px 0 12px}.guide h2{font-size:18px}.guide p{font-size:14px;margin-top:9px;max-width:1120px;color:var(--muted)}
.guide a{color:var(--teal);display:inline-block;margin-top:12px;font-size:14px;font-weight:600}
footer{padding:12px 0 24px;font-size:12px;color:var(--muted)}
@media(max-width:1120px){.wrap{width:95vw}.hero{grid-template-columns:1fr 31%;gap:14px}.chart,.seeds,.measure{padding:18px}
 .cohort{padding:13px}.panel{grid-template-columns:322px minmax(0,1fr)}#cohorts{gap:10px}#grid{gap:4px}.measure td,.measure th{padding:8px 4px}}
@media(max-width:940px){#cohorts{grid-template-columns:1fr 1fr}.columns{grid-template-columns:1fr}.hero h1{font-size:27px}
 .hero p{font-size:13px}.hero{grid-template-columns:1fr 27%}.panel{grid-template-columns:278px minmax(0,1fr)}.chart,.seeds{padding:16px}
 #lines th,#lines td{padding:7px 4px}#plot{height:217px}.key{gap:8px}.seed{min-height:26px}.chart h2{font-size:18px}}
@media(max-width:760px){.panel{display:flex;flex-direction:column}.seeds{border:0;border-bottom:1px solid var(--border)}#grid{grid-template-columns:repeat(16,1fr)}
 .seeds .step{max-width:285px}.brand span{display:none}.chart,.seeds{padding:18px}nav .row{gap:7px}nav a{margin:0 0 0 6px}
 .hero{display:block;position:relative}.hero h1{width:71%;font-size:25px}.hero p{max-width:100%}#motif{position:absolute;width:28%;height:89px;right:0;top:9px}.seeds .foot{font-size:12px}}
@media(max-width:580px){.wrap{width:calc(100% - 28px)}.brand{font-size:15px;gap:7px}.brand svg{width:25px}nav{min-height:52px}nav a{font-size:12px}
 nav .row a:first-child{display:none}.eyebrow{font-size:10px}.hero h1{font-size:22px}.hero p{font-size:12px;margin:10px 0}.decision{gap:7px;font-size:12px}.decision .pill{font-size:12px}
 main{padding-top:17px}.hero{padding:17px 0 20px}h2,.seeds h3,.chart h2,.measure h3{font-size:18px}
 .muted,.tip,.guide p{font-size:13px}#cohorts{gap:8px}.cohort{padding:11px 10px;border-radius:12px}.cohort .name{font-size:14px}
 .cohort .pill{font-size:11px;padding:2px 4px}.score{display:block;font-size:13px}.facts{font-size:12px;gap:3px}.meta{font-size:11px}
 .chart,.seeds,.measure{padding:15px 14px}#grid{grid-template-columns:repeat(8,1fr);gap:5px}.seed{min-height:27px;max-height:41px;width:100%}
 .step{margin:8px 0 12px}.sheet{border-radius:14px}.columns{gap:12px}.measure table,.chart table,#lines button{font-size:12px}
 thead th{font-size:11px}th,td{padding:6px 4px}#lines svg{width:17px}.measure td,.measure th{padding:8px 3px}.measure p{font-size:13px}
 .chart .between{gap:5px}#effect{font-size:14px}.switches{margin-top:19px}.baseline span{font-size:13px;padding:5px 12px}
 .seeds .step{max-width:none}.seeds .key{justify-content:space-between}.chart .intro{font-size:12px}.cohort .between{gap:3px}
}
@media(max-width:370px){.wrap{width:calc(100% - 20px)}.cohort{padding:10px 8px}.cohort .name{font-size:13px}.cohort .pill{font-size:10px}
 .chart,.seeds,.measure{padding:14px 11px}.hero h1{font-size:20px}.cohort .check{display:none}.facts{font-size:11px}.score{font-size:12px}.meta{font-size:10.5px}
 .measure table,.chart table,#lines button{font-size:11.5px}.measure td,.measure th{padding:8px 2px}.chart details td,.chart details th{padding:6px 2px}#lines button{gap:3px}#lines svg{width:12px}#lines th,#lines td{padding:7px 3px}}
.confirm{margin-top:22px;padding:22px 0 7px;border-top:1px solid #bfd3d1}.confirm h2{font-size:21px}.confirm .columns{margin-top:16px}
.confirm .hint{font-size:13px}.confirm .pill{font-size:13px}.confirm table{margin-top:7px}.confirm .status{display:block;font-size:11px;font-weight:600}
@media(max-width:580px){.confirm h2{font-size:18px}.confirm th,.confirm td{padding:7px 2px}.confirm th{font-size:11px}.confirm table{font-size:12px}}
@media(max-width:370px){.confirm th,.confirm td{padding:6px 1px}.confirm table{font-size:11px}nav .row{gap:2px}nav a{font-size:11px}}
@media print{.sheet,.cohort{box-shadow:none}.step button{display:none}.panel,.measure{break-inside:avoid}}
"""


PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; script-src 'sha256-__SCRIPT_HASH__'; style-src 'sha256-__STYLE_HASH__'">
<meta name="referrer" content="no-referrer">
<meta http-equiv="x-dns-prefetch-control" content="off">
<title>발견을 이어 가는 방법 · NODERA</title>
<style>__STYLE__</style>
</head>
<body>
<header>
 <nav class="wrap" aria-label="탐색">
   <div class="brand"><svg viewBox="0 0 34 38" aria-hidden="true" fill="currentColor"><path d="M17 3 31 11V27L17 35 3 27V11Z M3 11 31 27 M3 27 31 11 M17 3V35" stroke="currentColor" stroke-width="1.8" fill="none"/><circle cx="17" cy="3" r="2.7"/><circle cx="31" cy="11" r="2.7"/><circle cx="31" cy="27" r="2.7"/><circle cx="17" cy="35" r="2.7"/><circle cx="3" cy="27" r="2.7"/><circle cx="3" cy="11" r="2.7"/><circle cx="17" cy="19" r="4.2"/></svg>NODERA <span>RELAY</span></div>
   <div class="row"><a href="#overview">집단 비교</a><a href="#sample">개별 실험</a><a href="#switches">장치별 효과</a><a href="#holdout">후속 검증</a></div>
 </nav>
 <div class="wrap hero">
  <div>
   <div class="eyebrow">첫 실험 · 256개 모의 세계</div>
   <h1>발견을 더 자주 나누면<br>목표에 빨리 닿을까요?</h1>
   <p>네 AI 사회가 모자이크 변환 문제 64개를 함께 풉니다. 한 세대에 네 번씩 새 풀이를 나누고 실험이 겹치지 않게 조율하는 ‘릴레이’ 방식으로 32개를 더 일찍 풀 수 있는지 살펴봤습니다.</p>
   <div class="row decision"><strong class="pill" id="verdict"></strong><span id="decision"></span></div>
  </div>
  <svg id="motif" viewBox="0 0 420 184" role="presentation" aria-hidden="true">
   <defs>
    <g id="tile"><rect width="56" height="56" rx="8" stroke="#6b99a2" fill="#1e495a" />
     <path d="M6 6H26V26Z" fill="#8ce1c3"/><path d="M6 6V26H26Z" fill="#47818a"/>
     <path d="M30 6H50V26H30Z" fill="#f5ca82"/><circle cx="40" cy="16" r="7" fill="#25536a"/>
     <path d="M6 30H26V50H6Z" fill="#6aa9b8"/><path d="M6 50L16 30L26 50Z" fill="#9aebcd"/>
     <path d="M30 30H50V50Z" fill="#f09c64"/><path d="M30 30V50H50Z" fill="#598f99"/>
    </g>
    <g id="spark" fill="#98e2cf"><path d="M0-6 1-1 6 0 1 1 0 6-1 1-6 0-1-1Z"/></g>
   </defs>
   <g fill="none" stroke="#66979e" stroke-width="1.4" stroke-dasharray="4 5">
    <path d="M65 40H120Q140 40 140 62V120Q140 144 165 144H196M65 144H96Q118 144 118 120V62Q118 40 140 40H197"/>
    <path d="M225 40Q260 40 260 72T305 96M225 144Q260 144 260 117T305 90"/>
   </g>
   <use href="#tile" transform="translate(19 12) rotate(-8 28 28)"/><use href="#tile" transform="translate(19 116) rotate(96 28 28)"/>
   <use href="#tile" transform="translate(159 12) rotate(180 28 28)"/><use href="#tile" transform="translate(159 116) rotate(270 28 28)"/>
   <circle cx="344" cy="92" r="71" fill="none" stroke="#547987" stroke-dasharray="2 6"/>
   <rect x="291" y="39" width="106" height="106" rx="16" fill="#246575" stroke="#95dbc9"/>
   <use href="#tile" transform="translate(298 46) scale(.8)"/><use href="#tile" transform="translate(345 46) scale(.8) rotate(90 28 28)"/>
   <use href="#tile" transform="translate(298 93) scale(.8) rotate(270 28 28)"/><use href="#tile" transform="translate(345 93) scale(.8) rotate(180 28 28)"/>
   <g fill="#fbc780"><circle cx="118" cy="100" r="4"/><circle cx="140" cy="80" r="4"/><circle cx="260" cy="68" r="4"/><circle cx="260" cy="118" r="4"/></g>
   <use href="#spark" x="349" y="18"/><use href="#spark" x="93" y="93"/><use href="#spark" x="235" y="157"/><use href="#spark" x="301" y="165"/>
  </svg>
 </div>
</header>
<main class="wrap">
 <noscript>세대별 실험을 탐색하려면 이 HTML 파일을 자바스크립트가 켜진 브라우저에서 열어 주세요.</noscript>
 <section id="overview" aria-labelledby="compare">
  <div class="between">
   <h2 id="compare">릴레이와 어떤 방식을 비교할까요?</h2>
   <div class="baseline" role="radiogroup" aria-label="릴레이의 비교 방식">
    <label><input class="sr" type="radio" name="baseline" value="original"><span>기존 방식</span></label>
    <label><input class="sr" type="radio" name="baseline" value="ledger" checked><span>공동 장부</span></label>
   </div>
  </div>
  <p id="baseline-note" class="muted intro"></p>
  <div id="cohorts" role="group" aria-label="실험 집단 선택"></div>
  <p class="tip">집단을 고르면 아래 실험 기록과 장치별 효과가 바뀝니다. 승·무·패는 같은 세계에서 릴레이가 목표에 더 일찍, 같은 때, 더 늦게 도달한 횟수입니다. 두 방식이 모두 목표에 미달해도 무승부입니다.</p>
 </section>
 <section id="sample" class="panel sheet" aria-label="개별 실험">
  <div class="seeds">
   <h3 id="family"></h3>
   <p class="muted" id="construction"></p>
   <div class="step"><button id="prev" aria-label="이전 시드">‹</button>
    <label><span class="sr">시드 선택</span><select id="seed"></select></label>
    <button id="next" aria-label="다음 시드">›</button></div>
   <div id="grid" role="group" aria-label="64개 시드의 릴레이 결과. 방향키로 이동할 수 있습니다."></div>
   <div class="key"><span class="win"><b>＋</b>승리</span><span><b>＝</b>무승부</span><span class="loss"><b>−</b>패배</span></div>
   <p id="misses" class="muted"></p>
   <p class="hint foot">시드는 같은 문제와 시작 조건을 재현하는 번호입니다. 왼쪽 위부터 번호순입니다. 칸을 고르거나 방향키로 이동하세요.</p>
  </div>
  <div class="chart">
   <div class="between" aria-live="polite" aria-atomic="true"><h2 id="title"></h2><span id="effect"></span></div>
   <p class="muted intro" id="outcome"></p>
   <svg id="plot" role="img" aria-label="여섯 방식의 누적 해결 수"></svg>
   <div class="scroll"><table aria-label="이 세계에서 여섯 방식의 성적">
    <thead><tr><th scope="col">방식</th><th scope="col">32개 도달</th><th scope="col">대기 세대</th><th scope="col">최종 해결</th><th scope="col">반복 쌍</th></tr></thead><tbody id="lines"></tbody>
   </table></div>
   <p class="hint">가로축은 세대, 세로축은 누적 해결 수입니다. 방식 이름을 누르면 해당 선을 강조합니다. 대기는 목표에 도달하기 전까지 마친 세대 수입니다. 1세대에 도달하면 0, 12세대가 끝나도 미달이면 12입니다.</p>
   <details><summary>12세대의 누적 해결 수를 표로 보기</summary>
    <div class="scroll" tabindex="0"><table aria-label="세대별 누적 해결 수"><thead id="timeline-head"></thead><tbody id="timeline"></tbody></table></div>
   </details>
  </div>
 </section>
 <section id="switches" class="switches" aria-labelledby="mechanisms">
  <h2 id="mechanisms"></h2>
  <p class="intro muted">릴레이의 네 변형은 매 라운드가 끝날 때 검증된 풀이를 공유합니다. 두 가지 조건을 바꿨습니다. 실패와 중복을 포함한 시도 기록을 함께 볼지, 각 사회가 맡을 실험을 미리 예약해 같은 라운드에서 중복을 줄일지입니다.</p>
  <div class="columns">
   <article class="sheet measure">
    <h3>네 가지 조합의 성적</h3><p class="muted">선택한 집단의 64개 세계에서 구한 평균입니다.</p>
    <div class="scroll"><table aria-label="네 가지 릴레이 방식의 집단별 평균">
     <thead><tr><th scope="col">방식</th><th scope="col">기록</th><th scope="col">예약</th><th scope="col">대기 세대</th><th scope="col">최종 해결</th><th scope="col">반복 쌍</th></tr></thead><tbody id="arms"></tbody>
    </table></div>
    <p class="muted">반복 쌍은 이미 시도한 두 연산을 같은 순서로 또 조합한 횟수입니다. 어느 사회가 했든 12세대 전체에서 셉니다.</p>
   </article>
   <article class="sheet measure">
    <h3>한 가지 장치만 켰을 때</h3><p class="muted">장치 설정을 하나씩 바꿔 비교했습니다. 실험을 예약하면 후보를 더 많이 뽑아 중복이 생기기 전부터 선택 순서가 달라질 수 있습니다.</p>
    <div class="scroll"><table aria-label="장치를 켜기 전보다 줄어든 평균 대기 세대">
     <thead><tr><th scope="col">켠 장치</th><th scope="col">고정한 조건</th><th scope="col">단축 세대</th><th scope="col">줄어든 반복 쌍</th></tr></thead><tbody id="effects"></tbody>
    </table></div>
    <p class="muted">같은 세계에서 켜기 전 값과 켠 뒤 값의 차이를 평균 냈습니다. 음수는 오히려 늘었다는 뜻입니다. 이 비교는 전체 판정에 쓰지 않았습니다.</p>
   </article>
  </div>
 </section>
 <section class="guide" aria-labelledby="limits">
  <h2 id="limits">무엇을 확인한 실험인가요?</h2>
  <p>모든 방식은 같은 첫 세대로 시작해 한 세계에서 각각 총 4,608회씩 실험합니다. 각 사회는 한 세대에 96개씩 제안합니다. 릴레이에서는 이를 24개씩 네 라운드로 나눕니다. 모든 방식에 같은 비공개 모자이크를 써서 풀이를 검증합니다. 목표에 도달해도 12세대까지 계속합니다.</p>
  <p id="criterion"></p>
  <p>두 과제 유형은 같은 모자이크 연산을 바탕으로 합니다. 기존 방식이나 공동 장부와 비교할 때는 공유 주기와 실험 선택법 등이 함께 달라집니다. 어느 한 장치만의 성과로 해석할 수 없습니다.</p>
  <p>여기서 말하는 속도는 고정된 실험 횟수 안에서 목표까지 기다린 세대 수입니다. 실제 계산 시간이나 통신 비용을 측정하지 않았습니다. 이 결과를 모든 문제나 실제 과학 연구의 속도에 적용할 수 없습니다.</p>
  <a href="https://github.com/proofnova/nodera/blob/f495b636226b1e8517f739084401d5fb988d54ee/docs/relay-protocol.md" target="_blank" rel="noopener noreferrer">실험 전에 공개한 평가 계획 읽기 ↗</a>
 </section>
 <section class="guide confirm" id="holdout" aria-labelledby="confirm-title">
  <div class="between">
   <h2 id="confirm-title">후속 검증 · 새로운 1,024개 세계</h2>
   <strong id="confirm-verdict" class="pill"></strong>
  </div>
  <p>첫 실험 결과를 확인한 뒤 새 검증 계획을 공개했습니다. 첫 실험의 판정은 그대로 두고, 집단마다 새로운 시드 256개로 릴레이와 두 비교 방식만 다시 평가했습니다. 두 실험의 결과를 합산하지 않았습니다.</p>
  <p id="confirm-gate"></p>
  <div class="columns" id="holdout-tables"></div>
  <p class="hint">단축은 비교 방식보다 줄어든 평균 대기 세대입니다. 미달은 목표에 닿지 못한 세계의 수로, 릴레이와 비교 방식 순입니다. 부호검정에서만 무승부를 제외했습니다.</p>
  <a href="https://github.com/proofnova/nodera/blob/14230e0658c671497e1c349affa9921158017fb0/docs/confirmation-protocol.md" target="_blank" rel="noopener noreferrer">후속 검증 전에 공개한 평가 계획 읽기 ↗</a>
 </section>
</main>
<footer class="wrap between"><span>NODERA · A civilization of intelligence</span><span>평가 계획 링크를 누를 때만 인터넷에 연결합니다.</span></footer>
<script id="data" type="application/json">__DATA__</script>
<script>__SCRIPT__</script>
</body>
</html>
"""


SCRIPT = """
"use strict";
const $=id=>document.getElementById(id);
const {initial:report,holdout}=JSON.parse($("data").textContent);
const {cohorts,threshold}=report;
const names={relay:"릴레이",original:"기존 방식",ledger:"공동 장부",shared:"기록만",reserved:"예약만",private:"둘 다 끔"};
const colors={relay:"#047265",original:"#b75322",ledger:"#6c51a4",shared:"#377fac",reserved:"#95547c",private:"#747f63"};
const dash={relay:"none",original:"8 3",ledger:"5 3",shared:"2 3",reserved:"6 3 1 3",private:"1 4"};
const switches=["relay","shared","reserved","private"];
const methods=["relay","original","ledger","shared","reserved","private"];
const signed=(x,places=3)=>(x>0?"+":x<0?"−":"")+Math.abs(x).toFixed(places);
const pText=x=>x<.00001 ? x.toExponential(2) : x.toFixed(5);
const label=c=>(c.family==="mixed"?"혼합형":"계층형")+([60001,80001,110001,130001].includes(c.first_seed)?" A":" B");
function el(tag,text="",cls=""){
  const n=document.createElement(tag);
  n.textContent=text;
  if(cls) n.className=cls;
  return n;
}
function svg(tag,attrs,text=""){
  const n=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
  n.textContent=text;
  return n;
}
function tr(title,cells,cls=""){
  const row=el("tr","",cls), h=el("th");
  h.scope="row";
  h.append(title);
  row.append(h,...cells.map(v=>el("td",v)));
  return row;
}
const all=cohorts.flatMap(c=>["original","ledger"].map(a=>({c,a,...c.comparisons[a]})));
const failed=all.filter(test=>test.result!=="supports");
const first=failed[0] || all[0];
let cohort=first.c, base=first.a, index=0, highlight="";
const row=()=>cohort.observations[index];
const gap=r=>r[base].wait-r.relay.wait;
const status=g=>g>0?"win":g<0?"loss":"tie";
const savings=g=>g===0?"대기 동일":Math.abs(g)+"세대 "+(g>0?"단축":"지연");
const hit=d=>d.wait===12?"미달":(d.wait+1)+"세대";
$("verdict").textContent=report.criterion_met?"첫 실험 전체 기준 충족":"첫 실험 전체 기준 미충족";
if(report.criterion_met) $("verdict").classList.add("pass");
$("decision").textContent=all.length+"개 비교 중 "+(all.length-failed.length)+"개 충족"+
  (failed.length===1?" · "+label(first.c)+"와 "+names[first.a]+" 비교에서 p = "+pText(first.sign_p)+" (기준 ≤ "+threshold+")":"");
$("criterion").textContent="네 집단에서 비교 방식 두 가지를 각각 평가합니다. 여덟 비교 모두 평균 대기가 줄고 승리가 패배보다 많으며 양측 정확 부호검정의 p값이 "+
 threshold+" 이하여야 전체 기준을 충족합니다. 검정에서만 무승부를 제외합니다. 차이가 없다는 가정 아래 각 시드의 승패가 독립이고 확률이 같다고 봅니다. 표시는 반올림했습니다.";
function confirmationResults(){
  const checks=holdout.cohorts.flatMap(c=>Object.values(c.comparisons));
  const passed=checks.filter(t=>t.passes).length;
  $("confirm-verdict").textContent=(holdout.criterion_met?"후속 기준 충족":"후속 기준 미충족")+" · "+passed+" / "+checks.length;
  if(holdout.criterion_met) $("confirm-verdict").classList.add("pass");
  $("confirm-gate").textContent="여덟 비교 모두 승리가 패배보다 많고 양측 정확 부호검정의 p값이 "+holdout.threshold+
    " 이하여야 합니다. 무승부와 미달을 포함해 평균 대기가 "+holdout.minimum_mean_gain.toFixed(2)+
    "세대 이상 줄어야 하고, 목표에 미달한 세계의 수도 비교 방식보다 많아서는 안 됩니다.";
  for(const a of ["original","ledger"]){
    const article=el("article","","sheet measure"), name="릴레이와 "+names[a]+" 비교";
    const table=el("table"), head=table.createTHead().insertRow(), body=table.createTBody();
    table.setAttribute("aria-label","후속 검증 "+name);
    for(const col of ["집단","승·무·패","단축","p값","미달"]){
      const th=el("th",col);
      th.scope="col";
      head.append(th);
    }
    for(const c of holdout.cohorts){
      const d=c.comparisons[a], family=el("span",label(c));
      family.append(el("span",d.passes?"충족":"미충족","status "+(d.passes?"win":"loss")));
      body.append(tr(family,[[d.improved,d.tied,d.worse].join("·"),signed(d.mean_gain),pText(d.sign_p),c.arms.relay.misses+" / "+c.arms[a].misses]));
    }
    article.append(el("h3",name),table);
    $("holdout-tables").append(article);
  }
}
function scores(c){
  const {pairs,improved,tied,worse,mean_gain,sign_p,result}=c.comparisons[base];
  const head=el("span","","between"), name=el("span",label(c),"name");
  const check=el("span"," ✓","check");
  check.setAttribute("aria-hidden",true);
  name.append(check);
  const passed=result==="supports";
  head.append(name,el("span",passed?"충족":"미충족",passed?"pill pass":"pill"));
  const text=mean_gain===0?"평균 대기 동일":"평균 "+Math.abs(mean_gain).toFixed(3)+"세대 "+(mean_gain>0?"단축":"지연");
  const bar=svg("svg",{viewBox:"0 0 "+pairs+" 10",preserveAspectRatio:"none",class:"bar","aria-hidden":true});
  let x=0;
  for(const [n,fill] of [[improved,"#117b6b"],[tied,"#d3dee2"],[worse,"#c36332"]]){
    bar.append(svg("rect",{x,y:0,width:n,height:10,fill}));
    x+=n;
  }
  const facts=el("span","","facts");
  facts.append(el("b",improved+"승","win"),el("b",tied+"무"),el("b",worse+"패","loss"));
  const body=el("span",text,"score");
  const meta=el("span","p = "+pText(sign_p)+" · "+pairs+"개 세계","meta");
  return [head,body,bar,facts,meta];
}
function overview(){
  const original=base==="original";
  $("baseline-note").textContent=original
    ?"기존 방식은 각 사회가 실험을 고르고 세대가 끝날 때 새 풀이를 다른 사회와 나눕니다."
    :"공동 장부는 시도 기록을 모아 한 세대의 실험 384개를 한꺼번에 배분합니다. 릴레이는 96개씩 나눠 다음 라운드에 새 풀이를 활용합니다.";
  cohorts.forEach((c,i)=>{
    const btn=$("cohorts").children[i];
    btn.replaceChildren(...scores(c));
    btn.setAttribute("aria-pressed",c===cohort);
  });
  $("family").textContent=label(cohort)+" · "+cohort.first_seed+"~"+(cohort.first_seed+63);
  $("construction").textContent=cohort.family==="layered"
    ?"각 단계에서 바로 앞 단계의 연산 두 개를 조합해 문제를 만듭니다."
    :"두 번째 단계부터 바로 앞 단계의 연산을 그보다 더 이른 단계의 연산과 조합합니다.";
  $("misses").textContent="12세대까지 목표에 미달한 세계는 릴레이 "+cohort.arms.relay.misses+"개, "+names[base]+" "+cohort.arms[base].misses+"개입니다.";
  $("seed").replaceChildren(...cohort.observations.map(r=>new Option("시드 "+r.seed,r.seed)));
  cohort.observations.forEach((r,i)=>{
    const btn=$("grid").children[i], g=gap(r);
    btn.textContent=g>0?"+":g<0?"−":"=";
    btn.className="seed "+status(g);
    btn.title="시드 "+r.seed+" · "+savings(g);
    btn.setAttribute("aria-label",btn.title);
  });
  mechanisms();
  choose(index);
}
function mechanisms(){
  $("mechanisms").textContent=label(cohort)+" · 기록 공유와 실험 예약의 효과";
  $("arms").replaceChildren(...switches.map(a=>{
    const d=cohort.arms[a];
    return tr(names[a],[["relay","shared"].includes(a)?"공유":"개별",["relay","reserved"].includes(a)?"켬":"끔",
      d.mean_wait.toFixed(3),d.mean_final_solved.toFixed(2),d.mean_repeats.toFixed(1)],a==="relay"?"relay":"");
  }));
  const effects=[
    ["기록 공유","예약 끔","share_without_reservations"],["기록 공유","예약 켬","share_with_reservations"],
    ["실험 예약","개별 기록","reserve_with_private_memory"],["실험 예약","기록 공유","reserve_with_shared_memory"]
  ];
  $("effects").replaceChildren(...effects.map(([name,setting,key])=>{
    const d=cohort.effects[key];
    return tr(name,[setting,signed(d.mean_wait_saved),signed(d.mean_repeats_avoided,1)]);
  }));
}
function setFocus(a){
  highlight=highlight===a?"":a;
  for(const b of $("lines").querySelectorAll("button")) b.setAttribute("aria-pressed",b.dataset.arm===highlight);
  draw();
}
function choose(i){
  index=Math.max(0,Math.min(63,i));
  const r=row(), g=gap(r);
  $("seed").value=r.seed;
  $("prev").disabled=index===0;
  $("next").disabled=index===63;
  Array.from($("grid").children).forEach((btn,j)=>{
    btn.setAttribute("aria-pressed",index===j);
    btn.tabIndex=index===j?0:-1;
  });
  $("title").textContent="시드 "+r.seed+" · 누적 해결 수";
  $("effect").textContent=savings(g);
  $("effect").className=status(g);
  $("outcome").textContent="32개 도달 시점은 릴레이 "+hit(r.relay)+", "+names[base]+" "+hit(r[base])+"입니다.";
  $("lines").replaceChildren(...methods.map(a=>{
    const d=r[a], button=el("button"), swatch=svg("svg",{viewBox:"0 0 25 10","aria-hidden":true});
    swatch.append(svg("line",{x1:1,x2:24,y1:5,y2:5,stroke:colors[a],"stroke-width":3,"stroke-dasharray":dash[a],"stroke-linecap":"round"}));
    button.setAttribute("aria-pressed",a===highlight);
    button.setAttribute("aria-label",names[a]+" 선 강조");
    button.dataset.arm=a;
    button.onclick=()=>setFocus(a);
    button.append(swatch,names[a]);
    return tr(button,[hit(d),d.wait,d.solved[11],d.repeats],a==="relay"?"relay":a===base?"base":"");
  }));
  $("timeline").replaceChildren(...r.relay.solved.map((_,i)=>tr(String(i+1),methods.map(a=>r[a].solved[i]))));
  draw();
}
function draw(){
  const graph=$("plot"), w=graph.clientWidth,h=graph.clientHeight, r=row();
  if(w<90 || h<70) return;
  const left=26,right=w-16,top=16,bottom=h-25;
  const x=i=>left+(right-left)*(i/11), y=n=>bottom-(bottom-top)*(n/64);
  graph.setAttribute("viewBox","0 0 "+w+" "+h);
  graph.setAttribute("aria-label","시드 "+r.seed+"의 세대별로 해결한 문제 수. "+
    (highlight?names[highlight]+"의 누적 해결 수 "+r[highlight].solved.join(", ")+". ":"")+"아래 표에서 여섯 방식 전체를 확인할 수 있습니다.");
  const nodes=document.createDocumentFragment();
  const add=(tag,attrs,text)=>nodes.append(svg(tag,attrs,text));
  for(const n of [0,16,32,48,64]){
    add("line",{x1:left,x2:right,y1:y(n),y2:y(n),stroke:n===32?"#9c622d":"#dbe5e4","stroke-dasharray":n===32?"5 3":"3 3"});
    add("text",{x:left-7,y:y(n)+4,fill:n===32?"#85441a":"#536974","text-anchor":"end"},n);
  }
  for(let i=0;i<12;i++){
    add("text",{x:x(i),y:h-5,"text-anchor":"middle",fill:"#526974"},i+1);
  }
  add("rect",{x:right-70,y:y(32)-19,width:70,height:17,fill:"#ffeed9",rx:4});
  add("text",{x:right-35,y:y(32)-7,"text-anchor":"middle",fill:"#80441a"},"목표 32개");
  const rank=a=>a===highlight?3:a==="relay"?2:a===base?1:0;
  for(const a of [...methods].sort((a,b)=>rank(a)-rank(b))){
    const main=highlight?a===highlight:a==="relay"||a===base;
    const d=r[a], points=d.solved.map((n,i)=>x(i)+","+y(n)).join(" ");
    add("polyline",{points,stroke:colors[a],fill:"none","stroke-width":main?2.9:1.7,"stroke-linejoin":"round","stroke-linecap":"round",
      "stroke-dasharray":dash[a],opacity:main ? 1 : highlight ? .23 : .72});
    if(main) d.solved.forEach((n,i)=>{
      add("circle",{cx:x(i),cy:y(n),r:d.wait===i?5.2:2.7,stroke:"white","stroke-width":1.2,fill:colors[a]});
    });
  }
  graph.replaceChildren(nodes);
}
for(const c of cohorts){
  const btn=el("button","","cohort");
  btn.onclick=()=>{if(c!==cohort){cohort=c;index=0;highlight="";overview()}};
  $("cohorts").append(btn);
}
for(const input of document.querySelectorAll("input[name=baseline]")){
  input.checked=input.value===base;
  input.onchange=()=>{base=input.value;highlight="";overview()};
}
cohort.observations.forEach((r,i)=>{
  const btn=el("button");
  btn.onclick=()=>choose(i);
  $("grid").append(btn);
});
$("grid").onkeydown=e=>{
  const columns=getComputedStyle($("grid")).gridTemplateColumns.split(" ").length;
  const target={ArrowRight:index+1,ArrowLeft:index-1,ArrowUp:index-columns,ArrowDown:index+columns,Home:0,End:63}[e.key];
  if(typeof target==="number"){
    e.preventDefault();
    choose(target);
    $("grid").children[index].focus();
  }
};
$("prev").onclick=()=>choose(index-1);
$("next").onclick=()=>choose(index+1);
$("seed").onchange=e=>choose(Number(e.target.value)-cohort.first_seed);
const header=el("tr");
for(const title of ["세대",...methods.map(a=>names[a])]){
  const h=el("th",title);
  h.scope="col";
  header.append(h);
}
$("timeline-head").append(header);
overview();
confirmationResults();
if(typeof ResizeObserver==="function") new ResizeObserver(draw).observe($("plot"));
else window.addEventListener("resize",draw);
"""


if __name__ == "__main__":
    main()
