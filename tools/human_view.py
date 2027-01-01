"""Build the self-contained Korean human comparison from the published, checked tables."""

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from nodera import comparison  # noqa: E402


def _digest(text):
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def render(root=ROOT / "reports"):
    data = comparison.inspect(root)
    blob = json.dumps(data, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    blob = blob.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return (
        PAGE.replace("__STYLE_HASH__", _digest(STYLE))
        .replace("__SCRIPT_HASH__", _digest(SCRIPT))
        .replace("__STYLE__", STYLE)
        .replace("__SCRIPT__", SCRIPT)
        .replace("__JSON__", blob)
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True, help="new standalone HTML file")
    args = p.parse_args()
    try:
        html = render()
        args.out.parent.mkdir(exist_ok=True, parents=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as f:
            f.write(html)
    except (ValueError, OSError) as exc:
        p.error(str(exc))


STYLE = """
*{box-sizing:border-box}body,h1,h2,h3,p{margin:0}
:root{font:16px/1.6 "Pretendard","Noto Sans CJK KR","Apple SD Gothic Neo","Malgun Gothic",sans-serif;
color:#132b38;background:#f5f7f7;letter-spacing:-.023em;font-variant-numeric:tabular-nums;word-break:keep-all;overflow-wrap:anywhere}
.wrap{width:min(1190px,92vw);margin:auto}header{background:#0d2032;color:white}nav,.row,.legend,.tabs,.line,.foot{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
nav,.row,.foot{justify-content:space-between}nav{min-height:68px;border-bottom:1px solid #334756;font-size:14px}
a{color:inherit;text-underline-offset:4px}nav a{text-decoration:none;color:#d1dfe2}.brand{display:flex;gap:12px;align-items:center;color:#b6fae7;font:bold 18px/1 Arial;letter-spacing:.18em}
.hero{padding:34px 0 40px;display:grid;grid-template-columns:1fr auto;gap:22px;align-items:center}
.kicker{letter-spacing:.12em;color:#77e3c5;font:bold 12px/1.6 Arial}h1{font-size:clamp(27px,3.2vw,43px);line-height:1.32;margin:9px 0 15px;letter-spacing:-.055em}
header p{color:#c8dbe1;max-width:780px}.hero aside{padding:0 4px 0 30px;border-left:1px solid #496070;color:#bde7db;font-size:14px}.hero strong{color:white;font:bold 42px/1.4 Arial;display:block}
main{padding:26px 0}section,.cards{margin-bottom:22px}section,.cards article{border-radius:16px;border:1px solid #dbe4e5;background:white;padding:clamp(17px,2.3vw,28px)}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.cards h2{font-size:18px}.cards strong{display:block;font-size:27px;margin:14px 0 4px;line-height:1.3}
.pill{border-radius:6px;font-size:13px;font-weight:bold;background:#fbe7d9;color:#923f1d;padding:3px 8px}.yes{color:#006759;background:#d7f4ec}
h2{font-size:clamp(21px,2.3vw,27px);line-height:1.38;letter-spacing:-.04em}h3{font-size:18px}.muted,.hint{color:#526775;font-size:14px}.hint{margin-top:9px}
button,select{font:inherit;cursor:pointer;background:#fff;border:1px solid #d3dedf;min-height:38px;border-radius:8px;color:inherit;padding:6px 12px;font-size:14px;max-width:100%}
button[aria-pressed=true]{background:#15374a;color:white;border-color:#15374a}button:hover,select:hover{border-color:#176657}
:focus-visible{outline:3px solid #298bcd;outline-offset:3px}.tabs{gap:6px}
.bars{display:grid;gap:14px;margin:24px 0 18px}.line{display:grid;grid-template-columns:110px 1fr 86px}.line strong{text-align:right;font-size:19px}
meter{display:block;width:100%;height:16px;background:#edf2f3;border:0;border-radius:6px;appearance:none}
meter::-webkit-meter-bar{border:0;background:#edf2f3;border-radius:6px;height:16px}
meter::-webkit-meter-optimum-value{background:#247a74;border-radius:6px}meter::-moz-meter-bar{background:#247a74;border-radius:6px}
#machine::-webkit-meter-optimum-value{background:#3e59a6}#machine::-moz-meter-bar{background:#3e59a6}
.note{font-size:14px;padding:13px 16px;background:#eff5f6;border-radius:9px;color:#344e5a}
.explore{display:grid;grid-template-columns:1.22fr 1fr;gap:32px;border-top:1px solid #dde6e9;padding-top:23px;margin-top:24px}
.legend{gap:12px;margin:14px 0}.swatch{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px}
#matrix{display:grid;grid-template-columns:repeat(25,minmax(0,1fr));gap:4px}
#matrix button{position:relative;aspect-ratio:1;min-height:0;min-width:0;padding:0;border:0;border-radius:3px;display:flex;align-items:center;justify-content:center;font:600 10px/1 Arial;color:white}
#matrix button[aria-pressed=true]{outline:2px solid #132b38;outline-offset:2px;z-index:1}
#matrix button:focus-visible{box-shadow:0 0 0 4px #f3b746;z-index:2}.human{background:#247a74}.machine{background:#3e59a6}.both{background:#9b551b}.none{background:#e1e7ec}
#matrix button.none{color:#44576c}.legend span{font-size:13px}.detail{padding:22px;background:#f5f8fa;border-radius:12px;align-self:start;min-width:0}
.detail h3{font-weight:bold;font-size:23px;margin:8px 0}.detail .row{margin-bottom:14px}.detail a{font-size:14px;color:#075d68}
#detail{min-height:72px;margin:12px 0}#who{font-size:14px;color:#314e5a}.detail select{width:100%}
#selected{font:600 15px/1.5 monospace;color:#315174}#counts{font-size:15px;margin:15px 0}.foot{font-size:13px;color:#566570;margin-bottom:15px}
hr{border:none;border-top:1px solid #dbe5e9;margin:18px 0}section p+p{margin-top:10px}
@media(max-width:900px){.cards{gap:9px}.cards article{padding:15px}.cards h2{font-size:16px}.cards strong{font-size:23px}.explore{grid-template-columns:1fr;gap:18px}.hero{grid-template-columns:1fr}.hero aside{display:none}#matrix{gap:6px}}
@media(max-width:690px){.cards{grid-template-columns:1fr}.cards strong{margin-top:6px}.line{grid-template-columns:85px 1fr 65px;font-size:14px;gap:7px}.line strong{font-size:16px}
.hero{padding:24px 0 29px}.detail{padding:15px}#matrix{grid-template-columns:repeat(16,minmax(0,1fr));gap:3px}#matrix button{font-size:9px}.brand{font-size:15px}.legend{gap:8px}nav{font-size:13px}nav a:first-child{display:none}.wrap{width:94vw}}
"""

PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-__STYLE_HASH__'; script-src 'sha256-__SCRIPT_HASH__'">
<title>사람과 NODERA의 답을 비교하다</title><style>__STYLE__</style></head>
<body><header><div class="wrap"><nav>
<div class="brand"><svg width="28" height="32" viewBox="0 0 34 38" fill="currentColor" aria-hidden="true"><path d="M17 3 31 11V27L17 35 3 27V11Z M3 11 31 27 M3 27 31 11 M17 3V35" stroke="currentColor" stroke-width="1.6" fill="none"/><circle cx="17" cy="3" r="2.7"/><circle cx="31" cy="11" r="2.7"/><circle cx="31" cy="27" r="2.7"/><circle cx="17" cy="35" r="2.7"/><circle cx="3" cy="11" r="2.7"/><circle cx="3" cy="27" r="2.7"/><circle cx="17" cy="19" r="4.2"/></svg>NODERA</div>
<div class="tabs"><a href="#tasks">그림 400문제</a><a href="#interpret">해석과 한계</a></div></nav>
<div class="hero"><div><div class="kicker">HUMAN COMPARISONS &nbsp; / &nbsp; 01</div>
<h1>사람과 프로그램은 어디서 달랐을까?</h1>
<p>주어진 식을 계산하고, 가장 짧은 경로를 찾고, 그림에서 규칙을 추론했습니다. 세 전용 프로그램을 실제 참가자의 공개 기록과 각각 비교했습니다.</p></div><aside>사전 기준 충족<strong id="score"></strong>세 과제의 점수는 합산하지 않습니다.</aside></div></div></header>
<main class="wrap">
<noscript>저장한 파일을 자바스크립트가 켜진 브라우저에서 열어 주세요.</noscript>
<div class="cards">
<article><div class="row"><h2>알파벳 계산</h2><span class="pill" id="alphabet"></span></div><strong id="accuracy"></strong><p class="muted" id="letters"></p></article>
<article><div class="row"><h2>점검 경로 계획</h2><span class="pill" id="panel"></span></div><strong id="routes"></strong><p class="muted" id="distance"></p></article>
<article><div class="row"><h2>그림 규칙 추론</h2><span class="pill" id="induction"></span></div><strong id="puzzles"></strong><p class="muted" id="reference"></p></article>
</div>
<section id="tasks"><div class="row"><h2>같은 그림 400문제, 누가 풀었을까요?</h2><div class="tabs" aria-label="시도 횟수">
<button id="first" aria-pressed="true">첫 시도</button><button id="three" aria-pressed="false">세 번 이내</button></div></div>
<p class="hint" id="criterion"></p>
<div class="bars">
<label class="line">사람 평균<meter id="people" max="1"></meter><strong id="pr"></strong></label>
<label class="line">NODERA<meter id="machine" max="1"></meter><strong id="mr"></strong></label>
</div><p class="note" id="explain"></p>
<div class="explore"><div>
<h3>문제마다 한 칸씩</h3>
<p class="hint">사람 쪽은 한 명이라도 맞히면 풀었다고 표시합니다. 위 그래프의 평균 정답률과 기준이 다릅니다. 방향키로도 이동할 수 있습니다.</p>
<div class="legend" id="legend"></div><div id="matrix" role="group" aria-label="그림 문제 선택"></div>
</div><div class="detail">
<div class="row"><label for="category">어떤 문제를 볼까요?</label><span class="muted" id="available"></span></div>
<select id="category"><option value="all">전체 문제</option><option value="machine">프로그램만 푼 문제</option><option value="human">사람만 푼 문제</option><option value="both">양쪽 모두 푼 문제</option><option value="none">양쪽 모두 못 푼 문제</option></select>
<hr><div aria-live="polite"><div class="row"><span id="selected"></span><div class="tabs"><button id="prev" aria-label="이전 문제">←</button><button id="next" aria-label="다음 문제">→</button></div></div>
<h3 id="outcome"></h3><p id="detail"></p><p id="who"></p></div>
<hr><a target="_blank" rel="noopener noreferrer" id="source">ARC 원문에서 문제와 정답 보기 ↗</a>
</div></div>
<p id="counts"></p>
<p class="hint">사후에 두 쪽의 정답을 합쳐 본 결과입니다. 실제 협업에서 답을 고를 때는 정답을 미리 알 수 없습니다.</p>
</section>
<section id="interpret"><h2>이 결과에서 읽을 수 있는 것</h2>
<p class="hint">알파벳 계산에는 사람이 작성한 규칙을 주었습니다. 처음 보는 식만 비교하면 세 참가자도 전부 맞혔습니다. 경로 계획에서는 서로 다른 식별자가 두 개 이상인 여섯 배치만 골라 각각 가장 짧은 기록과 비교했습니다. 시간은 재지 않았습니다.</p>
<p class="hint">그림 추론은 H-ARC 참가자와 같이 각 문제의 첫 시험 입력만 사용했습니다. 그림의 크기와 모든 칸이 같아야 정답입니다. 문제가 공개되어 있어 사전 노출을 배제할 수 없습니다. 이 세 비교로 일반 지능의 우위를 판단할 수 없습니다.</p></section>
<div class="foot"><span>외부 링크를 누를 때만 인터넷에 연결합니다.</span><a target="_blank" rel="noopener noreferrer" href="https://github.com/proofnova/nodera/blob/main/docs/human.md">평가 계획과 검증 방법 읽기 ↗</a></div>
</main>
<script id="data" type="application/json">__JSON__</script><script>__SCRIPT__</script></body></html>
"""

SCRIPT = """
"use strict";
const $=s=>document.getElementById(s), set=(id,t)=>$(id).textContent=t;
const {summary,studies,tasks}=JSON.parse($("data").textContent), arc=studies.induction, alpha=studies.alphabet.views.all, panel=studies.panel.overall;
const pct=x=>(x*100).toFixed(2)+"%", fmt=n=>n.toLocaleString("ko-KR");
const names={human:"사람만",machine:"프로그램만",both:"양쪽 모두",none:"양쪽 미해결"};
const keys={human:"H",machine:"N",both:"+",none:"–"};
set("score",Object.values(summary.decisions).filter(Boolean).length+" / 3");
for(const [id,yes] of Object.entries(summary.decisions)){
 set(id,yes?"충족":"미충족");$(id).classList.toggle("yes",yes);
}
set("accuracy","정답률 "+pct(alpha.machine_mean_pct/100));
set("letters",fmt(alpha.rows)+"회 판단에서 참가자 평균은 "+alpha.human_mean_pct.toFixed(2)+"%, 최고는 "+alpha.best_human_pct.toFixed(2)+"%였습니다.");
set("routes",panel.layouts+"개 중 "+panel.shorter+"개 우세");
set("distance","사람의 최단 기록보다 "+panel.shorter+"개 배치에서 짧고 "+panel.longer+"개에서 길었습니다.");
set("puzzles","첫 답 "+arc.first.machine_solved+" / "+arc.tasks);
set("reference","사람 평균은 "+pct(arc.first.human_rate)+"였습니다. 프로그램은 "+summary.no_grid_proposed+"문제에서 답을 내지 못했습니다.");
let mode="first", selected=tasks.findIndex(t=>t.machine_three&&!t.human_three);
if(selected<0)selected=0;
const state=r=>r["human_"+mode]?(r["machine_"+mode]?"both":"human"):(r["machine_"+mode]?"machine":"none");
const matching=()=>tasks.map((r,i)=>i).filter(i=>$("category").value==="all"||$("category").value===state(tasks[i]));
const cells=tasks.map((t,i)=>{
 const b=document.createElement("button");b.onclick=()=>{$("category").value="all";choose(i)};$("matrix").append(b);return b;
});
function choose(i){
 selected=i;
 const t=tasks[i], group=matching(), h=t["human_"+mode], m=t["machine_"+mode];
 set("available",(group.indexOf(i)+1)+" / "+group.length);
 set("selected",t.task.split(".")[0]);
 set("outcome",names[state(t)]+(state(t)==="none"?"":" 정답"));
 set("detail","이 문제에 응답한 "+t.participants+"명 중 "+h+"명이 맞혔습니다. 프로그램은 "+(m?"정답을 찾았습니다.":t.proposals?"답을 냈지만 틀렸습니다.":"적합한 규칙을 찾지 못해 답을 내지 않았습니다."));
 set("who","사람 정답률 "+pct(h/t.participants)+" · 프로그램이 낸 후보 "+t.proposals+"개");
 $("source").href="https://github.com/fchollet/ARC-AGI/blob/"+arc.arc_commit+"/data/evaluation/"+t.task;
 cells.forEach((b,j)=>{b.tabIndex=i===j?0:-1;b.setAttribute("aria-pressed",i===j)});
}
function update(){
 const horizon=arc[mode];
 for(const k of ["first","three"])$(k).setAttribute("aria-pressed",k===mode);
 $("people").value=horizon.human_rate;$("machine").value=horizon.machine_rate;
 set("pr",pct(horizon.human_rate));set("mr",pct(horizon.machine_rate));
 set("criterion","참가자 "+arc.participants+"명이 각자 일부 문제를 풀었습니다. 사람의 정답률은 문제별 정답자 비율 400개를 같은 비중으로 평균했습니다.");
 set("explain",mode==="first"?"첫 답이 사전에 정한 주 지표입니다. 프로그램이 답을 내지 않은 문제도 오답으로 셉니다.":"사람은 답을 제출할 때마다 정답 여부를 알 수 있었습니다. 프로그램은 피드백 없이 최대 세 개의 답을 미리 정했습니다.");
 const counts={human:0,machine:0,both:0,none:0};
 tasks.forEach((t,i)=>{
  const k=state(t),b=cells[i];counts[k]++;b.className=k;b.textContent=keys[k];
  b.title=t.task+" · "+names[k];b.setAttribute("aria-label",b.title);
 });
 $("legend").replaceChildren();
 for(const k in counts){
  const label=document.createElement("span"), dot=document.createElement("i");
  dot.className="swatch "+k;label.append(dot,keys[k]+" "+names[k]+" "+counts[k]);$("legend").append(label);
 }
 set("counts","사람이 한 명이라도 푼 문제는 "+(counts.human+counts.both)+"개입니다. 프로그램만 푼 "+counts.machine+"개를 더하면 총 "+(arc.tasks-counts.none)+"개입니다.");
 $("category").value="all";choose(selected);
}
function step(s){const g=matching();choose(g[(g.indexOf(selected)+g.length+s)%g.length])}
$("category").onchange=()=>choose(matching()[0]);
$("first").onclick=()=>{mode="first";update()};$("three").onclick=()=>{mode="three";update()};
$("prev").onclick=()=>step(-1);$("next").onclick=()=>step(1);
$("matrix").onkeydown=e=>{
 const width=getComputedStyle($("matrix")).gridTemplateColumns.split(" ").length;
 const j={ArrowUp:selected-width,ArrowDown:selected+width,ArrowLeft:selected-1,ArrowRight:selected+1,Home:0,End:cells.length-1}[e.key];
 if(typeof j==="number"){e.preventDefault();$("category").value="all";choose(Math.max(0,Math.min(cells.length-1,j)));cells[selected].focus()}
};
update();
"""

if __name__ == "__main__":
    main()
