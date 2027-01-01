"""Generate the offline Korean comparison from the two audited trial tables."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import measurements, transmission
from nodera.academy import require
from nodera.comparison import _published, _read
from tools.apprentice_view import _hash

ROOT = Path(__file__).resolve().parents[1] / "reports"


def _trials(root, study):
    digest = _published(root, study)["trials_sha256"]
    return csv.DictReader(io.StringIO(_read(root / study / "trials.csv", digest)), strict=True)


def _powers(pair):
    return [int(k) / 2 for k in pair.split("|")]


def render(root):
    root = Path(root)
    totals = transmission.verify(root)
    observed = measurements.verify(root)
    require(totals["criterion_met"] and not observed["transfer_met"])
    episodes = []
    for r in _trials(root, "transmission"):
        require(r["match"] == "accepted" and r["mismatch"] == "rejected")
        episodes.append(
            dict(
                sent=_powers(r["source_rule"]),
                found=_powers(r["different_rule"]),
                **{role: int(r[role + "_probes"]) for role in transmission.ROLES},
            )
        )
    domains = observed["domains"]
    for domain in domains.values():
        domain["folds"] = []
    for r in _trials(root, "measurements"):
        domains[r["domain"]]["folds"].append(
            dict(
                test=int(r["test"]),
                local=float(r["local_mae"]),
                transfer=float(r["transfer_mae"]),
                own=[float(r["a"]), float(r["b"])],
                peer=[float(r["peer_a"]), float(r["peer_b"])],
            )
        )
    trees = domains["trees"]
    # The explanatory copy describes this published result. Reject drift before reusing it.
    require([j for j, f in enumerate(trees["folds"]) if f["local"] != f["transfer"]] == [2])
    tree_increase = 100 * (trees["mae"]["transfer"] / trees["mae"]["local"] - 1)
    require(len(episodes) == 64 and trees["rows"] == 31 and totals["incompatible_overhead"] == 31)
    page = PAGE.replace(
        "@data@",
        json.dumps(dict(episodes=episodes, domains=domains), separators=(",", ":"), allow_nan=False).replace(
            "<", r"\u003c"
        ),
    )
    values = {
        "solo": f"{totals['solo_probes']:,}",
        "shared": f"{totals['shared_probes']:,}",
        "saved": f"{totals['saved_probes']:,}",
        "rate": f"{100 * totals['saved_probes'] / totals['solo_probes']:.2f}",
        "width": f"{1000 * totals['shared_probes'] / totals['solo_probes']:.3f}",
        "loss": f"{tree_increase:.2f}",
        "gross": f"{totals['saved_probes'] + totals['incompatible_overhead']:,}",
    }
    for key, value in values.items():
        page = page.replace("@" + key + "@", value)
    for kind in ("script", "style"):
        block = page.split("<" + kind + ">")[1].split("</" + kind + ">")[0]
        page = page.replace("@" + kind + "@", _hash(block))
    return page.encode()


PAGE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-@style@'; script-src 'sha256-@script@'; base-uri 'none'; form-action 'none'">
<title>배운 규칙을 나눠 쓰면 · NODERA</title>
<style>
*{box-sizing:border-box}
:root{--ink:#172741;--soft:#53637a;--line:#d9e1e7;--mint:#86eed6;--green:#056656;--rust:#963b20;--navy:#101d34}
body{margin:0;background:#f6f8f8;color:var(--ink);font:16px/1.66 system-ui,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
main,header,footer{max-width:1040px;margin:auto;padding:0 28px}
header,nav,.row,.controls,.brand{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{min-height:84px}
.brand{font-weight:800;letter-spacing:.23em;font-size:16px}
header small,.kicker{font-size:13px;font-weight:700;letter-spacing:.04em}
header small,footer,.sub,.note{color:var(--soft)}
h1,h2,h3,p{margin:0}
h1,h2{font-weight:760;letter-spacing:-.045em;text-wrap:balance;line-height:1.28}
h1{font-size:clamp(30px,5.3vw,54px);margin:11px 0 16px}
h2{font-size:clamp(25px,3.6vw,35px);margin:8px 0 12px}
h3{font-size:19px;line-height:1.5;letter-spacing:-.025em}
.hero{padding:clamp(24px,5vw,54px);border-radius:26px;background:radial-gradient(ellipse at 100% 0,#20494e 0,transparent 53%),var(--navy);color:white}
.hero .kicker,.hero b{color:var(--mint)}
.hero .sub,.hero .note{color:#c1d1e4}
.sub{max-width:750px}
.chart{display:grid;grid-template-columns:max-content 1fr max-content;align-items:center;gap:12px 20px;margin:32px 0 23px}
.chart svg{width:100%;height:16px;border-radius:5px;background:#ffffff13}
.chart strong{font-size:clamp(21px,3.5vw,30px);line-height:1.25;text-align:right}
.chart span{font-size:15px}
.hero .note{border-top:1px solid #ffffff36;padding-top:20px}
.note{font-size:14px}
.hero~section{margin-top:42px}
.kicker{color:var(--green)}
.panel{background:white;border:1px solid var(--line);border-radius:19px;padding:clamp(16px,3vw,32px);margin:21px 0 14px;box-shadow:0 7px 20px #13253a04}
button,select{font:inherit;font-weight:650;font-size:15px;background:white;color:var(--ink);border-radius:10px;border:1px solid #afbecc;padding:9px 13px;min-height:44px;cursor:pointer}
button:hover,select:hover{background:#ebf9f6}
:focus-visible{outline:3px solid #2869d0;outline-offset:3px}
button:disabled{opacity:.45;cursor:default}
nav{flex-wrap:wrap;gap:10px}
.controls{gap:6px;flex-wrap:wrap}
.controls label{font-weight:700;margin-right:4px}
#cost{background:#f0f6fa;border:1px solid #cfdeea}
#cost:hover{background:#e2f1f8}
.source{display:grid;grid-template-columns:1fr auto;gap:6px 20px;align-items:center;padding:20px 0;border-top:1px solid var(--line);margin-top:20px}
.source .note{grid-column:1/-1}
.formula{font:600 22px/1.55 Georgia,serif;white-space:nowrap}
sup{font-size:.68em}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.card{border-radius:15px;padding:20px;background:#ecf8f4}
.card+article{background:#fff3eb}
.card h3{color:var(--green)}
.card+article h3,.warning{color:var(--rust)}
.card p{margin-top:8px;font-size:15px}
.big{display:block;font-size:25px;font-weight:730;letter-spacing:-.035em;margin-top:9px}
.result{margin-top:18px;font-size:17px;font-weight:700}
details{margin-top:13px;font-size:15px;color:var(--soft)}
summary{font-weight:700;cursor:pointer;color:var(--ink)}
details p{margin-top:8px}
.real{border-top:1px solid var(--line);padding-top:40px}
.real .kicker{color:var(--rust)}
.measure{margin:24px 0;display:grid;grid-template-columns:max-content 1fr auto;gap:16px;align-items:center}
.measure strong{text-align:right}
.measure svg{width:100%;height:15px;border-radius:4px;background:#f0f3f6}
.data-note{border-top:1px solid var(--line);padding-top:17px}
footer{margin:44px auto;padding-bottom:32px;font-size:14px}
@media(max-width:640px){
 main,header,footer{padding-inline:15px}header{min-height:70px}header small{font-size:11px}.brand{gap:7px;font-size:14px}
 .hero{padding:25px 20px;border-radius:19px}.chart{gap:9px;grid-template-columns:1fr auto;margin:24px 0}
 .chart svg,.measure svg{grid-column:1/-1;grid-row:2;height:12px}.chart svg:last-of-type,.measure svg:last-of-type{grid-row:4}
 .chart strong,.measure strong{grid-column:2}.chart span,.measure span{grid-column:1}
 .grid{grid-template-columns:1fr}.source{grid-template-columns:1fr;gap:4px}
 .measure{grid-template-columns:1fr auto;gap:10px}
 .controls{gap:5px}button,select{padding:8px 10px}.hero~section{margin-top:36px}
}
</style>
</head>
<body>
<header>
<div class="brand"><svg width="28" height="32" viewBox="0 0 28 32" aria-hidden="true"><path d="M14 2 26 9V23L14 30 2 23V9ZM2 9 26 23M26 9 2 23M14 2V30" fill="none" stroke="#097762" stroke-width="2"/><circle cx="14" cy="16" r="4" fill="#097762"/></svg>NODERA</div>
<small>연구 노트　/　지식 전이</small>
</header>
<main>
<section class="hero">
<p class="kicker">01　같은 형태의 규칙을 찾는 모의실험</p>
<h1>먼저 배운 규칙을 나눠 쓰면?</h1>
<p class="sub">64번의 실험에서 세 학습기가 식을 찾는 데 든 시도 횟수를 비교했습니다. 먼저 찾은 식의 일부를 공유하자 전체 시도가 <b>@rate@%</b> 줄었습니다.</p>
<div class="chart">
<span>각자 탐색</span><svg aria-hidden="true" viewBox="0 0 1000 10" preserveAspectRatio="none"><rect width="1000" height="10" fill="#9cb1d2"/></svg><strong>@solo@회</strong>
<span>규칙 공유</span><svg aria-hidden="true" viewBox="0 0 1000 10" preserveAspectRatio="none"><rect width="@width@" height="10" fill="#86eed6"/></svg><strong><b>@shared@회</b></strong>
</div>
<p class="note">맞는 규칙으로 @gross@회를 아꼈고, 맞지 않는 규칙을 먼저 시험하느라 31회가 더 들었습니다. 두 경우 모두 처음 규칙을 찾은 비용을 한 번씩 포함해 <b>총 @saved@회</b>를 아꼈습니다. 후보 식 하나를 시험하면 1회로 셉니다.</p>
</section>
<noscript><p>회차별 탐색과 분할별 비교를 보려면 이 파일에서 자바스크립트를 켜세요.</p></noscript>
<section>
<p class="kicker">02　규칙이 전달되는 과정</p>
<h2>받은 식을 내 자료로 먼저 시험합니다</h2>
<p class="sub">한 학습기가 두 동료에게 입력값 x와 y에 붙는 지수 두 개만 보냅니다. 동료는 각자의 자료로 배율 c를 다시 정합니다. 규칙이 맞으면 탐색을 마치고, 맞지 않으면 다른 후보를 찾습니다.</p>
<div class="panel">
<nav aria-label="실험 회차 선택">
<div class="controls"><button id="prev" aria-label="이전 실험">←</button><label for="episode">실험</label><select id="episode"></select><button id="next" aria-label="다음 실험">→</button></div>
<button id="cost">추가 비용이 든 회차 보기</button>
</nav>
<div aria-live="polite" aria-atomic="true">
<div class="source"><h3 id="source"></h3><span class="formula" id="sent"></span><p id="intuition" class="note"></p></div>
<div class="grid">
<article class="card"><h3>같은 규칙 · 채택</h3><strong class="big" id="same"></strong><p>받은 지수로 첫 시도에 검증을 통과했습니다. 이전에 보지 않은 문제도 8개 모두 맞혔습니다.</p></article>
<article class="card"><h3>다른 규칙 · 거절</h3><strong class="big" id="different"></strong><p id="why"></p><p>다시 찾은 식　<span class="formula" id="found"></span></p></article>
</div>
<p class="result" id="net"></p>
</div>
<details><summary>무엇을 맞혔고, 무엇은 알 수 없나요?</summary>
<p>각 학습기는 8개 예시로 배율을 맞추고 다음 8개로 식을 확인했습니다. 마지막 8개는 식을 고르는 데 쓰지 않았습니다. 규칙을 받은 두 학습기는 공유할 때와 각자 찾을 때 모두 1,024개 예측이 허용 오차 안에 들었습니다. 실제값과 예측값의 자연로그 차이는 절댓값으로 0.000001 이하여야 합니다.</p>
<p>식의 형태를 미리 정한 모의실험입니다. 시도 횟수로는 실제 시간이나 에너지 절약량, 다른 분야의 예측 능력을 알 수 없습니다.</p></details>
</div>
</section>
<section class="real">
<p class="kicker">03　실측 자료에서 발견한 한계</p>
<h2>나무 부피 예측은 오차가 @loss@% 커졌습니다</h2>
<p class="sub">다이아몬드 무게를 예측하던 지수를 나무에 그대로 적용한 결과입니다. 나무 31그루 전체의 오차 증가분은 <strong>2번 분할의 7그루</strong>에서 나왔습니다. 다른 네 분할에서는 두 자료가 같은 지수를 골랐습니다.</p>
<div class="panel">
<nav aria-label="실측 자료와 평가 범위"><div class="controls"><label for="domain">예측 대상</label><select id="domain"><option value="trees">나무 부피</option><option value="diamonds">다이아몬드 무게</option></select></div>
<div class="controls"><label for="fold">평가 범위</label><select id="fold"><option value="all">전체</option><option value="0">0번 분할</option><option value="1">1번 분할</option><option value="2">2번 분할</option><option value="3">3번 분할</option><option value="4">4번 분할</option></select></div></nav>
<div aria-live="polite" aria-atomic="true">
<p class="result" id="scope"></p>
<div class="measure">
<span>자체 학습</span><svg aria-hidden="true" viewBox="0 0 1000 10" preserveAspectRatio="none"><rect id="localBar" width="0" height="10" fill="#087f69"/></svg><strong id="local"></strong>
<span>지수 전이</span><svg aria-hidden="true" viewBox="0 0 1000 10" preserveAspectRatio="none"><rect id="peerBar" width="0" height="10" fill="#ba552e"/></svg><strong id="peer"></strong>
</div>
<p class="data-note" id="reason"></p><p class="note" id="inputs"></p>
</div>
</div>
<p class="note">각 자료를 다섯 부분으로 나누고 한 부분씩 가려서 예측했습니다. 예측과 실제 값의 차이를 절댓값으로 바꿔 행마다 한 번씩 평균했습니다. 이 평균절대오차는 작을수록 좋습니다. 막대의 길이는 현재 선택한 두 값 중 큰 값에 맞춥니다.</p>
<details><summary>실측 자료의 전이 판정은 왜 실패했나요?</summary>
<p>두 자료 모두에서 전이 오차가 선형 모델보다 작고 자체 학습 오차의 1.10배 이하여야 했습니다. 나무는 이 허용 범위를 넘었습니다. 모의실험과 달리 이 비교에서는 전달받은 지수를 고정하고 배율만 다시 맞췄습니다. 두 실험의 조건과 평가 단위가 다릅니다.</p></details>
</section>
</main>
<footer>출처　NODERA 공개 검증표 · transmission / measurements · R trees · ggplot2 diamonds<br>이 페이지는 저장된 집계와 실험 기록만 사용합니다. 인터넷 연결이 필요 없습니다.</footer>
<script>
"use strict";
const data=@data@;
const el=id=>document.getElementById(id);
const put=(id,str)=>{el(id).textContent=str};
const num=n=>n.toLocaleString("ko-KR");
function formula(id,pair){
 const target=el(id);
 target.replaceChildren("c × x");
 pair.forEach((power,i)=>{
  if(i)target.append(" × y");
  const sup=document.createElement("sup");
  sup.textContent=String(power).replace("-","−");
  target.append(sup);
 });
 target.setAttribute("aria-label","배율 c 곱하기 x의 "+pair[0]+"승 곱하기 y의 "+pair[1]+"승");
}
const choice=el("episode");
data.episodes.forEach((r,i)=>choice.add(new Option((i+1)+" / "+data.episodes.length,i)));
function show(i){
 choice.selectedIndex=i;
 const r=data.episodes[i];
 el("prev").disabled=i===0;
 el("next").disabled=i===data.episodes.length-1;
 put("source","처음 찾은 식 · "+r.source+"회 시도");
 formula("sent",r.sent);
 formula("found",r.found);
 const multiplier=Math.pow(2,r.sent[0]);
 const effect=multiplier===1?"예측값은 그대로입니다.":"예측값이 약 "+Number(multiplier.toFixed(3))+"배가 됩니다.";
 put("intuition","위쪽 작은 숫자가 지수입니다. y와 c가 같을 때 x를 두 배로 키우면 "+effect);
 put("same",r.same_solo+"회 → "+r.same+"회");
 put("different",r.different_solo+"회 → "+r.different+"회");
 const extra=r.different-r.different_solo;
 put("why",extra?"원래 탐색이 끝난 뒤에야 나올 식을 먼저 시험해서 한 번이 더 들었습니다.":"원래도 시험할 후보였습니다. 거절한 식은 다시 시험하지 않아 총횟수가 같습니다.");
 const solo=r.source+r.same_solo+r.different_solo;
 const shared=r.source+r.same+r.different;
 put("net",(i+1)+"회차 합계　"+solo+"회 → "+shared+"회 · "+(solo-shared)+"회 절약");
}
el("prev").onclick=()=>show(choice.selectedIndex-1);
el("next").onclick=()=>show(choice.selectedIndex+1);
choice.onchange=()=>show(choice.selectedIndex);
el("cost").onclick=()=>{
 for(let k=1;k<=data.episodes.length;k++){
  const i=(choice.selectedIndex+k)%data.episodes.length,r=data.episodes[i];
  if(r.different>r.different_solo){show(i);break}
 }
};
function compare(){
 const key=el("domain").value, trees=key==="trees", d=data.domains[key];
 const f=el("fold").value, r=f==="all"?d.mae:d.folds[Number(f)];
 const n=f==="all"?d.rows:r.test, digits=trees?3:5, unit=trees?" 세제곱피트":" 캐럿";
 const peak=Math.max(r.local,r.transfer);
 const rise=100*(r.transfer/r.local-1);
 const label=rise===0?"오차 동일":"오차 "+rise.toFixed(2)+"% 증가";
 put("scope",(f==="all"?"전체":f+"번 분할")+" · "+num(n)+(trees?"그루":"개")+" · "+label);
 put("local",r.local.toFixed(digits)+unit);
 put("peer",r.transfer.toFixed(digits)+unit);
 el("localBar").setAttribute("width",1000*r.local/peak);
 el("peerBar").setAttribute("width",1000*r.transfer/peak);
 put("reason",f==="all"?"다섯 분할에서 가렸던 모든 행을 합친 평균입니다. 2번 분할을 선택하면 지수가 달라진 지점을 볼 수 있습니다.":"자체 학습 지수 ("+r.own.join(", ")+") · 상대 자료에서 받은 지수 ("+r.peer.join(", ")+")");
 put("inputs",trees?"입력 순서　줄기 지름(인치), 나무 높이(피트)":"입력 순서　가로·세로 길이의 평균(mm), 깊이(mm)");
}
el("domain").onchange=compare;
el("fold").onchange=compare;
show(0);
compare();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args()
    raw = render(ROOT)
    if args.out:
        with args.out.open("xb") as stream:
            stream.write(raw)
    else:
        require(args.check.read_bytes().replace(b"\r\n", b"\n") == raw, "page changed")
    print("verified" if args.check else "generated", len(raw))
