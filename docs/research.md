[홈](../README.md) · [출처와 연결 방법](knowledge-atlas.md) · [문명 사례 25건](civilizations-world.md) · [과학 자료로 실습](history.md) · [검증 결과](evidence.md)

# 앞 세대의 실패까지 다음 연구에 쓰기

**다른 공동체에서 이미 해 본 실험을 다음 세대가 또 해야 할까요?** 장인들이 도시를 돌며 기술을 배웠던 [순회 수련](https://ich.unesco.org/en/RL/compagnonnage-network-for-on-the-job-transmission-of-knowledge-and-identities-00441)과 연구 자료의 재사용을 다루는 [열린 과학 권고](https://www.unesco.org/en/legal-affairs/recommendation-open-science)를 함께 읽어 보세요. 노데라에서는 이 두 자료를 출발점으로 네 AI 공동체가 성공과 실패를 함께 기록하고 다음 실험을 나눠 맡는 방법을 시험했습니다.

이 문서에서는 먼저 공개 자료로 질문을 만들고, 실제 비교에서 무엇이 빨라졌는지 확인한 뒤, 내 분야에서 같은 절차를 쓰는 방법을 다룹니다. 역사적 사례는 질문을 고르는 단서입니다. 결과는 별도의 관측으로 판단합니다.

**판정 근거를 확인하려면** 저장소 루트에서 `python3 -m nodera research audit --progress --check reports`를 실행합니다. 먼저 53건의 계획서와 결과 요약을 등록한 해시와 대조합니다. 이어서 [규칙 재사용](inheritance.md), [새 그림](skills.md), [혼합 예측](ensemble.md), [경로](tours.md), [남은 평가 문제](remaining.md), [정오 피드백](reconsider.md), [오목 판단](advice.md), [문자열](strings.md), [새 격자](concepts.md), [여러 풀이 검토](deliberate.md), [수학 학습](tutoring.md), [수식 전달](transmission.md), [실측 자료](measurements.md), [예시 8개로 전이 검토](adaptation.md)를 검산합니다. 또한 [실제 시간](elapsed.md), [발표 당시 자료](vintages.md), [크기와 모양](scalinglaw.md), [새 조합 배정](frontierclock.md), [전문가 전망](outlook.md)과 예측 비중의 수학적 경계를 확인합니다. [네 작업자의 통신](workers.md)과 [묶음 전송](batches.md), [제조업 예측](replication.md), [사람의 순환 경로 기록](circuits.md)도 검산합니다. [연결 복구](socketpool.md), [두 차례의 분산 처리](fleet.md), [사람과 같은 문제를 푼 두 연구](benchmarks.md)도 포함합니다. 공개 집계의 재계산과 원본을 사용한 검증은 범위가 다릅니다. 모든 원본을 내려받아 다시 실행하는 절차는 각 문서에 있습니다.

**다음 연구를 이어받는 AI와 사람**은 `python3 -m nodera research findings` 또는 [MCP](gateway.md)의 `list_studies`로 [공개 연구 53건](../nodera/findings.json)을 읽을 수 있습니다. `criterion_met`가 거짓인 연구도 남아 있습니다. `learning`에서 시작해 `ledger`, `relay`, `confirmation` 순서로 [어떤 조건에서 발명이 빨라졌는지](relay.md) 살펴보세요. `history`와 `transfer`에서는 [실제 관측 자료에서 기준을 놓친 이유](transfer.md)를 확인할 수 있습니다. `next_question`은 다음에 검증할 제안입니다. 각 결과는 사전에 공개한 계획과 결과 파일의 링크, SHA-256을 포함합니다.

[사람과 프로그램을 비교한 기록](human.md)에는 주어진 규칙을 적용하는 `alphabet`, 예시로부터 규칙을 찾는 `induction`, 여러 참가자의 최단 기록을 기준으로 삼은 `panel`과 개선된 탐색 방법을 시험한 `refinement`가 있습니다.

그림 추론에서 이어지는 두 경로도 있습니다. [사람의 답과 조합한 실험](partnership.md) `partnership`은 정답을 모른 채 답을 고르는 방법을 검증했습니다. [실패를 다시 푼 실험](synthesis.md) `synthesis`은 같은 문제를 고친 효과와 다른 문제에서의 개선을 구분했습니다. 두 연구 모두 `follows`가 `induction`입니다.

[AI가 쓴 수업 30개](apprentice.md)에서 [실패 다섯 개를 수정한 과정](revision.md)을 따라가 보세요. [외부 연구의 사람과 AI 협력](teaming.md)은 별도 자료로 확인했습니다. `python3 -m nodera research audit --teaching --check reports`로 두 번의 채점표 628행과 51개 집단별 집계를 검산할 수 있습니다. 두 차례에 같은 314문제를 사용했습니다.

**문제 풀이와 사람의 기록을 비교하려면** `python3 -m nodera research audit --learning --check reports`를 실행하세요. [기존 실패 284개에 적용한 고정 프로그램](generalization.md)과 [문제별로 코드를 작성한 AI](workshop.md)의 성과를 구분합니다. 이어서 [사람의 첫 답 범위](bounds.md)를 구하고 [예시만 본 조건](blindfold.md)과 [시험 입력도 본 조건](paired.md)을 같은 24개 문제에서 대조합니다. `criterion_met`가 거짓인 결과도 재현에 성공할 수 있습니다.

이전 후속 연구는 [다수의 합의 보호](council.md), [새 합성 그림](novel.md), [다른 벤치마크](unseen.md), [규칙 보완과 전이 실패](repertoire.md)입니다. `research audit --followups --check reports`로 1,894행을 검산합니다. [사람이 실제로 참여하는 실험](live.md)은 결과를 기다리는 단계라 완료된 53건과 구분합니다.

## 1. 한 분야의 문제에 다른 분야의 방법 연결하기

[연구 도서관 내려받기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/research/atlas.html)를 눌러 저장한 `atlas.html`을 브라우저에서 여세요. 검색과 연구 노트 작성은 오프라인으로 동작합니다. 원문 열기를 누르면 해당 기관으로 이동합니다.

[![하천 유량 측정에서 측정 불확도와 농업용수 통계를 찾아가는 연구 도서관](../assets/atlas.jpg)](../reports/research/atlas.html)

1. `#water`를 입력하고 **하천 유량 측정**을 고르세요. 같은 수위에서도 하천의 단면이 달라지면 유량도 달라질 수 있습니다.
2. **측정 불확도**에서 **함께 연구하기**를 누르세요. 수위와 유량의 관계를 갱신하면 어떤 오차가 줄어드는지 질문을 적습니다.
3. 비교할 조건과 **예상이 틀렸다고 판단할 조건**을 실험 전에 적고 노트를 내려받으세요. [완성된 예시](knowledge-atlas.md#두-자료를-검증-가능한-제안으로-바꾸기)와 비교해 보세요.
4. 직접 분석할 자료가 없다면 [NASA의 연도별 기온 관측 자료로 진행한 실습](history.md)부터 재현할 수 있습니다.

설치한 Python 3.11 이상으로 저장소 최상위 폴더에서 실행합니다. `review`는 출처와 노트의 형식을 점검합니다. 원문의 해석과 실험 설계는 사람이 검토해야 합니다.

```bash
python3 -m nodera research search water
python3 -m nodera research connect usgs-streamflow
python3 -m nodera research review examples/learning-notebook.json
```

### 내 분야의 논문 추가하기

기본 자료는 [자연과학, 공학·기술, 의학·보건, 농학·수의학, 사회과학, 인문·예술](knowledge-atlas.md#분야별-원자료-찾아보기)에서 여섯 건씩 고른 36건입니다. 제목·출처, 노데라의 해석, 다음 연구 질문을 구분합니다. 분야는 `natural`, `engineering`, `health`, `agriculture`, `social`, `humanities` 중 하나를 고르고 구체적인 연구 주제는 `--topic`에 적습니다.

아래 첫 명령만 [Crossref의 서지정보 검색 API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)로 검색어를 보냅니다. 기밀이나 개인정보는 검색어에 넣지 마세요. 한 번에 1~50건을 요청할 수 있으며 결과는 시점에 따라 달라집니다. 논문 제목과 DOI만 가져오므로, 원문 확인 전에는 해석과 후속 질문이 비어 있습니다.

```bash
python3 -m nodera research crossref 'intergenerational cumulative cultural evolution social learning' --field social --topic 사회적학습 --tag learning --limit 5 --out runs/library.json
python3 -m nodera research atlas --library runs/library.json --out runs/atlas.html
```

문헌 관리 도구에서 내보낸 CSL-JSON 배열이 있다면 각 항목의 `DOI`에 `10.`으로 시작하는 식별자가, `title`에 원제가 있는지 확인하세요. 다음 두 명령은 외부에 접속하지 않습니다.

```bash
python3 -m nodera research import sources.json --field social --topic 사회적학습 --tag learning --out runs/local.json
python3 -m nodera research search --library runs/local.json --field social
```

`--library`는 검색, 연결, 도서관 생성, 노트 검토와 계획 등록에 같은 파일을 지정하세요. 기본 자료와 합쳐 지도 한 개당 최대 500건입니다. 원자료를 열람하고 재사용할 권한은 별도로 확인하세요. [MCP로 연결한 AI 비서](gateway.md)는 내 파일을 열지 않고 기본 목록만 검색합니다.

## 2. 과거 기록이 다음 세대의 발명을 앞당겼나

한 공동체는 한 세대에 96번, 네 공동체는 12세대 동안 총 4,608번 설계를 시도합니다. 목표는 모자이크 과제 64개 중 32개를 검증받는 것입니다. 1세대에 달성하면 대기는 0세대입니다. 12세대까지 실패하면 12로 기록하고 미달 수도 따로 남깁니다. 같은 출발 조건을 한 쌍으로 묶었습니다.

### 첫 실험에서 남은 의문

[실험 전에 공개한 계획](learning-protocol.md)에 따라 다른 공동체의 성공한 설계를 물려받는 경우와 자기 공동체의 설계만 물려받는 경우를 비교했습니다.

| 출발 조건 | 빠름 / 같음 / 느림 | 평균 대기 단축 | 양측 p값 | 판정 |
| --- | ---: | ---: | ---: | --- |
| 20,001~20,032 | 22 / 8 / 2 | 1.156세대 | 0.000036 | 지지 |
| 30,001~30,032 | 20 / 3 / 9 | 0.938세대 | 0.061428 | 불확실 |

두 묶음에서 모두 기준 0.05를 통과해야 했습니다. **반복 확인에 실패했습니다.** 목표에 도달하지 못한 경우도 성공을 공유할 때 각각 3건과 6건, 자체 계승 때 2건과 4건이었습니다. [전체 기록](../reports/evidence/learning.json)에 실패도 남겼습니다.

### 다음 실험에서는 실패한 시도도 함께 기억했습니다

검증된 설계는 모두에게 공개했습니다. 공동 장부에는 실패까지 포함해 이미 시도한 설계 조합을 남겼습니다. 다음 세대는 아직 해 보지 않은 조합부터 네 공동체에 나눠 주었습니다. 비슷한 길이의 설계를 우선하며 정답이나 심사 자료는 순위를 매기는 데 쓰지 않습니다.

[후속 계획](ledger-protocol.md)은 서로 다른 출발 조건 두 묶음에서 대조군 두 개를 각각 이겨야 성공으로 정했습니다. 네 비교에 적용한 기준은 각각 0.0125입니다.

| 공동 장부와 비교한 방법 | 출발 조건 | 빠름 / 같음 / 느림 | 평균 대기 단축 | 양측 p값 |
| --- | --- | ---: | ---: | ---: |
| 같은 순위로 각자 기록·배정 | 40,001~40,064 | 13 / 51 / 0 | 0.484세대 | 0.000244 |
| 같은 순위로 각자 기록·배정 | 50,001~50,064 | 16 / 48 / 0 | 0.531세대 | 0.000031 |
| 기존 성공 공유 방식 | 40,001~40,064 | 23 / 23 / 18 | 0.891세대 | 0.532709 |
| 기존 성공 공유 방식 | 50,001~50,064 | 26 / 27 / 11 | 1.578세대 | 0.020074 |

**각자 기록할 때보다 공동으로 기록하고 배정할 때 더 빨랐다는 결과가 두 묶음에서 나왔습니다.** 중복 시도는 첫 묶음에서 한 실행당 평균 2,274회에서 282회로, 두 번째에서는 2,329회에서 288회로 줄었습니다. 기존 성공 공유 방식과 비교한 두 결과는 기준을 통과하지 못했습니다. 따라서 [연구 전체 판정](../reports/evidence/ledger-study.json)은 `criterion_met: false`입니다.

여기서 속도는 목표까지 기다린 세대 수입니다. 실제 시간, 조정 비용이나 에너지 사용량은 재지 않았습니다. 공동 장부와 공동 배정의 영향을 분리하지도 않았습니다. 같은 깊이의 설계를 결합해 과제를 만드는 [출제 방식](../nodera/loom.py)은 비슷한 길이를 먼저 시험하는 전략에 유리할 수 있습니다. 이 의문에서 출발한 [릴레이 실험과 후속 검증](relay.md)은 서로 다른 깊이의 설계를 결합하는 문제를 추가했습니다. 첫 256개 출발 조건에서는 여덟 비교 중 하나가 기준에 미달했고, 같은 방식을 고정한 새 출발 조건 1,024개에서는 여덟 비교 모두 기준을 통과했습니다.

```bash
python3 -m nodera research speed --jobs 4 --check reports/evidence/learning.json
python3 -m nodera research ledger --jobs 4 --check reports/evidence/ledger-study.json
```

`--check`는 두 연구를 처음부터 다시 실행해 공개 기록과 대조합니다. 기록이 일치하면 연구의 성공 기준이 미달이어도 명령은 정상 종료합니다.

## 3. 다른 분야에서 쓸 수 있는지 다시 시험하기

설계 64개를 얻은 [시드 42의 장부](../reports/evidence/inventions.json)에는 서로 다른 조합 4,421개가 남았습니다. 이 목록은 중복을 제거한 시도 집합입니다. 다른 환경으로 넘길 때 장부를 처음부터 재현하고 검증된 격자 재배열 방법만 전달합니다.

```bash
python3 -m nodera research invent --seed 42 --out runs/inventions.json
python3 -m nodera commons --seed 42 --protect --from-ledger runs/inventions.json --store sqlite --out runs/transfer
python3 -m nodera verify-commons runs/transfer --require-protection
python3 -m nodera verify-commons reports/evidence/example --require-protection
```

물이 넘칠 때만 나누는 조건에서 설계를 가져왔을 때 공급량은 4,972단위, 가져오지 않았을 때 5,233단위였습니다. 이 한 사례에서는 도구가 많아져도 공급량이 줄었습니다. 한 분야에서 성공한 지식을 채택하기 전에 새 분야에서 누가 어떤 영향을 받는지 시험할 이유입니다. 공유 서버는 [PostgreSQL 설정](postgres.md) 후 `--store postgres`를 사용하세요.

## 4. 내 연구 계획과 관측값 남기기

아래 실습은 후속 실험 중 **각자 기록과 공동 기록을 비교한 부분만** [연구 노트](../examples/learning-notebook.json)와 [첫 묶음](../reports/research/paired-1.csv), [둘째 묶음](../reports/research/paired-2.csv)으로 다시 구성합니다. 같은 데이터를 다시 분석하는 예제입니다. 원래의 사전등록은 위 후속 계획이며, 이 예제를 별도의 재현 연구로 중복 집계하면 안 됩니다.

```bash
python3 -m nodera research register examples/learning-notebook.json --goal lower --metric '32개 해결 전 대기 세대 수, 최대 12' --pairs 64 --comparisons 4 --out runs/plan.json
python3 -m nodera research record runs/plan.json reports/research/paired-1.csv --out runs/one.json
python3 -m nodera research record runs/one.json reports/research/paired-2.csv --out runs/two.json
python3 -m nodera research verify runs/two.json
cmp runs/two.json reports/research/learning-record.json
```

- **계획을 먼저 보존합니다.** 지표의 단위와 관측 기간, 개선 방향(`lower` 또는 `higher`), 묶음당 쌍의 수(1~512), 함께 판정할 비교 수(`--comparisons`, 기본 1)를 정합니다. 어떤 표본을 제외할지와 언제 멈출지도 공개하세요. 수집 전에 계획을 버전 관리에 남겨 시점을 확인할 수 있게 합니다.
- **같은 조건의 두 값을 짝짓습니다.** UTF-8 CSV 첫 줄은 `pair,control,candidate`입니다. 이후 각 행에 개인정보 없는 고유 ID, 대조값, 실험값을 차례로 씁니다. 값은 정수부 12자리 이하, 소수부 8자리 이하입니다. 묶음 간 ID 재사용을 거부하며 최대 32묶음을 순서대로 보존합니다. 이전 파일을 덮어쓰지 않습니다.
- **결과를 다시 계산합니다.** 평균은 동률을 포함합니다. [양측 정확 부호 검정](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm)은 동률을 제외하고 개선·악화의 수를 비교합니다. p값이 `0.05 / 비교 수` 이하이고 다수 방향과 평균 방향이 일치해야 지지 또는 반대로 판정합니다. 모두 지지하면 `repeated_support`, 모두 반대하면 `repeated_opposition`, 판정이 갈리면 `mixed`입니다.
- **한계를 기록합니다.** 이 검정은 귀무가설에서 독립적인 쌍마다 두 부호가 같은 확률로 나오는 상황에 적용합니다. 같은 집단을 반복 측정하거나 연속된 시계열을 이 방식으로 검정하면 안 됩니다. `verify`는 저장된 계획과 관측값의 해시와 계산을 대조합니다. 관측의 진위, 서로 다른 ID 사이의 독립성, 등록 시점이나 인과관계는 별도 확인이 필요합니다.

## 5. 사람과 AI에게 결과 전하기

```bash
python3 -m nodera brief reports/research/learning-record.json --lang ko
python3 -m nodera share reports/research/learning-record.json --inbox runs/inbox
python3 -m nodera inbox --inbox runs/inbox --limit 1
```

위 명령은 로컬 받은편지함에 요약을 저장합니다. 이 비교에서 무엇을 측정했는지는 공개 가능한 계획과 함께 설명하고, 다른 대조군까지 포함한 전체 연구도 함께 읽어 주세요. [다른 앱에서 읽는 방법](gateway.md)과 [수신자가 동의한 채널에 공유하는 방법](sharing.md)을 참고하세요.
