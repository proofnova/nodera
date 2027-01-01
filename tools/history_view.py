"""Build the offline temperature-history explorer from the three published replay files."""

import argparse
import base64
import csv
import hashlib
import io
import json
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import study_history as study
else:
    import study_history as study

SOURCE = Path(__file__).resolve().parents[1] / "reports" / "history"


def data(directory=SOURCE):
    """Check the pinned input, forecasts and outcomes before embedding only numeric display data."""
    files = {}
    with TemporaryDirectory() as folder:
        reference = Path(folder) / "replay"
        study.study(reference)
        for name in ("annual.csv", "forecasts.csv", "results.json"):
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
                raise ValueError(f"expected a regular, bounded {name}")
            raw = path.read_bytes().replace(b"\r\n", b"\n")
            if raw != (reference / name).read_bytes():
                raise ValueError(f"{name} does not match the pinned replay")
            files[name] = raw

    series = study._parse(files["annual.csv"], False)
    results = json.loads(files["results.json"])
    windows = study.WINDOWS
    rows = []
    errors = {}
    for year in range(study.BLOCKS[0][0] - study.LOOKBACK, study.YEARS.stop):
        errors[year] = [
            abs(sum(series[y] for y in range(year - n, year)) / n - series[year]) for n in windows
        ]
    for item in csv.DictReader(io.StringIO(files["forecasts.csv"].decode("ascii"))):
        year = int(item["year"])
        previous = range(year - study.LOOKBACK, year)
        scores = [sum(errors[y][i] for y in previous) / study.LOOKBACK for i in range(len(windows))]
        choice = int(item["choice_years"])
        if choice != windows[scores.index(min(scores))]:
            raise ValueError("selection differs from the previous ten completed years")
        rows.append(
            dict(
                year=year,
                choice=choice,
                means=[float(item[f"mean_{n}_c"]) for n in windows],
                prior=list(map(float, scores)),
                actual=float(item["observed_c"]),
                chosen=float(Fraction(item["coordinator_exact"])),
                errors=list(map(float, errors[year])),
                closest=[
                    n for n, value in zip(windows, errors[year], strict=True) if value == min(errors[year])
                ],
            )
        )
    return dict(
        windows=windows,
        first=min(errors),
        annual=[float(series[y]) for y in errors],
        errors=[list(map(float, row)) for row in errors.values()],
        rows=rows,
        blocks=results["blocks"],
        passed=results["criterion_met"],
    )


def _hash(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode("ascii")


def render(directory=SOURCE):
    report = json.dumps(data(directory), separators=(",", ":"), allow_nan=False)
    if not report.isascii() or any(c in report for c in "<>&"):
        raise ValueError("unexpected non-numeric display data")
    return (
        PAGE.replace("__STYLE_HASH__", _hash(STYLE))
        .replace("__SCRIPT_HASH__", _hash(SCRIPT))
        .replace("__STYLE__", STYLE)
        .replace("__SCRIPT__", SCRIPT)
        .replace("__DATA__", report)
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new standalone HTML file")
    args = parser.parse_args(argv)
    try:
        page = render()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as output:
            output.write(page)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(args.out)


STYLE = """
:root{--ink:#173743;--dim:#546b74;--teal:#096f64;--line:#d9e4e3;--dark:#102e3c;--gold:#b55721;
font:15px/1.65 "Pretendard","Apple SD Gothic Neo","Noto Sans CJK KR","Malgun Gothic",system-ui,sans-serif;
color:var(--ink);background:#f4f6f4;letter-spacing:-.025em;font-variant-numeric:tabular-nums}
*{box-sizing:border-box}body,h1,h2,h3,p,figure,dl,dd{margin:0}body{word-break:keep-all;overflow-wrap:anywhere}
svg{display:block}button,input,select{min-width:0;max-width:100%;font:inherit;color:inherit;cursor:pointer;letter-spacing:inherit}
button,select{border:1px solid var(--line);border-radius:9px;background:white;padding:7px 10px;font-size:13px;font-weight:600}
button:hover:not(:disabled){background:#e8f5ef;color:#0d6659}button:disabled{opacity:.36;cursor:default}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline}button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #219880;outline-offset:3px}
h1,h2,h3{line-height:1.38;font-weight:740;letter-spacing:-.045em}h1{font-size:clamp(28px,2.6vw,42px)}h2{font-size:21px}h3{font-size:17px}
.wrap{width:min(92vw,1450px);margin:auto}.row,.between,.brand,.legend,.stepper,.action,.links,.values{display:flex;align-items:center;gap:10px}.between{justify-content:space-between}
header{background:var(--dark);color:#fff}.brand{font:700 19px/1 Arial,sans-serif;letter-spacing:.2em}.brand svg{width:31px;height:35px;color:#8ae7c4}.brand span{margin-left:4px;padding:4px 0 4px 15px;border-left:1px solid #456471;font:600 11px/1 system-ui;letter-spacing:.18em;color:#b2d2d4}
header nav{min-height:62px;border-bottom:1px solid #b7e4dc25}.links{gap:25px;color:#c5dddf;font-size:14px}
.hero{position:relative;min-height:164px;display:flex;align-items:center;padding:21px 0 27px}
.hero>div{width:70%;z-index:1}.hero p{font-size:14px;color:#c6dcdc;margin-top:8px}
.eyebrow{color:#9ceacb;font:650 12px/1.4 system-ui;letter-spacing:.09em;margin-bottom:8px}
#world{width:33%;height:100%;position:absolute;top:0;right:0;overflow:visible}
.sheet{background:white;border:1px solid var(--line);border-radius:18px;box-shadow:0 3px 10px #142f3510;overflow:hidden;min-width:0}
main{padding:22px 0 0}.lab{display:grid;grid-template-columns:minmax(0,1fr) minmax(350px,32.5%)}.chart,.decision{padding:23px 25px;min-width:0}
.chart{display:flex;flex-direction:column}.decision{background:#fafcfb;border-left:1px solid var(--line)}
.dim,small{font-size:13px;color:var(--dim)}.chart .between{flex-wrap:wrap}.legend{font-size:13px;gap:18px;flex-wrap:wrap;margin:16px 0 3px}
.legend span{display:flex;gap:7px;align-items:center}.legend i{display:inline-block;width:21px;border-top:3px solid #146d78}.legend .picked{border-color:#c3652e;border-top-style:dashed}
.legend .lookback{height:12px;width:15px;background:#ddf1e5;border:1px solid #82c4a5;border-radius:2px}.legend .fixed{border-color:#8061ac;border-top-style:dotted}
[hidden]{display:none!important}#timeline{width:100%;height:clamp(225px,19vw,293px);cursor:crosshair;margin:auto 0;touch-action:pan-y;user-select:none}
#timeline text{font-family:inherit}.values{margin:9px 0 15px;gap:0}.values>div{flex:1;padding:1px 16px;border-left:1px solid var(--line)}.values>div:first-child{padding-left:0;border-left:0}.values>div:last-child{padding-right:0}
.values dt{font-size:13px;color:var(--dim)}.values dd{font:700 clamp(22px,1.85vw,30px)/1.35 Arial,sans-serif;letter-spacing:-.035em;white-space:nowrap}.values dd small{font:500 14px/1 system-ui;margin-left:4px;color:var(--dim)}#actual{color:#116d77}#prediction{color:var(--gold)}
.scrub{padding-top:15px;border-top:1px solid var(--line);gap:17px}.stepper{gap:7px;flex:none}.stepper button{width:33px;height:35px;border-radius:50%;padding:0;font:500 23px/1 Arial,sans-serif}
#year{font:700 18px/1.25 Arial,sans-serif;appearance:none;border:0;padding:8px 4px;text-align:center}
#range{width:100%;height:28px;margin:0;accent-color:var(--teal)}.scrub label{flex:1;display:flex;align-items:center;min-width:0}.sr{width:1px;height:1px;position:absolute;clip-path:inset(50%);overflow:hidden;white-space:nowrap}
#period{margin-bottom:6px;color:#147469;font-size:13px;font-weight:700}.decision h2{font-size:22px}.decision p{font-size:14px;color:var(--dim);margin:8px 0 11px}
table{width:100%;border-collapse:collapse;text-align:right;font-size:14px;line-height:1.55;white-space:nowrap}th,td{padding:8px 7px;border-bottom:1px solid var(--line)}
th{font-weight:550}thead th{color:var(--dim);font-size:12px;vertical-align:bottom}th:first-child,td:first-child{text-align:left}
tr.chosen{background:#dff2e8;color:#0a5d52;font-weight:700}tr.chosen th{font-weight:700}.decision table{font-size:13px}
.decision th,.decision td{padding:9px 5px}.decision .comment{padding:12px 14px;background:#fff1de;color:#764522;border-radius:10px;font-size:13px;margin:13px 0 10px}
summary{font-size:13px;font-weight:650;color:var(--teal);cursor:pointer}.wide{overflow:auto;max-height:290px}details p{font-size:13px}
.reading{margin:12px 1px 24px;font-size:13px;color:var(--dim)}.heading{gap:8px;flex-wrap:wrap;margin:0 0 12px}.pill{display:inline-flex;align-items:center;padding:4px 10px;gap:6px;color:#8b421c;background:#ffebd4;font-size:13px;border-radius:7px;font-weight:650}
.pill.pass{color:#0b6253;background:#daf1e4}.blocks{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:16px}.block{padding:21px 24px}
.block h3{font-size:19px}.block .head{margin-bottom:10px}.block table{font-size:14px}.block .track{width:35%}.track svg{width:100%;height:11px}.block p{margin-top:14px;font-size:14px;color:var(--dim)}
.block tr.active{color:#0c645b;font-weight:750}.block tr.active th{font-weight:750}
.links.out{flex-wrap:wrap;gap:9px 20px}.out a{color:#07675d;text-decoration:underline;text-underline-offset:3px;font-size:13px;font-weight:550}
.method{padding:24px 0 14px}.method h2{font-size:17px;margin-bottom:8px}.method p{margin-bottom:10px;font-size:14px;color:var(--dim);max-width:1100px}
footer{padding:12px 0 26px;font-size:12px;color:var(--dim);flex-wrap:wrap}
@media(max-width:1120px){.wrap{width:95vw}.chart,.decision,.block{padding:19px}.hero>div{width:73%}.lab{grid-template-columns:minmax(0,1fr) 340px}.values>div{padding:1px 11px}.legend{gap:7px 12px}}
@media(max-width:920px){.lab,.blocks{grid-template-columns:1fr}.decision{border-left:0;border-top:1px solid var(--line)}.decision .comment{margin:15px 0 10px}.hero{min-height:145px}.hero p{font-size:13px}.links{gap:15px}.chart,.decision{padding:20px 22px}.values dd{font-size:25px}.block .track{width:45%}}
@media(max-width:650px){
 .wrap{width:calc(100% - 28px)}header nav{min-height:55px}.brand{font-size:15px;gap:6px;letter-spacing:.14em}.brand span{display:none}.brand svg{width:25px;height:29px}
 .links{font-size:12px;gap:14px}.links a:first-child{display:none}.links.out a:first-child{display:block}
 .hero{min-height:158px;padding:18px 0 20px}.hero>div{width:100%}.hero h1{font-size:24px;max-width:73%}.hero p{font-size:12px;max-width:100%;margin-top:10px}
 #world{width:36%;height:96px;top:2px;right:-3px}.eyebrow{font-size:10px;letter-spacing:.07em}
 main{padding-top:14px}.chart,.decision,.block{padding:16px 14px}h2,.decision h2{font-size:18px}.chart h2{font-size:18px}.legend{font-size:12px;gap:5px 11px;margin-top:12px}.legend i{width:15px}.legend .lookback{width:11px}
 #timeline{height:218px}.values>div{padding:0 7px}.values dd{font-size:20px}.values dd small{font-size:11px;margin-left:2px}.values dt{font-size:12px}
 .scrub{gap:8px}.stepper{gap:3px}.stepper button{width:30px;height:31px}#year{font-size:16px}.chart select{font-size:12px;padding:6px 8px}.scrub .dim{display:none}
 .reading{font-size:12px;margin-bottom:21px}.blocks{gap:13px}.block table{font-size:13px}.block .track{width:24%}.block th,.block td{padding:8px 4px}.block thead th{font-size:11px}.block p{font-size:13px}
 .decision th,.decision td{padding:8px 4px}.decision p{font-size:13px}.sheet{border-radius:14px}.method p{font-size:13px}.header h2{font-size:18px}
}
@media(max-width:380px){.hero h1{font-size:21px}.values dd{font-size:17px}.values dt{font-size:11px}.block .track{width:16%}.decision table{font-size:12px}.decision thead th{font-size:11px}}
@media print{.stepper button,#range{display:none}.lab,.blocks{break-inside:avoid}.sheet{box-shadow:none}}
"""


PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; script-src 'sha256-__SCRIPT_HASH__'; style-src 'sha256-__STYLE_HASH__'">
<meta name="referrer" content="no-referrer">
<meta http-equiv="x-dns-prefetch-control" content="off">
<title>과거 기온으로 다시 해 본 예측 · NODERA</title>
<style>__STYLE__</style>
</head>
<body>
<header>
 <nav class="wrap between" aria-label="탐색">
  <div class="brand"><svg viewBox="0 0 34 38" aria-hidden="true" fill="currentColor"><path d="M17 3 31 11V27L17 35 3 27V11Z M3 11 31 27 M3 27 31 11 M17 3V35" stroke="currentColor" stroke-width="1.8" fill="none"/><circle cx="17" cy="3" r="2.7"/><circle cx="31" cy="11" r="2.7"/><circle cx="31" cy="27" r="2.7"/><circle cx="17" cy="35" r="2.7"/><circle cx="3" cy="27" r="2.7"/><circle cx="3" cy="11" r="2.7"/><circle cx="17" cy="19" r="4.2"/></svg>NODERA <span>HISTORY</span></div>
  <div class="links"><a href="#years">연도별 기록</a><a href="#blocks">기간 비교</a><a href="#method">자료와 한계</a></div>
 </nav>
 <div class="wrap hero">
  <div><div class="eyebrow">NASA GISTEMP v4 · 1921–2020</div>
    <h1>지난 10년의 오차를 보면<br>더 잘 맞힐 수 있을까요?</h1>
    <p>네 방법 중 하나를 고르는 ‘조정자’가 매년 세계 평균기온이 1951~1980년 평균과 얼마나 달랐는지 예측했습니다.</p>
  </div>
  <svg id="world" viewBox="0 0 440 190" aria-hidden="true">
    <defs>
      <radialGradient id="sea" cx=".28" cy=".25" r=".8"><stop stop-color="#4597a1"/><stop offset="1" stop-color="#19475d"/></radialGradient>
      <linearGradient id="land" x2=".5" y2="1"><stop stop-color="#d9e8af"/><stop offset=".65" stop-color="#90d5a9"/><stop offset="1" stop-color="#66baa6"/></linearGradient>
      <clipPath id="globe"><circle r="71"/></clipPath>
      <path id="star" d="M0-5 1-1 5 0 1 1 0 5-1 1-5 0-1-1Z" fill="#ffe9ac"/>
    </defs>
    <path d="M10 119Q65 17 165 80T431 50M20 75Q117 157 211 117T407 135" fill="none" stroke="#497681" stroke-width="1.5" stroke-dasharray="3 5"/>
    <g transform="translate(244 93) rotate(-15)">
      <ellipse rx="164" ry="38" fill="none" stroke="#6ba6a9" stroke-width="1.5"/>
      <circle r="78" fill="none" stroke="#54858a" stroke-dasharray="2 7" stroke-width="2"/>
      <circle r="71" fill="url(#sea)" stroke="#87c6c2" stroke-width="1.5"/>
      <g clip-path="url(#globe)">
        <g fill="url(#land)">
         <path d="M-55-61-39-66-20-57-21-49-32-45-31-37-44-32-49-21-56-21-59-7-53-4-59 2-65-4-72-23Z"/>
         <path d="M-56 2-44 4-29 15-28 25-38 38-43 57-51 49-54 28-61 18Z"/>
         <path d="M-26-61-11-75 2-67-4-55-20-47Z"/>
         <path d="M2-42 11-52 28-49 36-54 66-48 85-28 58-19 51-3 40-13 30-5 26-20 12-25 8-20 0-23-8-18-17-19-12-30-6-31Z"/>
         <path d="M-11-15 9-19 20-9 24 1 33 3 23 16 16 34 3 42-4 28-5 13-18 10-24-3Z"/>
         <path d="M25 25 29 17 29 29 24 34ZM57 20 75 12 69 37 52 35Z"/>
        </g>
        <g fill="none" stroke="#e0f3dc" opacity=".32">
          <ellipse rx="28" ry="71"/><ellipse rx="54" ry="71"/><path d="M0-75V75M-75 0H75M-75-24Q0-10 75-24M-74 23Q0 10 74 23M-65-47Q0-29 65-47M-65 47Q0 29 65 47"/>
        </g>
      </g>
      <path d="M-164 0C-164 52 164 52 164 0" stroke="#f0cd82" fill="none" stroke-width="2"/>
      <circle cx="132" cy="23" r="5" fill="#f7a66a"/>
    </g>
    <g transform="translate(121 48) rotate(18)"><path d="M-27-7H27V7H-27Z" stroke="#87d6c7" fill="#30768d"/>
      <path d="M-21-7v14m7-14V7m28-14V7m7-14V7M-27 0H27" stroke="#83c0c6"/>
      <rect x="-8" y="-11" width="16" height="22" rx="3" fill="#f2c577"/><path d="M-11 16Q0 8 11 16Q0 25-11 16" fill="#fff0bc"/><path d="M0 17v7" stroke="#ffb684" stroke-width="2"/></g>
    <use href="#star" x="54" y="50"/><use href="#star" x="95" y="154"/><use href="#star" x="158" y="120"/><use href="#star" x="370" y="116"/><use href="#star" x="345" y="33"/>
    <g fill="#9ceacb"><circle cx="48" cy="113" r="3"/><circle cx="159" cy="28" r="3"/><circle cx="399" cy="75" r="3"/><circle cx="334" cy="153" r="3"/></g>
  </svg>
 </div>
</header>
<main class="wrap">
 <section class="sheet lab" id="years" aria-labelledby="headline">
  <div class="chart">
    <div class="between"><h2 id="headline">연도별 기온 편차</h2>
      <label><span class="sr">함께 볼 고정 방법</span><select id="extra"><option value="">비교선 추가</option><option value="1">전년도 값</option><option value="5">5년 평균</option><option value="10">10년 평균</option><option value="30">30년 평균</option></select></label>
    </div>
    <div class="legend"><span><i></i>관측값</span><span><i class="picked"></i>조정자 예측</span><span><i class="lookback"></i>선택에 쓴 10년</span><span id="fixed" hidden><i class="fixed"></i><b></b></span></div>
    <svg id="timeline" role="img" aria-label="연도별 기온 편차와 예측값"></svg>
    <dl class="values" aria-live="polite">
      <div><dt id="actual-label">관측값</dt><dd id="actual"></dd></div>
      <div><dt>조정자 예측</dt><dd id="prediction"></dd></div>
      <div><dt>절대 오차</dt><dd id="difference"></dd></div>
    </dl>
    <div class="row scrub"><div class="stepper">
      <button id="prev" aria-label="이전 연도">‹</button>
      <label><span class="sr">연도 바로 선택</span><select id="year"></select></label>
      <button id="next" aria-label="다음 연도">›</button>
    </div><label><span class="sr">연도 탐색</span><input type="range" min="1921" max="2020" step="1" id="range"></label><span class="dim">2020년</span></div>
  </div>
  <aside class="decision" aria-labelledby="choice">
    <div id="period"></div><h2 id="choice"></h2><p id="reason"></p>
    <table aria-label="네 방법의 과거 오차와 선택 연도 성적, 단위는 섭씨"><thead><tr><th scope="col">평균 기간</th><th scope="col">직전 10년<br>평균 오차</th><th scope="col">예측값</th><th scope="col">실제 오차</th></tr></thead><tbody id="alternatives"></tbody></table>
    <p class="comment" id="comment"></p>
    <details><summary id="lookback">선택에 쓴 10년 확인</summary>
      <p>아래 값은 각 연도를 그 이전 자료로 예측했을 때의 절대 오차입니다. 열마다 10개 값의 평균을 비교했습니다.</p>
      <div class="wide" tabindex="0"><table aria-label="연도와 방법별 과거 절대 오차"><thead><tr><th scope="col">연도</th><th scope="col">1년</th><th scope="col">5년</th><th scope="col">10년</th><th scope="col">30년</th></tr></thead><tbody id="history"></tbody></table></div>
    </details>
  </aside>
 </section>
 <p class="reading">그래프를 누르거나 슬라이더로 연도를 고르세요. 연도별 관측값은 그해의 방법을 정한 뒤에만 채점에 썼습니다. 모든 값은 섭씨(°C)이며 오차는 예측값과 관측값 차이의 절댓값입니다.</p>
 <section id="blocks" aria-labelledby="outcomes">
  <div class="between heading"><h2 id="outcomes">두 기간 모두 기준을 통과했을까요?</h2><span id="verdict" class="pill"></span></div>
  <p class="dim">사전 기준은 두 기간 각각에서 조정자의 평균 절대 오차가 전년도 값과 30년 평균을 쓸 때보다 모두 작아야 한다는 것이었습니다. 막대가 짧을수록 실제 관측값에 가깝습니다.</p>
  <div class="blocks" id="cards"></div>
  <p class="reading">표 오른쪽은 50년 중 조정자의 절대 오차가 각 방법보다 작았던 해, 같았던 해, 컸던 해의 수입니다. 두 표의 막대는 같은 눈금을 씁니다.</p>
 </section>
 <section class="method" id="method">
   <h2>어디까지 해석할 수 있나요?</h2>
   <p>NASA GISTEMP v4의 전 지구 육지·해양 연평균 기온 편차 141개(1880~2020년)를 순서대로 다시 읽었습니다. 과거 자료는 이후에 수정될 수 있어 당시 공개됐던 값과 다를 수 있습니다. 첫 평가 연도인 1921년 이전의 자료는 평균과 과거 오차를 계산하는 데 사용했습니다.</p>
   <p>1971년에 기록을 초기화하지 않았습니다. 두 기간은 이어져 있고 연도별 값도 서로 영향을 받을 수 있습니다. 이 한 가지 기록을 재연한 결과로 미래 예측의 신뢰도나 기후 변화의 원인을 판단할 수 없습니다. 표에 보이는 값은 반올림했으며 선택과 비교에는 정확한 분수를 사용했습니다.</p>
   <div class="links out">
    <a href="https://data.giss.nasa.gov/gistemp/data_v4.html" target="_blank" rel="noopener noreferrer">NASA GISTEMP 자료 설명 ↗</a>
    <a href="https://data.giss.nasa.gov/gistemp/tabledata_v4/GLB.Ts%2BdSST.csv" target="_blank" rel="noopener noreferrer">NASA 원자료 CSV ↗</a>
    <a href="https://www.nasa.gov/reference/5-4-product-validation/" target="_blank" rel="noopener noreferrer">NASA의 검증 방법 ↗</a>
    <a href="https://github.com/proofnova/nodera/blob/8413123f822b1e104c82d8d4abd8e19c3b1493d5/docs/history-protocol.md" target="_blank" rel="noopener noreferrer">사전 평가 계획 ↗</a>
   </div>
 </section>
</main>
<footer class="wrap between"><span>NODERA · A civilization of intelligence</span><span>외부 링크를 열 때만 인터넷에 연결합니다.</span></footer>
<script id="data" type="application/json">__DATA__</script>
<script>__SCRIPT__</script>
</body>
</html>
"""


SCRIPT = """
"use strict";
const $ = id => document.getElementById(id);
const {windows,first,annual,errors,rows,blocks,passed} = JSON.parse($("data").textContent);
const start = rows[0].year, end = rows[rows.length-1].year;
const fixed = (n,d=3) => n.toFixed(d).replace("-", "−");
const signed = (n,d=3) => (n>0 ? "+" : "") + fixed(n,d);
const method = n => n === 1 ? "전년도 값" : n+"년 평균";
const node = (tag,text="",cls="") => {
  const n = document.createElement(tag);
  n.textContent = text;
  if(cls) n.className = cls;
  return n;
};
function svg(tag,attrs,text=""){
  const n = document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [key,val] of Object.entries(attrs)) n.setAttribute(key,val);
  n.textContent = text;
  return n;
}
function tr(label,cells,cls=""){
  const r=node("tr","",cls), h=node("th",label);
  h.scope="row";
  r.append(h,...cells.map(v=>typeof v==="string" ? node("td",v) : v));
  return r;
}
function displayBlocks(){
  $("verdict").textContent = passed ? "전체 기준 충족" : "전체 기준 미충족";
  if(passed) $("verdict").classList.add("pass");
  const max = Math.max(...blocks.flatMap(b=>[b.coordinator_mae_c,...windows.map(n=>b.fixed_windows[n].mae_c)]));
  for(const b of blocks){
    const card = node("article","","block sheet"), head = node("div","","between head");
    const period = b.first_year+"~"+b.last_year+"년";
    head.append(node("h3",period),node("span",b.criterion_met?"기준 충족":"기준 미충족",b.criterion_met?"pill pass":"pill"));
    const table = node("table"), titles = table.createTHead().insertRow();
    table.setAttribute("aria-label",period+" 평균 절대 오차와 연도별 조정자 성적");
    for(const title of ["방법","평균 절대 오차 (°C)","작음 · 같음 · 큼"]){
      const h=node("th",title);
      h.scope="col";
      if(title.startsWith("평균")) h.colSpan=2;
      titles.append(h);
    }
    const body = table.createTBody();
    for(const n of [0,...windows]){
      const item=b.fixed_windows[n], value=n?item.mae_c:b.coordinator_mae_c;
      const track=node("td","","track");
      const bar=svg("svg",{viewBox:"0 0 100 10",preserveAspectRatio:"none","aria-hidden":true});
      bar.append(svg("rect",{width:100,height:10,rx:3,fill:"#edf2f3"}),
                 svg("rect",{width:100*value/max,height:10,rx:3,fill:n?"#819ba9":"#117e6a"}));
      track.append(bar);
      const counts = n ? [item.coordinator_smaller,item.equal,item.coordinator_larger].join(" · ") : "—";
      body.append(tr(n?method(n):"조정자",[track,fixed(value,5),counts],n?"":"active"));
    }
    const note = b.criterion_met
      ? "조정자는 전년도 값과 30년 평균을 모두 앞섰습니다. 다만 매년 5년 평균을 썼을 때 오차가 더 작았습니다."
      : "조정자의 평균 오차는 30년 평균을 쓸 때보다 작았지만 전년도 값을 그대로 쓸 때보다 컸습니다.";
    card.append(head,table,node("p",note));
    $("cards").append(card);
  }
}
let year=1998;
const chart=$("timeline"), left=34, right=18;
function draw(){
  const w=chart.clientWidth, h=chart.clientHeight, top=27, bottom=h-26;
  if(w<=left+right || bottom<=top) return;
  const x=t=>left+(t-first)*(w-left-right)/(end-first);
  const y=v=>top+(1.2-v)*(bottom-top)/1.8;
  const i=windows.indexOf(Number($("extra").value));
  const r=rows[year-start];
  chart.setAttribute("viewBox","0 0 "+w+" "+h);
  chart.setAttribute("aria-label",year+"년 기온 편차. 관측값 "+signed(r.actual,2)+"°C, 조정자 예측 "+signed(r.chosen)+"°C"+
    (i===-1 ? "." : ", "+method(windows[i])+" 예측 "+signed(r.means[i])+"°C."));
  const pool=document.createDocumentFragment();
  const add=(tag,attrs,text)=>pool.append(svg(tag,attrs,text));
  const label=(a,b,text,anchor="middle",fill="#536c74")=>add("text",{x:a,y:b,fill,"font-size":11,"text-anchor":anchor},text);
  add("rect",{x:x(year-10),y:top,width:x(year)-x(year-10),height:bottom-top,fill:"#ddf1e5"});
  for(const v of [-.6,-.3,0,.3,.6,.9,1.2]){
    add("line",{x1:left,x2:w-right,y1:y(v),y2:y(v),stroke:v?"#dce6e5":"#8ba3aa","stroke-dasharray":v?"3 3":"none"});
    label(left-6,y(v)+4,signed(v,1),"end");
  }
  for(const t of (w<480?[1921,1950,1980,2020]:[1921,1940,1960,1980,2000,2020])) label(x(t),h-5,t);
  const line=(points,color,dash,width)=>add("polyline",{points:points.join(" "),fill:"none",stroke:color,"stroke-width":width,
      "stroke-linejoin":"round","stroke-linecap":"round","stroke-dasharray":dash});
  line(annual.map((a,j)=>x(first+j)+","+y(a)),"#146d78","none",2);
  if(i!==-1) line(rows.map(q=>x(q.year)+","+y(q.means[i])),"#8061ac","1 4",2.5);
  line(rows.map(q=>x(q.year)+","+y(q.chosen)),"#c3652e","5 4",2);
  if(year<end) add("rect",{x:x(year),y:top,width:x(end)-x(year)+2,height:bottom-top,fill:"#fff",opacity:.6});
  add("line",{x1:x(year),x2:x(year),y1:24,y2:bottom,stroke:"#173743","stroke-dasharray":"3 3"});
  const tag=Math.max(left,Math.min(x(year),w-24));
  add("rect",{x:tag-23,y:2,width:46,height:21,rx:6,fill:"#173743"});
  label(tag,17,year,"middle","white");
  const point=(v,fill,radius)=>add("circle",{cx:x(year),cy:y(v),r:radius,fill,stroke:"white","stroke-width":1.5});
  if(i!==-1) point(r.means[i],"#8061ac",6.8);
  point(r.chosen,"#c3652e",5);
  point(r.actual,"#146d78",3.7);
  chart.replaceChildren(pool);
}
function show(t){
  year=Math.max(start,Math.min(end,t));
  const r=rows[year-start], idx=windows.indexOf(r.choice);
  $("year").value=$("range").value=year;
  $("range").setAttribute("aria-valuetext",year+"년");
  $("prev").disabled=year===start;
  $("next").disabled=year===end;
  $("actual-label").textContent=year+"년 관측값";
  $("actual").replaceChildren(signed(r.actual,2),node("small","°C"));
  $("prediction").replaceChildren(signed(r.chosen),node("small","°C"));
  $("difference").replaceChildren(fixed(r.errors[idx]),node("small","°C"));
  const span=(year-10)+"~"+(year-1)+"년";
  $("period").textContent=year+"년을 예측하기 전 · "+span+" 성적";
  $("choice").textContent="조정자의 선택은 "+method(r.choice);
  const basis=r.choice===1 ? (year-1)+"년 관측값" : (year-r.choice)+"~"+(year-1)+"년 관측값의 평균";
  $("reason").textContent="직전 10년간 평균 절대 오차가 "+fixed(r.prior[idx],5)+"°C로 가장 작아 "+basis+"을 썼습니다. 동점이면 짧은 기간을 택합니다.";
  $("alternatives").replaceChildren(...windows.map((n,i)=>tr(n+"년",
    [fixed(r.prior[i],5),signed(r.means[i]),fixed(r.errors[i])],i===idx?"chosen":"")));
  const closest=r.closest.map(method).join(" · ");
  $("comment").textContent="관측값을 확인한 뒤 네 방법을 비교하니 "+closest+"이 가장 가까웠습니다. "+
    (r.closest.includes(r.choice)?"조정자의 선택과 일치합니다.":"조정자는 다른 방법을 골랐습니다.");
  $("lookback").textContent=span+" 오차를 연도별로 확인";
  $("history").replaceChildren(...errors.slice(year-first-10,year-first).map((values,j)=>
    tr(String(year-10+j),values.map(v=>fixed(v)))));
  draw();
}
$("year").replaceChildren(...rows.map(r=>new Option(r.year+"년",r.year)));
$("year").onchange=e=>show(Number(e.target.value));
$("range").oninput=e=>show(Number(e.target.value));
$("prev").onclick=()=>show(year-1);
$("next").onclick=()=>show(year+1);
$("extra").onchange=e=>{
  $("fixed").hidden=!e.target.value;
  $("fixed").querySelector("b").textContent=method(Number(e.target.value));
  draw();
};
function pick(e){
  const pos=(e.clientX-chart.getBoundingClientRect().left-left)/(chart.clientWidth-left-right);
  show(Math.round(first+pos*(end-first)));
}
chart.onpointerdown=e=>{
  if(e.button!==0 || !e.isPrimary) return;
  chart.setPointerCapture(e.pointerId);
  pick(e);
};
chart.onpointermove=e=>{if(chart.hasPointerCapture(e.pointerId)) pick(e)};
displayBlocks();
show(year);
if(typeof ResizeObserver==="function") new ResizeObserver(draw).observe(chart);
else window.addEventListener("resize",draw);
"""


if __name__ == "__main__":
    main()
