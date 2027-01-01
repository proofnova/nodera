"""Build an offline Korean viewer for first-vintage unemployment forecasts."""

import argparse
import csv
import io
import json
import sys
from fractions import Fraction
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import vintage_bounds
from nodera.academy import require
from nodera.comparison import _published, _read
from tools.apprentice_view import _hash

ROOT = Path(__file__).resolve().parents[1] / "reports"


def views(root):
    root = Path(root)
    require(not (root / "vintages").is_symlink())
    bounds = vintage_bounds.verify(root)
    report = _published(root, "vintages")
    raw = _read(root / "vintages" / "trials.csv", report["trials_sha256"])
    rows = []
    for r in csv.DictReader(io.StringIO(raw)):
        # Every comparison in the slider can use integers in units of 1/300 pp.
        values = [Fraction(r[key]) * 300 for key in ("prior", "mean30", "first_release")]
        require(all(v.denominator == 1 and 0 <= v <= 30000 for v in values))
        rows.append([int(v) for v in values])
    require(not report["criterion_met"] and bounds["common_weight_interval_open"] == ["0", "120/1271"])
    require([p["criterion_met"] for p in report["periods"].values()] == [False, True])
    return rows


def _card(index, dates):
    rows = []
    for j, label in enumerate(("혼합 예측", "전년 값", "30년 평균")):
        key = f"{index}-{j}"
        rows.append(
            f'<div class="metric"><span>{label}</span>'
            '<svg viewBox="0 0 1000 8" preserveAspectRatio="none" aria-hidden="true">'
            f'<rect id="bar{key}" width="0" height="8"/></svg><b id="val{key}"></b></div>'
        )
    return (
        f'<article><div class="line"><h3>{dates}</h3><b class="pill" id="state{index}"></b></div>'
        + "".join(rows)
        + f'<p class="note" id="wins{index}"></p></article>'
    )


PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-@style@'; script-src 'sha256-@script@'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>1월 실업률 예측 실험실 · NODERA</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f5;color:#132942;font:15px/1.55 system-ui,sans-serif;word-break:keep-all;font-variant-numeric:tabular-nums}
main{max-width:1072px;margin:auto;padding:0 28px 36px}header,.line,.brand,.controls,.key,.choices{display:flex;align-items:center;gap:12px}
header,.line{justify-content:space-between}header{padding:22px 0;color:#516474;font-size:13px}
.brand{color:#132942;font-size:16px;font-weight:800;letter-spacing:.17em;gap:9px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(26px,3.5vw,40px);letter-spacing:-.055em;line-height:1.2;margin:8px 0 12px}
h2{font-size:21px;letter-spacing:-.04em}h3{font-size:19px;letter-spacing:-.02em}
.hero{display:grid;grid-template-columns:1.1fr 1fr;align-items:center;gap:30px;background:#102a41;color:white;border-radius:22px;padding:30px 32px}
.eyebrow{font-size:13px;font-weight:700;color:#94eed9;letter-spacing:.03em}.hero p{color:#ccdae6;font-size:14px}
.hero strong{display:inline-block;background:#21425a;color:#fff1ce;border-radius:7px;padding:6px 12px;margin-top:17px;font-size:14px}
.panel{border-radius:15px;padding:20px 22px;background:#fff;color:#132942}
button,select,input{font:inherit;color:inherit;accent-color:#087661;cursor:pointer}button,select{background:white;border:1px solid #cdd8df;border-radius:9px;padding:7px 12px;font-size:14px;font-weight:600}
button:disabled{opacity:.4;cursor:default}button:hover:not(:disabled),button[aria-pressed=true]{background:#dff6ee;border-color:#2c917d;color:#075d50}
:focus-visible{outline:3px solid #cb7418;outline-offset:3px}input[type=number]{font-weight:750;color:#096d5e;max-width:99px;text-align:right;border:1px solid #bfced4;border-radius:7px;padding:5px;cursor:text}
input[type=range]{width:100%;height:26px;margin:9px 0 0}.choices{gap:6px;flex-wrap:wrap;margin-top:12px}.choices button{flex:1;white-space:nowrap;padding:6px 8px;font-size:13px}
.small,.note,footer{font-size:13px;color:#526779}.summary{margin:24px 0 13px}.summary strong{color:#075f54;font-size:14px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}article,.plot{background:white;padding:20px 24px;border:1px solid #dce5e7;border-radius:16px}
.pill{font-size:13px;border-radius:20px;background:#fff0df;color:#92451e;padding:4px 10px}.pill.good{background:#def5ec;color:#086652}
.metric{display:grid;grid-template-columns:69px 1fr 83px;gap:12px;align-items:center;margin:12px 0;font-size:14px}
.metric svg{height:9px;width:100%;border-radius:6px;background:#edf1f3;fill:#9aacbb}.metric b{text-align:right}
.metric:nth-child(2){color:#086956;font-weight:700}.metric:nth-child(2) svg{fill:#09806a}
.note{border-top:1px solid #e4ebed;padding-top:11px;margin-top:14px}
.insight{font-size:14px;color:#34515c;padding:15px 3px 19px}.insight b{color:#086755}
.plot .line{flex-wrap:wrap}.controls{gap:6px}.key{font-size:13px;color:#49606e;flex-wrap:wrap}
.key b:before{content:"";display:inline-block;width:17px;margin:0 6px 3px 0;border-top:3px solid #142e4b}.key .teal:before{border-top:3px dashed #07816a}
#chart{display:block;width:100%;height:148px;margin:6px 0;cursor:crosshair}.years{display:flex;justify-content:space-between}
.detail{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;border-top:1px solid #e2e9ea;margin-top:13px;padding-top:14px;font-size:13px;color:#526779}
.detail b{display:block;color:#162d46;font-size:18px}.detail div:nth-child(2) b{color:#08735f}footer{margin-top:17px}
@media(max-width:810px){.hero,.grid{grid-template-columns:1fr}.hero{padding:22px;gap:20px}.summary{flex-wrap:wrap;gap:3px}.key{margin-top:10px}}
@media(max-width:520px){main{padding:0 13px 24px}header{font-size:11px;gap:4px}.brand{font-size:13px}.hero{padding:18px 15px}.panel,article,.plot{padding:16px}.metric{grid-template-columns:65px 1fr 75px;gap:8px}.detail{grid-template-columns:repeat(2,1fr)}.choices button{padding:8px 5px}h2{font-size:19px}.hero strong{font-size:13px}.plot .line{gap:8px}}
</style></head>
<body><main>
<header><div class="brand"><svg width="26" height="30" viewBox="0 0 28 32" aria-hidden="true"><path d="M14 2 26 9V23L14 30 2 23V9ZM2 9 26 23M26 9 2 23M14 2V30" fill="none" stroke="#08735f" stroke-width="2"/><circle cx="14" cy="16" r="4" fill="#08735f"/></svg>NODERA</div><span>연구 노트　/　미국 실업률 · 1986–2025</span></header>
<section class="hero"><div><div class="eyebrow">실시간 자료로 다시 본 40년</div>
<h1>장기 평균을 얼마나 섞을까?</h1>
<p>각 해에 공개돼 있던 자료로 다음 해 1월 실업률을 예측했습니다. 장기 평균의 비중을 바꿔 두 기간의 오차를 비교해 보세요.</p>
<strong>사전 판정 미달　·　25% 고정 시 2개 기간 중 1개 통과</strong></div>
<div class="panel"><div class="line"><label for="weight"><b>30년 평균 비중</b></label>
<span><input id="weight" type="number" min="0" max="100" step="0.01" value="25" aria-describedby="hint"> %</span></div>
<input id="slider" type="range" min="0" max="100" step="0.01" value="25" aria-label="30년 평균 비중 조절" aria-describedby="hint">
<div class="line small" id="hint"><span>전년 값만</span><span>30년 평균만</span></div>
<div class="choices"><button data-value="0">0%</button><button data-value="5">5%</button><button data-value="25">등록값 25%</button><button data-value="100">100%</button></div></div></section>
<noscript>비중을 바꾸고 연도별 결과를 살펴보려면 자바스크립트를 켜세요.</noscript>
<div class="line summary"><h2>평균절대오차 <span class="small">단위 %p · 작을수록 정확</span></h2>
<strong id="status" role="status"></strong></div>
<div class="grid">@cards@</div>
<p class="insight"><b>사후 검토</b>　두 기간 모두 개선된 범위는 <b>0 &lt; 장기 평균 비중 &lt; 120/1271</b>입니다. 상한은 약 9.44%이며 두 경계의 동률은 제외합니다. 결과를 본 뒤 찾은 범위이므로 사전 판정은 바뀌지 않습니다.</p>
<section class="plot"><div class="line"><h2>해마다 달라진 예측과 실제 값</h2>
<div class="controls"><button id="prev" aria-label="이전 연도">←</button><select id="year" aria-label="확인할 1월"></select><button id="next" aria-label="다음 연도">→</button></div></div>
<div class="key"><b>최초 발표값</b><b class="teal">혼합 예측</b><span>그래프에서 연도를 선택하세요.</span></div>
<svg id="chart" viewBox="0 0 960 150" preserveAspectRatio="none" role="img" aria-label="1986년부터 2025년까지 1월 실업률과 혼합 예측의 추이. 연도 선택기에서 수치를 확인할 수 있습니다.">
<path d="M0 25H960M0 75H960M0 125H960" stroke="#dfe7e9" stroke-dasharray="4 5"/>
<path id="guide" stroke="#8b9ba7" stroke-width="1.5"/>
<polyline id="actual" fill="none" stroke="#142e4b" stroke-width="3" stroke-linejoin="round"/>
<polyline id="pred" fill="none" stroke="#07816a" stroke-dasharray="8 4" stroke-width="3" stroke-linejoin="round"/>
<circle id="hit" r="5" fill="#142e4b" stroke="white" stroke-width="2"/><circle id="pin" r="5" fill="#07816a" stroke="white" stroke-width="2"/></svg>
<div class="years small"><span>1986</span><span>1996</span><span>2006</span><span>2016</span><span>2025</span></div>
<div class="detail" aria-live="polite"><div>전년 1월 값<b id="prior"></b></div><div>혼합 예측<b id="estimate"></b></div><div>첫 분기 자료의 실제 값<b id="observed"></b></div><div>절대오차<b id="error"></b></div></div>
<p id="dates" class="note"></p></section>
<footer>자료　필라델피아 연방준비은행 RUC · 미국 노동통계국 계절조정 실업률<br>화면의 수치는 반올림해 표시합니다. 40개 연도의 공개 집계만 사용하며 인터넷 연결과 저장이 필요 없습니다.</footer>
<div hidden id="data">@data@</div>
</main>
<script>
"use strict";
const el=id=>document.getElementById(id), put=(id,v)=>{el(id).textContent=v};
const rows=JSON.parse(el("data").textContent), year=el("year"), slider=el("slider"), weight=el("weight");
rows.forEach((r,i)=>year.add(new Option((1986+i)+"년 1월",i)));
let b=2500;
const predicted=([l,m])=>l*(10000-b)+m*b;
const x=i=>10+i*940/39, y=n=>145-(n/300-3)*18;
function detail(i){
 year.selectedIndex=i;
 el("prev").disabled=i===0;el("next").disabled=i===39;
 const r=rows[i],p=predicted(r),t=1986+i;
 put("prior",(r[0]/300).toFixed(1)+"%"); put("estimate",(p/3000000).toFixed(4)+"%");
 put("observed",(r[2]/300).toFixed(1)+"%");put("error",(Math.abs(p-r[2]*10000)/3000000).toFixed(4)+"%p");
 put("dates",(t-1)+"년 2월 15일 기준으로 예측 · "+t+"년 2월 15일 자료로 확인");
 el("guide").setAttribute("d","M"+x(i)+" 0V150");
 for(const [id,n] of [["hit",r[2]],["pin",p/10000]]){
  el(id).setAttribute("cx",x(i));el(id).setAttribute("cy",y(n));
 }
}
function update(value,typing=false){
 b=Math.round(value*100);slider.value=b/100;
 if(!typing)weight.value=b/100;
 slider.setAttribute("aria-valuetext",b/100+"퍼센트");
 document.querySelectorAll("[data-value]").forEach(btn=>btn.setAttribute("aria-pressed",Number(btn.dataset.value)*100===b));
 let passed=0;
 for(let i=0;i<2;i++){
  const sums=[0,0,0];let wins=0,ties=0;
  for(const r of rows.slice(20*i,20*(i+1))){
   const errors=[predicted(r),r[0]*10000,r[1]*10000].map(n=>Math.abs(n-r[2]*10000));
   errors.forEach((n,j)=>sums[j]+=n);
   wins+=Number(errors[0]<errors[1]);ties+=Number(errors[0]===errors[1]);
  }
  const delta=sums[0]-Math.min(sums[1],sums[2]);passed+=Number(delta<0);
  put("state"+i,delta<0?"두 기준보다 낮음":delta===0?"최저 기준과 동률":"최저 기준보다 높음");
  el("state"+i).classList.toggle("good",delta<0);
  sums.forEach((s,j)=>{
   const key=i+"-"+j,v=s/60000000;
   put("val"+key,v.toFixed(6));el("bar"+key).setAttribute("width",v*560);
  });
  put("wins"+i,"전년 값과 비교한 20년　개선 "+wins+" · 동률 "+ties+" · 악화 "+(20-wins-ties));
 }
 put("status","사후 검토　"+b/100+"%에서 "+passed+" / 2개 기간 개선");
 for(const id of ["actual","pred"])el(id).setAttribute("points",rows.map((r,i)=>x(i)+","+y(id==="actual"?r[2]:predicted(r)/10000)).join(" "));
 detail(year.selectedIndex);
}
slider.oninput=()=>update(slider.valueAsNumber);
weight.oninput=()=>{if(weight.value!==""&&weight.validity.valid)update(weight.valueAsNumber,true)};
weight.onchange=()=>update(b/100);
document.querySelectorAll("[data-value]").forEach(btn=>btn.onclick=()=>update(Number(btn.dataset.value)));
year.onchange=()=>detail(year.selectedIndex);
el("prev").onclick=()=>detail(year.selectedIndex-1);el("next").onclick=()=>detail(year.selectedIndex+1);
el("chart").onclick=e=>{const rect=el("chart").getBoundingClientRect();detail(Math.max(0,Math.min(39,Math.round(((e.clientX-rect.left)*960/rect.width-10)*39/940))))};
update(25);
</script></body></html>
"""


def render(root):
    data = json.dumps(views(root), separators=(",", ":"))
    cards = _card(0, "1986–2005") + _card(1, "2006–2025")
    page = PAGE.replace("@data@", data).replace("@cards@", cards)
    for tag in ("script", "style"):
        content = page.split(f"<{tag}>")[1].split(f"</{tag}>")[0]
        page = page.replace(f"@{tag}@", _hash(content))
    return page.encode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new output HTML file")
    mode.add_argument("--check", type=Path, help="check an existing standalone file")
    args = parser.parse_args(argv)
    try:
        raw = render(ROOT)
        if args.out:
            with args.out.open("xb") as stream:
                stream.write(raw)
        else:
            with args.check.open("rb") as stream:
                require(stream.read(65536).replace(b"\r\n", b"\n") == raw, "page changed")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("verified" if args.check else "generated", len(raw))
    return 0


if __name__ == "__main__":
    sys.exit(main())
