[홈](../README.md) · [첫 세계 열기](guide.ko.md) · **검증 기록** · [사건 대조 방법](verification.md) · [대규모 실험](scaling.md)

# NODERA 검증 기록

## 0.21.0에서 새로 확인한 것

등록된 연구 53건 중 30건이 주 기준을 충족했고 [23건이 미달](claims.md)했습니다. 아래 첫 명령은 53쌍의 계획서와 결과, 선행 연구와 판정을 대조하고 최근 28건의 집계를 검산합니다.

```bash
python3 -m nodera research audit --progress --check reports
python3 -m nodera research audit --benchmarks --check reports
python3 tools/study_fleet.py --check reports/fleet
python3 tools/study_fleet.py --check reports/sustained
python3 tools/build_fleet_view.py --check reports/sustained/explorer.html
python3 -m unittest tests.test_fleet tests.test_fleet_view tests.test_socketpool tests.test_decisions tests.test_reasoning
```

| 검증 | 재현 범위 |
| --- | --- |
| [분산 처리](fleet.md) | [첫 실행](https://github.com/proofnova/nodera/actions/runs/53233399815)과 [후속 실행](https://github.com/proofnova/nodera/actions/runs/53233708212)은 각각 독립 작업자 8대와 순차 대조 1대입니다. 두 실행의 96개 묶음 기록을 작업 정보와 대조하고 원래 그림 계산법으로 서로 다른 세계 26,624개를 전부 재계산했습니다. |
| [분산 실험 탐색기](../reports/sustained/explorer.html) | 오프라인 Chrome에서 320·390·580·768·1,024·1,440px 너비를 확인했습니다. 두 실험과 전체·회차별 시간, 여덟 행의 묶음별 세부 기록을 대조했습니다. |
| [TCP 연결 복구](socketpool.md) | 한 장비에서 다섯 조건을 각각 3회 실행했습니다. 유실 24건 중 작업자 교체 6건, 중복 응답 24건을 포함해 1,968회 계산한 결과가 논리적 작업 1,920개의 대조값과 일치했습니다. |
| [물품 선택](decisions.md) | 56개 문제와 140개 응답 자료 파일로 1,120건을 검산했습니다. 문제별로 64개 후보를 전부 검사해 정답과 프로그램을 대조했습니다. |
| [그림 추론](reasoning.md) | 25문제의 보기 순서, 픽셀, 사전에 제출한 답안과 400개 응답 기록을 대조했습니다. 고정 프로그램은 원본으로 재실행합니다. 에이전트의 경우 공개한 답을 채점하며 새로 생성하지 않습니다. |

## 0.20.0에서 새로 확인한 것

[연구 48건](../nodera/findings.json) 중 27건이 주 기준을 충족했고 [21건은 미달](claims.md)했습니다. 첫 명령은 48건의 계획과 결과 파일이 등록본과 일치하는지 확인하고 최근 23건의 공개 집계를 다시 계산합니다. 다음 명령은 기록에 남긴 시간을 그대로 두고 탐색 경로와 전송량, 판정, 화면을 재현합니다.

```bash
python3 -m nodera research audit --progress --check reports
python3 tools/study_workers.py --check reports/workers
python3 tools/study_batches.py --check reports/batches
python3 tools/build_workers_view.py --check reports/batches/explorer.html
python3 -m unittest tests.test_workers tests.test_batches tests.test_sprint_batch tests.test_workers_view tests.test_circuits tests.test_circuit_bounds tests.test_replication tests.test_capacity_release tests.test_checkpoint
```

| 검증 | 확인한 범위 |
| --- | --- |
| [네 작업자](workers.md) · [세대별 전송](batches.md) | 서로 다른 128문제, 512회 측정입니다. 기존 장부와 새 방법의 목표 도달, 실패, 전송량을 대조했습니다. 원래 그림 계산법으로 모든 풀이 목록의 해시를 재현했습니다. |
| [실험 탐색기](../reports/batches/explorer.html) | Chrome을 오프라인으로 두고 320·390·580·768·1,024·1,440px 너비에서 각각 512행을 열었습니다. 두 실험·두 유형, 산점도, 문제 선택과 처음·끝 이동을 확인했습니다. |
| [경로 비교](circuits.md) | 원본 2,820개 경로와 15개 배치로 7승 7무 1패를 재현했습니다. 사후 검산에서 일곱 무승부의 승리 불가능성을 확인했습니다. 마지막 배치의 [추가 검산](../reports/circuits/completion.json)까지 포함해 정수화한 구간 거리 기준 15개 최솟값을 확인했습니다. |
| [제조업 가동률](replication.md) | 은행의 두 원본 파일로 41개 발표 시점과 1,229개 입력값, 39건의 예측과 오차를 대조했습니다. 2027년 1월 관측값은 두 파일 모두 아직 없어 별도 채점을 보류합니다. |
| [비공개 실험](checkpoint.md) | 실제 등록부는 0/64명입니다. 별도 임시 공간에서 합성 응답 0·1·63·64건, 판정 경계, 손실 증가, 파일 변경과 두 계산 불일치에 대한 처리를 확인했습니다. |
| 배포와 공유 | 소스 트리 밖에서 설치본으로 새 문제를 풀고 한 프로세스로 재검산했습니다. 제한된 PostgreSQL 역할로 네 연구의 한국어·영어 소식 8건을 저장하고 조회했습니다. 외부 발송은 하지 않았습니다. |

## 0.19.0에서 새로 확인한 것

[공개한 연구 44건](../nodera/findings.json) 중 25건이 주 기준을 충족했고 [19건이 미달](claims.md)했습니다. 아래 첫 명령은 계획서·보고서 44쌍의 해시, 선행 연구와 판정을 대조하고 최근 19건의 공개 집계를 검산합니다. 재현에 필요한 원자료 경로와 출처는 각 연구에 있습니다.

```bash
python3 -m nodera research audit --progress --check reports
python3 tools/study_elapsed.py --check reports/elapsed
python3 tools/study_frontierclock.py --check reports/frontierclock
python3 tools/build_vintage_view.py --check reports/vintages/explorer.html
python3 -m unittest tests.test_size_model tests.test_elapsed tests.test_frontierclock tests.test_vintages tests.test_vintage_bounds tests.test_vintage_view tests.test_outlook
```

| 검증 | 확인한 범위 |
| --- | --- |
| [시간 측정](elapsed.md) · [새 탐색 정책](frontierclock.md) | 매 실험에 512회의 기록이 있습니다. 측정 순서를 대조하고 같은 출발 조건의 두 실행에서 조합 수, 풀이 수와 장부가 일치하는지 확인합니다. 다시 잰 시간이 원본과 같을 것을 요구하지 않습니다. |
| [크기와 모양](scalinglaw.md) | 전복에서 검토한 32개 설정과 기존 비교값, 펭귄 342마리의 5개 분할과 20회 반복을 대조합니다. |
| [연도별 예측](vintages.md) | 자료 시점 41개에서 값 1,230개를 고정했습니다. 사후 계산의 경계값을 분수로 검산했습니다. 오프라인 Chrome에서 화면 너비 8종과 비중 6개, 연도 40개의 예측값을 확인했습니다. |
| [전문가와의 비교](outlook.md) | 두 원본의 목표 분기를 226개 모두 맞추고 미래 자료가 선택에 쓰이지 않는지 대조합니다. 전문가 전망에 직전 관측을 섞는 모든 고정 비중을 볼록성으로 검토했습니다. |

## 0.18.0에서 새로 확인한 것

[당시 연구 39건](https://github.com/proofnova/nodera/blob/e08f6cee2cf8d7e63ca9fad5fa67e4072518539d/nodera/findings.json) 모두의 계획서와 결과 요약을 대조합니다. 주 기준은 23건이 충족했고 [16건이 미달](claims.md)했습니다. 첫 명령은 등록된 해시와 연구 간 연결을 확인하고 최근 14건의 공개 집계를 검산합니다. 각 원자료로 학습부터 재현하는 방법은 아래 연구별 문서에 있습니다.

```bash
python3 -m nodera research audit --progress --check reports
python3 tools/study_transmission.py --check reports/transmission
python3 tools/build_transfer_view.py --check reports/transmission/explorer.html
python3 -m nodera research live --design
python3 -m unittest tests.test_tutoring tests.test_laws tests.test_hidden_worlds tests.test_transmission tests.test_transfer_view tests.test_measurements tests.test_adaptation tests.test_safeguard tests.test_live_design tests.test_enrollment
```

| 검증 | 확인한 범위 |
| --- | --- |
| [수학 학습](tutoring.md) | 공개 원본의 완료 기록 274개로 단원별 집계를 다시 만들고 PostgreSQL에서도 대조했습니다. 원본과 식별자는 저장소에 넣지 않았습니다. |
| [학습자 간 전달](transmission.md) | 공개한 커밋 번호로 64회를 재생성했습니다. 오프라인 Chrome에서 64회와 10개 분할, 전체 평균을 대조하고 화면 너비 320~1,280픽셀 8종을 검사했습니다. |
| [실측 자료](measurements.md) · [다른 분야에 적용](adaptation.md) | 원자료로 10개 분할과 예시 8개를 쓴 100회를 다시 계산했습니다. 위성 표는 원본 HTML과 보존한 네 열로 각각 검산했습니다. |
| [추가 오차 제한](safeguard.md) | 39,366개 경로 시험과 전복 자료의 순차 재생 83,500개 지점에서 한도를 검사했습니다. |
| [명부](enrollment.md) · [설계 민감도](live-design.md) | 동의 확인, 중복 파일, 제외 사유와 열람 제한을 합성 입력으로 검사했습니다. 실제 참여자는 0명입니다. |

## 0.17.0에서 새로 확인한 것

[당시 35개 연구](https://github.com/proofnova/nodera/blob/f68f32a438fabd62398d8d4e5d255cb37c40939b/nodera/findings.json)의 계획서와 결과 요약을 검증합니다. 주 기준은 20개가 충족했고 [15개가 미달](claims.md)했습니다. 아래 첫 명령은 각 연구의 해시와 선행 관계를 확인하고 최근 10개의 공개 자료를 검산합니다. 원본으로 계산을 반복하려면 표의 문서를 참고하세요.

```bash
python3 -m nodera research audit --progress --check reports
python3 -m unittest tests.test_advice tests.test_advice_view tests.test_text_rules tests.test_strings_audit tests.test_explore tests.test_structural tests.test_concepts_audit tests.test_strips tests.test_deliberate tests.test_deliberate_audit
```

| 연구 | 확인한 범위 |
| --- | --- |
| [오목 판단](advice.md) | 40명 4,800건의 첫 답, 추천, 최종 선택을 PostgreSQL에서 별도 집계했습니다. 오프라인 화면의 6가지 조합에서 값 48개를 CSV와 대조했습니다. 화면 너비 320~1,280px 여덟 종류에서 가로 넘침과 외부 요청이 없었습니다. |
| [문자열 정리](strings.md) | 파일 100개의 제약 362개에서 중복 한 쌍을 제거했습니다. 361회 모두 같은 입력이 시범 예시에 남지 않도록 하고 예측을 모은 뒤 채점했습니다. |
| [새 격자](concepts.md) | 기존 1,920개 파일과 새로 평가한 160개 사이에서 같은 문제를 제외하도록 확인했습니다. 원래 314개의 모든 순위와 예측 해시를 재검사했습니다. |
| [기존 답 재검토](deliberate.md) | 한 줄 901개와 작은 격자 149개를 모두 평가했습니다. 이 중 긴 입력 286개는 비교에서 분리했습니다. 앞선 160개 문제의 후보 순서와 정오를 재현했습니다. |

## 0.16.0에서 새로 확인한 것

[연구 31건](../nodera/findings.json)의 계획서와 결과 요약을 해시, 선행 연구, 사전 판정과 대조했습니다. 17건은 통과했고 [14건은 미달](claims.md)했습니다. 아래 명령은 여섯 건의 후속 결과를 검산합니다. 사람 기록을 처음부터 다시 읽는 절차와 문제별 프로그램 재실행은 각 문서에 있습니다.

```bash
python3 -m nodera research audit --progress --check reports
python3 -m unittest tests.test_study_progress tests.test_inheritance tests.test_ensemble tests.test_tours tests.test_optimality tests.test_skill_cases
```

| 검증 대상 | 검산한 내용 |
| --- | --- |
| [풀이 재사용](inheritance.md)과 [합성 그림](skills.md) | 이전 답 38개 유지, 41개 추가, 나머지 242개 추가 정답 없음. 정해진 네 종류의 합성 문제는 서로 다른 입력 640개로 구성했고 시험 입력 256개를 맞혔습니다. |
| [남은 평가](remaining.md)와 [두 번째 검토](reconsider.md) | 54문제 73개 시험 입력을 두 번씩 재실행했습니다. 처음 69개, 다음 73개가 정답이었습니다. 미제출 처리에 따른 사람과의 비교를 포함해 PostgreSQL에서 14개 집계를 대조했습니다. |
| [경로와 최적성](tours.md) | 원본 16,103건에서 조건에 맞는 기록을 다시 추출하고 작업자 6개와 4개로 계산했습니다. 최초 인증은 5개, 결과를 본 뒤의 기하학적 증명은 6개입니다. 작은 격자에서 모든 순서를 나열한 결과와도 대조했습니다. |
| [탐색기](../reports/tours/explorer.html) | 오프라인 Chrome에서 여섯 배치의 누적 거리 1,177개와 두 가지 표시 방식을 검사했습니다. 320~1,440px의 여덟 화면 너비에서 페이지 가로 넘침이 없었고 외부 요청도 없었습니다. |
| [연간 예측](ensemble.md) | 400건의 예측과 16구간에 걸친 80개 기준별 비교를 다시 계산했습니다. 주요 8구간 중 7개를 통과해 전체 기준 미달입니다. |
| 패키지와 공유 | 저장소 밖에 설치해 새 규칙과 검산 명령을 실행했습니다. 테스트용 PostgreSQL 18.7의 제한된 역할로 한영 해설 12건을 저장하고 읽었습니다. 외부 발송은 없었습니다. |

## 0.15.0에서 새로 확인한 것

| 검증 대상 | 확인 방법과 결과 |
| --- | --- |
| [고정 프로그램](generalization.md)과 [문제별 풀이](workshop.md) | 이전 314문제의 입력 387개를 다시 실행했습니다. 기존 정답 30개를 유지하고 훈련에서 8개를 더 풀었지만 평가에서는 0개였습니다. 별도 추첨한 18문제에서는 새 풀이가 입력 22개를 모두 맞혔습니다. |
| [사람의 기록](bounds.md) | 공개 원본 4,681행으로 입력별 표를 다시 만들었습니다. PostgreSQL 임시 테이블에 세션 ID와 시간은 넣지 않고 두 가지 미제출 처리 방법으로 12개 비교를 검산했습니다. |
| [예시만 본 팀](blindfold.md)과 [시험 입력도 본 팀](paired.md) | 24문제의 순서와 구성을 고정했습니다. 두 팀의 코드를 각각 공개한 뒤 채점했습니다. 완전 해결은 14개와 23개였습니다. 9개 개선, 15개 유지, 0개 손실입니다. |
| [비교 탐색기](../reports/blindfold/explorer.html) | 오프라인 Chrome에서 두 조건의 24문제와 입력 34개를 열어 보고 두 미제출 설정의 지표를 비교했습니다. 320·390·470·620·768·900·1,024·1,440px에서 화면이 가로로 넘치지 않았고 외부 요청도 없었습니다. |
| 패키지와 공유 | 저장소 밖에서 설치본으로 연구 25건을 조회하고 다섯 건을 재집계했습니다. 제한된 PostgreSQL 역할로 5개 연구의 한영 해설 10건을 저장하고 읽었습니다. 외부로 발송하지 않았습니다. |

```bash
python3 -m nodera research audit --learning --check reports
python3 -m unittest tests.test_generalization tests.test_learning_audit tests.test_attempt_bounds tests.test_blindfold_view
```

## 0.14.0에서 새로 확인한 것

| 검증 대상 | 확인 방법과 결과 |
| --- | --- |
| [글로 배운 규칙](apprentice.md) | 설명과 풀이를 따로 고정했습니다. 작업자 4개와 2개로 314문제의 387개 시험 입력을 재생해 결과 파일을 대조했습니다. 선정한 30문제에서 25개, 연결을 바꾼 대조군에서 0개였습니다. |
| [다음 AI의 수정](revision.md) | 작업자 4개와 3개로 원래 예측을 확인하고 후속 판정을 비교했습니다. 기존 25개를 유지하고 실패 5개를 고쳤습니다. 두 차례 모두 다른 284개에서는 0개였습니다. |
| [사람과 AI의 공동 판단](teaming.md) | 원자료 2개로 4,000회 재표집 구간과 집계표를 재현했습니다. PostgreSQL 18.7 임시 테이블에서 주 분석과 민감도 분석의 51개 집단별 수치도 대조했습니다. 외부 연구 자료입니다. |
| [탐색기](../reports/apprentice/explorer.html) | 오프라인 Chrome에서 320·390·580·768·1,024·1,440px로 확인했습니다. 수업 30개와 시험 입력 37개에서 정답 공개와 숨김, 실패 5개에서 두 번째 예측 표시를 확인했습니다. 외부 요청은 없었습니다. |
| 설치 패키지와 받은편지함 | 소스 밖에 설치한 패키지로 수업 30개와 연구 20건을 읽고 두 선택기를 실행했습니다. 제한된 PostgreSQL 역할로 세 연구의 한영 해설 6건을 저장하고 읽었습니다. 외부 전송은 하지 않았습니다. |

```bash
python3 -m nodera research audit --teaching --check reports
python3 -m unittest tests.test_apprentice tests.test_teaming
```

공개 표 검산과 원자료 재생의 범위는 다릅니다. 전자는 저장된 응답을 확인할 수 없습니다. 후자의 명령은 [전달](apprentice.md), [수정](revision.md), [공동 판단](teaming.md) 문서에 있습니다. NODERA를 사용한 64명의 실제 판단 자료는 아직 없습니다.

## 0.13.0에서 새로 확인한 것

| 검증 대상 | 확인 방법과 결과 |
| --- | --- |
| [과반수 보호](council.md) | 첫 응답 8,837건을 작업자 4개와 3개로 재생했습니다. 두 묶음에 한 번씩 나온 같은 문제를 하나씩 뺀 399문제씩의 결과도 판정이 같았습니다. |
| [새로 생성한 문제](novel.md) | 생성기와 채점 계획을 먼저 공개하고 해당 커밋에서 시드를 정했습니다. 두 실행에서 400문제의 시험 입력 800개가 모두 일치했습니다. |
| [외부 시험](unseen.md)과 [후속 규칙](repertoire.md) | 각 실행에서 347문제의 시험 입력 435개를 대조했습니다. 원래 0개, 후속 개발 표본 23개, 나머지 표본 0개가 반복 실행에서도 같았습니다. |
| [공개 집계 검산](../nodera/progress.py) | 공개 표 4개의 1,894행에서 판정값을 검산했습니다. 숫자, 집단 분류, 누락과 잘못된 해시를 바꿔 거부 여부도 확인했습니다. |
| [검토 실험](live.md) | 테스트 응답으로 무작위 배정 64가지와 12문항의 첫 선택 잠금, 제안 시점, 파일 저장과 삭제를 확인했습니다. 오프라인 Chrome에서 320·390·580·768·1,024·1,440px를 확인했습니다. 외부 요청이 없었습니다. 실제 참여자 자료는 없습니다. |
| 패키지와 PostgreSQL | 별도 경로에 설치한 패키지로 생성한 참여 화면이 공개 파일과 일치했습니다. PostgreSQL 18.7의 권한을 제한한 역할로 네 연구의 한영 해설 여덟 건을 저장하고 읽었습니다. 외부 전송은 하지 않았습니다. |

```bash
python3 -m nodera research audit --followups --check reports
python3 -m nodera research live --check reports/live/pilot.html
python3 -m unittest tests.test_progress tests.test_repertoire tests.test_live tests.test_live_view
```

## 0.12.0에서 새로 확인한 것

| 검증 대상 | 확인 방법과 결과 |
| --- | --- |
| [답을 고르는 규칙](partnership.md) | 두 자료의 첫 제출 8,837건을 재계산했습니다. 참여자별 원본을 공개하지 않고 과제별 집계를 남겼습니다. 훈련 400문제에서는 오답 327건을 고쳤고 정답 28건을 잃었습니다. |
| [규칙 확장](synthesis.md) | 공개한 코드와 문제 파일의 해시를 확인하고 835개 시험 입력의 후보를 채점 전 확정했습니다. 작업자 5개와 3개로 만든 결과가 일치했습니다. [원본 및 변형 320조건](variants.md)은 별도 사후 검사입니다. |
| [공개 결과 검산](../nodera/joint.py) | 3개 CSV의 2,000행에서 주 지표를 다시 계산하고 변경된 수치와 후보 누락을 거부하는지 시험했습니다. 이 검산만으로는 개인별 분석을 재현할 수 없습니다. |
| [오프라인 탐색기](../reports/partnership/explorer.html) | Chrome의 320·390·580·768·1,024·1,440px에서 가로 넘침이 없었습니다. 구간 네 개의 수치, 전이 결과 여덟 행, 키보드 선택과 연습 세 가지를 대조했습니다. 외부 요청은 없었습니다. |
| 패키지와 PostgreSQL | 설치한 명령을 저장소 밖에서 실행했습니다. 제한된 역할로 PostgreSQL 18.7에 두 연구의 한국어와 영어 해설 네 건을 기록하고 읽었습니다. 외부로 보내지 않았습니다. |

```bash
python3 -m nodera research audit --check reports
python3 tools/joint_view.py --check
python3 -m unittest tests.test_joint tests.test_joint_view tests.test_study_partnership tests.test_study_synthesis tests.test_variants
```

## 0.11.0에서 새로 확인한 것

[사람과 프로그램 비교](human.md) · [평가 계획](human-comparison-plan.md) · [공개 연구 목록](../nodera/findings.json)

| 검증 대상 | 확인 방법과 결과 |
| --- | --- |
| [격자 추론](induction.md) | 평가 과제 400개와 H-ARC 제출 7,820건을 다시 읽어 후보, 정답과 집계 파일을 대조했습니다. 사람의 정답 표시와 직접 비교가 다른 26건은 두 채점법으로 확인했습니다. |
| [알파벳 계산](alphabet.md) | 원자료 28,210행의 참·거짓과 정확도를 재계산했습니다. 처음 본 식, 반복된 식, 시간 및 키 조건을 제한한 결과까지 대조했습니다. |
| [경로 두 방식](refinement.md) | 16,103행에서 사전에 정한 여섯 배치를 다시 골랐습니다. 기존 도구와 후보 24개를 쓰는 탐색을 모두 재실행했습니다. 두 집계가 각각 공개 파일과 일치했습니다. |
| [비교 탐색기](../tests/test_comparison.py) | 오프라인 Chrome에서 너비 320·390·580·768·1,024·1,440px를 확인했습니다. 두 시도 조건의 800칸을 CSV와 대조하고, 키보드 이동과 결과 필터를 시험했습니다. 외부 요청은 없었습니다. |
| 설치 및 한영 공유 | 저장소 밖에 설치한 프로그램에서 비교 검산, 새 격자 풀이와 마을 경로 개선을 실행했습니다. 제한된 역할로 PostgreSQL 18.7에 연구 네 건의 한영 소식 여덟 개를 저장하고 읽었습니다. 외부 메시지를 보내지 않았습니다. |

기본 테스트는 인터넷에서 참가자 기록을 내려받지 않습니다. 원본을 로컬에서 확인하려면 [알파벳 원본 준비](alphabet.md) 후 `NODERA_ALPHABET_ARCHIVE`에 해당 ZIP 경로를 지정하세요. 이 파일이 없으면 전체 알파벳 기록을 재실행하는 선택 검사 한 건을 건너뜁니다. [격자](induction.md)와 [경로](panel.md)의 원자료 재실행 명령은 각 안내에 있습니다. 아래 `nodera_test`는 별도로 준비한 [PostgreSQL 테스트 서비스](postgres.md)입니다.

```bash
NODERA_TEST_DATABASE_URL='service=nodera_test' NODERA_ALPHABET_ARCHIVE=runs/alphabet.zip python3 -m unittest discover -v
python3 -m nodera research compare --check reports
```

## 0.10.0에서 새로 확인한 것

[릴레이 실험 해설](relay.md) · [예측법을 다른 자료에 적용한 결과](transfer.md) · [메신저 모의 시험](consent-study.md)

| 검증 대상 | 확인 방법과 결과 |
| --- | --- |
| [첫 릴레이 실험](../tests/test_relay.py) | 네 묶음에서 256개 출발 조건에 여섯 방법을 적용한 1,536개 기록을 검산했습니다. 여덟 비교 중 일곱 개만 통과해 전체 판정은 미달입니다. |
| [후속 검증](../tests/test_confirmation.py) | 실험 코드의 해시와 출발 조건의 분리를 검사했습니다. 3,072개 기록에서 12세대의 누적 풀이 수로 목표 도달 시점과 여덟 판정을 다시 계산했습니다. 모두 기준을 충족했습니다. 두 실험 모두 작업자 수를 바꿔 전체를 재실행하고 공개 기록과 대조했습니다. |
| [결과 탐색기](../tests/test_relay_view.py) | 오프라인 Chrome에서 너비 320·390·580·768·1,024·1,440px로 열어 보았습니다. 생성한 HTML과 공개본을 대조하고 집계와 관측 파일 중 하나라도 바뀌면 생성을 거부하는지 확인했습니다. |
| [기온과 허리케인](../tests/test_study_transfer.py) | 고정한 원본 세 파일과 저장소의 연간 자료를 각각 사용해 예측 300건을 재현했습니다. 별도의 정수 연산으로 예측과 판정을 검산했습니다. 전년도 값과 30년 평균을 모두 이긴 구간은 여섯 개 중 없었습니다. |
| [공유 조건](../tests/test_study_consent.py) | 두 언어와 7개 경로에서 220쌍을 평가했습니다. 허용한 220건에만 모의 요청이 나갔습니다. 중복된 수신자나 발신자 필드를 거부하고 중복 필드가 있는 발송 응답은 미확인으로 처리합니다. 실제 계정으로 발송하지 않았습니다. |
| [설치한 프로그램과 연구 소식](../tests/test_study_briefs.py) | 저장소 밖에 설치해 공개 목록과 후속 실험을 읽었습니다. 제한된 작업자 권한으로 PostgreSQL 받은편지함에 세 연구의 한국어·영어 소식 여섯 개를 저장하고 다시 읽었습니다. 발표본 해시가 다른 요약은 거부합니다. |

Linux에서 Python 3.14.4, 격리된 PostgreSQL 18.7, Z3 5.5.0을 사용해 **자동 테스트 468개**를 건너뛴 항목 없이 통과했습니다. [물 비축량의 수식 검증](overflow-proof.md)도 다시 실행했습니다. 같은 환경을 준비하려면 아래 [PostgreSQL 테스트 설정](postgres.md)을 먼저 확인하세요.

## 0.9.0에서 새로 확인한 것

[검증 결과와 남은 질문](evidence.md) · [연구 도서관 사용법](research.md) · [과거 오차를 활용한 기온 예측](history.md)

| 검증 대상 | 실제로 한 일 |
| --- | --- |
| 연구 도서관과 노트 | Chrome을 오프라인으로 두고 너비 320·390·768·1,440px에서 36건 검색, 다른 분야와 연결, 노트 내려받기를 확인했습니다. `#water`는 5건을 찾았습니다. 별도의 온라인 검색에서 Crossref 서지정보 5건을 가져와 41건인 지도를 만들었습니다. |
| [발명 속도](../tests/test_ledger.py) | 두 연구를 작업자 수를 바꿔 다시 실행했습니다. 모든 출발 조건의 목표 달성 시점, 미달, 동점, 평균과 검정값을 대조했습니다. 두 연구 모두 사전 지정한 전체 성공 기준은 미달입니다. |
| [가설과 결과](../tests/test_research.py) | 실험 계획부터 두 차례의 CSV 입력까지 재구성해 공개 JSON과 대조했습니다. 중복 ID, 관측 수 불일치, 결과나 지표 변경, 선행 실험에서 불리한 결과가 사라지는 경우를 검사했습니다. |
| [관측 자료](../tests/test_study_history.py) | NASA에서 받은 원본과 저장소의 연간 관측값으로 각각 실행해 관측 141개, 예측 100개와 집계가 동일했습니다. 연도별 예측을 정수 연산으로 독립 계산하고 미래의 관측을 바꿔 과거 선택에 영향이 없는지 확인했습니다. |
| [경로 계획](../tests/test_routes.py) | 고정한 PathGame 파일의 해시와 제외 건수를 확인하고, 방문 순서와 길이를 별도로 다시 계산했습니다. 작업자 3명과 4명의 집계가 일치했습니다. 사람별 원본은 저장소에 올리지 않았습니다. |
| [물 배분](../tests/test_study_protected.py) | 128회 비교를 재실행해 표와 CSV를 대조했습니다. 마을별 관측 9,216건에서 미리 정한 헌장과 공급·비축량을 확인했습니다. [수식 검증](overflow-proof.md)에는 Z3를 사용하고 [독립 검사기](../tests/test_water_audit.py)에 정상 및 변경된 장부를 각각 2,472건 입력했습니다. |
| 설치 및 보관 | 저장소 밖에서 설치한 패키지로 도서관을 생성했습니다. 격리한 PostgreSQL 18.7에서 권한을 제한한 작업자로 다섯 조건을 실행해 SQLite의 12세대 기록, 한영 해설, 지도와 바이트 단위로 대조했습니다. 이어서 4세대를 연장해 검증했습니다. |
| [사람에게 전달하는 요약](../tests/test_research_briefs.py) | 연구 노트 원문, 관측 ID와 개별 값이 요약에 들어가지 않는지 점검했습니다. 로컬 PostgreSQL 받은편지함에 결과를 저장하고 읽었습니다. 실제 외부 메신저로 발송하지 않았습니다. |

Linux의 Python 3.14.4, PostgreSQL 18.7, Z3 5.5.0 환경에서 자동 테스트 **433개**가 건너뛴 항목 없이 통과했습니다. [기온 관측소](history.md)도 Chrome에서 320·390·768·1,024·1,440px로 열어 연도 이동, 비교선 선택과 과거 오차 표를 확인했습니다. [공개 연구 목록](../nodera/findings.json)의 계획과 결과가 등록된 파일 해시와 일치하는지도 검사합니다. 다음 명령에서 `nodera_test`는 사용자가 별도로 지정하는 [테스트용 서비스](postgres.md)입니다.

```bash
python3 -m pip install '.[postgres,proof]'
python3 tools/prove_overflow.py --check reports/evidence/proof.json
NODERA_TEST_DATABASE_URL='service=nodera_test' python3 -m unittest discover -v
```

## 0.8.0에서 새로 확인한 것

[강을 나누는 마을들](commons.md)에서 AI들의 공동 설계와 물 나눔을 분리해 시험했습니다. Linux 한 대의 Python 3.14.4와 격리된 PostgreSQL 18.7에서 자동 테스트 **343개**가 통과했습니다.

| 검증 항목 | 확인한 내용 |
| --- | --- |
| [비교 연구](../reports/commons/study/study.md) | 시작 조건 64개마다 여섯 마을이 12세대를 보낸 결과를 네 조건에서 비교했습니다. 작업자 3명과 4명으로 만든 CSV 256행과 연구 보고서가 각각 바이트 단위로 일치했습니다. |
| [배분과 계승](../tests/test_basin.py) | 주민 수요와 비축분 보호, 물 제공을 거절한 마을의 수령, 강우량 대비 집수 상한, 전체 물 수지를 검사했습니다. 같은 설계를 독자적으로 발견했을 때 자기 마을에 남은 기록을 우선했습니다. |
| [사람의 결정](../tests/test_deliberation.py) | 비축량을 8에서 0으로 낮추면 총부족량은 10단위 개선됐지만 6번 마을의 부족량은 3단위 증가해 보류했습니다. 최저 충족률의 1%p 미만 하락도 감지하며 개선안도 자동으로 적용하지 않았습니다. |
| [저장소와 복구](../tests/test_commons_storage.py) | PostgreSQL과 SQLite에서 기본 12세대를 실행해 JSON, HTML, 한영 해설이 각각 같았습니다. 새 헌장으로 4세대를 연장해 과거 기록이 보존되는지 확인했습니다. 중단, 체크포인트 쓰기 실패, 완료 직전 장애와 다른 모드로 잘못 이어 가는 경우도 시험했습니다. |
| [지도와 헌장](../tests/test_commons_view.py) | Chrome에서 320·390·768·1,440px 너비로 실행해 외부 요청 없이 지도를 열고, 세대를 이동하고, 언어를 바꾸고, 헌장 파일을 내려받아 비교했습니다. 변경 전후에 원본 기록이 같았습니다. |
| [한영 소식](../tests/test_commons_briefs.py) | 두 언어 모두 전체 공급량과 손해 본 마을 수를 함께 표시했습니다. 받은편지함의 여덟 종류, 총 16개 예제 내용을 공개 자료와 대조했습니다. 실제 외부 계정에 발송하지 않았습니다. |
| 설치와 실행 상한 | 저장소 밖에서 설치한 패키지로 공개 지도를 재현했습니다. PostgreSQL에서 12개 마을, 128세대, 마을당 세대별 최대 128회 조건으로 완료하고 네 조건의 공개 기록을 다시 검증했습니다. 동시 사용자 수나 서버 처리량을 측정한 시험은 아닙니다. |

```bash
NODERA_TEST_DATABASE_URL='service=nodera_test' python3 -m unittest discover -v
python3 -m nodera verify-commons reports/commons/example
python3 -m nodera council reports/commons/example --charter examples/charter.json
python3 tools/study_commons.py --seeds 64 --jobs 4 --out runs/commons-check
```

[공개 기록 검증](../nodera/commons.py)은 제공한 설정으로 결과를 재현할 수 있는지 확인합니다. 기록을 만든 사람이 누구인지, 실제로 동의를 받았는지, 시뮬레이션의 가정이 현실과 맞는지까지 확인하지 않습니다.

## 0.7.0에서 새로 확인한 것

[연결 설정](channels.md)은 8개에서 **32개 유형**으로 늘었습니다. 같은 서비스의 여러 발송 방식, 기기 알림과 범용 웹훅을 포함합니다. Linux에서 Python 3.14.4와 격리된 PostgreSQL 18.7로 자동 테스트 **295개**가 통과했습니다.

| 검증 항목 | 확인한 내용 |
| --- | --- |
| 채널 설정 | 모든 설정 예제를 읽어 구현과 대조했습니다. 배포한 [예제 파일](../examples/channels.toml)의 모든 대상은 기본으로 꺼져 있습니다. 설치한 패키지에서도 32개 유형을 확인했습니다. |
| 한 곳만 선택 | `--channel`을 여러 번 지정하거나 같은 이름을 중복 지정한 경우, 목록에 없는 이름이 섞인 경우를 시험했습니다. `--check`는 저장소 연결과 외부 발송 없이 동작했습니다. |
| 동의와 요청 범위 | WhatsApp과 Messenger는 요청한 소식 ID, 대상 계정, 수신 시각과 동의가 일치해야 합니다. LINE 재시도 키와 Viber 구독 조건도 모의 요청으로 검증했습니다. |
| 로컬 HTTPS | PostgreSQL 대기열에 Gotify·ntfy·Nextcloud Talk 형식의 요청을 넣고 임시 HTTPS 서버에서 메서드와 인증 헤더, 본문을 검사했습니다. 대기 중 변경한 대화방은 차단됐습니다. 원래 대화방을 복원하고 재실행한 뒤 각 형식별로 한 건씩 수신했습니다. |
| 기기 공유 | Chrome에서 320, 390, 768, 1,380px 너비로 공유 메뉴의 성공·취소·거부·미지원 응답을 모의 시험했습니다. 공유 본문, 복사 결과와 실제 저장된 TXT 내용이 선택한 요약과 일치했고 질문은 포함되지 않았습니다. |

실제 고객 계정과 휴대폰의 메신저로 전송하지 않았습니다. 권한, 지원되는 앱 목록, 운영 서버의 응답과 최종 수신은 사용하는 계정과 기기에서 확인해야 합니다. [개인 메신저](../tests/test_social_channels.py) · [협업 앱](../tests/test_work_channels.py) · [아시아 업무용 메신저](../tests/test_asia_channels.py) · [개인 알림](../tests/test_push_channels.py) · [대상 선택과 발송](../tests/test_sharing.py)

## 0.6.0에서 새로 확인한 것

[예제 받은편지함](sharing.md)에서 도구 발명 소식을 열고 `T9`을 입력하면 10세대 문명 3이 T35와 T59를 조합해 기본 동작 256단계의 설계도를 만들었다는 답을 볼 수 있습니다. 이 설명은 [공개된 실험 기록](../reports/frontier/example/frontier.json)에서 만들어집니다.

| 검증 항목 | 확인한 내용 |
| --- | --- |
| 해설의 근거 | 여섯 종류의 공개 보고서를 한국어와 영어로 다시 읽었습니다. 배포한 HTML의 12개 본문과 ID, [CloudEvents 예제](../reports/human/example.json)가 다시 만든 결과와 일치했습니다. |
| 오프라인 사용 | Chrome에서 320, 390, 768, 1,380px 너비로 목록·세부 검색, 저장, 한영 전환, 근거와 한계, 도구 번호 질문을 확인했습니다. HTML 외에 네트워크 요청은 없었습니다. |
| 실험 알림 | 별도 PostgreSQL의 실행 역할로 시작 조건 3개를 두 작업자에게 나눠 3세대를 실행했습니다. 합친 연구 브리핑만 한 건 저장됐고, SQLite에서도 본문과 ID가 같았습니다. |
| 동시 발송 | 로컬 시험용 HTTPS 수신 서버에서 인증 헤더와 CloudEvents ID를 대조했습니다. 한 건을 전송한 뒤 같은 내용을 다시 요청하고, 추가 1,000건을 PostgreSQL에서 네 프로세스로 처리했습니다. 수신 요청 1,001건과 서로 다른 ID 1,001개가 일치했습니다. |
| 전송 중 장애 | 두 저장소 모두에서 같은 작업을 동시에 요청하거나 오래된 작업자가 뒤늦게 응답하는 경우를 검사했습니다. 전송이 불확실하면 자동 재전송을 중단했습니다. 대상을 바꾼 작업 100건 뒤의 유효한 작업도 처리했습니다. |
| 메신저 규격 | Slack, Teams, 카카오톡 두 방식, Instagram, Telegram, Discord, 자체 웹훅의 요청 형식과 성공·거부·호출 제한 응답을 모의 시험했습니다. 실제 외부 계정으로 발송하지 않았습니다. 서비스별 권한, 연결된 앱 설정과 최종 수신은 별도 확인이 필요합니다. |
| 다른 앱에서 읽기 | 공식 MCP Python SDK 1.30.0으로 명령을 실행해 초기화와 목록·상세·리소스 읽기를 확인했습니다. OpenAPI 3.1 문서를 검증했고, 각 320개 세부 기록이 담긴 51건에서 50건을 한 번에 읽었습니다. 인증 실패, 페이지 이동, 이벤트 재생 경계도 검사했습니다. |

Linux 한 대에서 Python 3.14.4와 시험용 PostgreSQL 18.7로 **자동 테스트 250개**를 통과했습니다. 로컬 수신 시험은 실제 서비스의 속도나 모든 장애 상황에서의 단 한 번 전송을 보장하지 않습니다. 수신 서비스에서도 `source`와 `id`로 중복을 확인하세요.

```bash
NODERA_TEST_DATABASE_URL='service=nodera_test' python3 -m unittest discover -v
python3 -m nodera brief reports/frontier/study
python3 -m nodera share reports/frontier/study reports/frontier/example
```

[해설](../tests/test_briefs.py) · [메신저별 규격](../tests/test_channels.py) · [동시 처리와 복구](../tests/test_inbox.py) · [공유와 자동 발송](../tests/test_sharing.py) · [MCP와 HTTP](../tests/test_gateway.py)

## 0.5.0에서 새로 확인한 것

[발명 관측소](frontier.md)는 다른 문명의 도구를 가져오는 조건, 자기 문명의 도구만 계승하는 조건, 기본 동작만 남기는 조건을 같은 탐색 예산에서 비교합니다. 기존 강가의 세계는 저장 형식과 동작이 같아 엔진 버전을 0.4.0으로 유지했습니다.

| 검증 항목 | 확인한 내용 |
| --- | --- |
| 같은 과제와 예산 | [공개 실험](../reports/frontier/study/study.md)의 시드 32개에서 12세대씩 4개 문명, 3개 조건을 실행했습니다. 세 조건의 첫 세대 지표가 시드마다 같았습니다. 총 후보 442,368회를 시험했습니다. |
| 저장소 재현성 | PostgreSQL 18.7과 SQLite에서 시작 시드 1~32의 `frontier.json` 32쌍과 집계 CSV·Markdown의 바이트가 각각 일치했습니다. |
| 중단과 재개 | PostgreSQL에서 시드 19, 문명 8개, 총 64세대 중 8세대를 확정한 직후 종료 신호를 보냈습니다. 종료 코드 130과 일시 정지를 확인했습니다. 재개한 뒤 연속 실행과 공개 JSON 및 HTML이 일치했습니다. |
| 계승과 격리 | 같은 시점의 후보를 미리 사용하지 않는지, 문명이 하나일 때 공유 효과가 사라지는지, 잘못 연결된 설계도를 거절하는지 확인했습니다. |
| 이전 문명과 연결 | 0.4.0 실험의 마지막 작품 8개를 두 저장소에서 각각 가져왔습니다. 새 도구와 과제, 결과가 일치했고 변경한 작품은 거절했습니다. |
| 관측소 | Chrome에서 320~1,440px 화면, 발명 0건과 256세대 사례, 계보 이동, 재생과 정지, 그림 편집과 복원, 지표 변경을 확인했습니다. 로컬 HTML 외에 네트워크 요청은 없었습니다. |

Linux 한 대에서 Python 3.14.4와 별도 시험용 PostgreSQL 18.7을 사용했습니다. PostgreSQL을 포함해 **자동 테스트 180개**를 통과했습니다. 시험용 연결이 없으면 PostgreSQL 관련 테스트 7개를 건너뜁니다.

```bash
NODERA_TEST_DATABASE_URL='service=nodera_test' python3 -m unittest discover -v
python3 -m nodera verify-frontier reports/frontier/example
python3 -m nodera verify-frontier reports/frontier/heritage
```

[세대별 저장](../tests/test_frontier_store.py) · [발명과 검증](../tests/test_loom.py) · [실제 공개 결과 재계산](../tests/test_frontier.py) · [브라우저용 파일 생성](../tests/test_observatory.py) · [시드별 집계](../tests/test_study_frontier.py)

## 0.4.0에서 새로 확인한 것

**다른 AI가 남긴 지식을 새 세대가 활용하고, 틀린 지식은 바꿀 수 있을까요?** 서로 다른 시작 시드 8개에서 네 세대씩 계승·초기화 세계를 실행했습니다. 같은 시드로 기호의 뜻을 유지하는 실험과 3세대에 뒤집는 실험을 진행해 총 128개 세계를 관찰했습니다.

- [뜻을 유지한 실험](../reports/civilization/stable/study.md)에서 2~4세대 전체 턴의 수위 예측 적중률은 계승 쪽이 평균 7.44%p 높았습니다.
- [기호를 뒤집은 실험](../reports/civilization/shift/study.md)의 3세대 첫 24턴에는 계승 쪽이 평균 10.94%p 낮았습니다. 이 세대에서 기존 규칙 16개가 폐기됐습니다. 4세대 첫 24턴에는 계승 쪽이 평균 29.17%p 높았습니다.
- [뜻 유지 원자료](../reports/civilization/stable/pairs.csv)와 [뜻 반전 원자료](../reports/civilization/shift/pairs.csv)에 쌍별 적중 건수를 공개했습니다. [문서 테스트](../tests/test_docs.py)는 이 파일에서 평균을 다시 계산하고 예시 연대기를 CSV에서 복원해 비교합니다.

한 세계당 12개체로 시작해 최대 96턴 실행했습니다. 위 수치는 여러 세대에 걸쳐 규칙과 작품을 함께 전한 결과입니다. [실험 해석과 한계](civilization.md)를 함께 읽어 주세요.

| 시험 | 확인한 결과 |
| --- | --- |
| PostgreSQL 18.7과 SQLite 대조 | 시드 1의 고정 조건 8개 세계에서 59,892건, 시드 42의 반전 조건 8개 세계에서 59,214건이 일치했습니다. 총 119,106건의 순서와 내용, 요약, 세대별 유산과 보고서를 대조했습니다. |
| 중단과 연장 | 별도의 80턴 실험에서 2세대 12턴 뒤에 종료 신호를 보냈습니다. 재개 후 4세대까지의 사건 48,387건이 연속 실행과 일치했습니다. 5세대까지 연장해도 기존 결과 파일 32개의 내용과 수정 시각이 유지됐습니다. |
| 잘못된 계승 방지 | 가상 관측을 증거로 넣거나 제안자가 직접 검증하는 경우, 12건 중 9건과 10건의 경계, 독립 계보와 기호의 부족을 시험했습니다. 파일 누락은 저장 상태에서 복구하고 변경된 유산·요약·사건과 원본 세계 누락은 거절했습니다. |
| 이전 실험 호환성 | 시드 1의 기존 세 조건에서 0.3.0과 같은 요약과 순서로 사건 21,346건을 재현했습니다. |
| 부하 시험 | [초기 128개체와 1,024개체](scaling.md)의 PostgreSQL 문명에서 각각 2세대까지 진행했습니다. |

2027년 1월 1일 Linux 한 대에서 Python 3.14.4와 별도 시험용 PostgreSQL 18.7로 확인했습니다. [대조 도구](verification.md)는 실행마다 다른 식별자와 소요 시간을 구분합니다. 파일 비교는 운영자가 원본 데이터베이스까지 함께 바꾼 상황의 진본성을 보장하지 않습니다.

### 직접 검증하기

```bash
python3 -m unittest discover -v
NODERA_TEST_DATABASE_URL='service=nodera_test' python3 -m unittest discover -v
```

0.4.0 당시에는 시험용 접속 정보를 설정하지 않으면 PostgreSQL 테스트 5개를 건너뛰었습니다. 두 번째 명령은 [시험용 데이터베이스](postgres.md)를 준비한 환경에서 사용하세요. PostgreSQL을 포함한 자동 테스트 **145개**가 통과했습니다.

[공동 꿈](../tests/test_inquiry.py) · [작품 계승](../tests/test_culture.py) · [복구와 계승](../tests/test_civilization.py) · [연대기](../tests/test_chronicle.py) · [여러 시드](../tests/test_study_civilizations.py) · [저장소 대조](../tests/test_verify_civilizations.py)

## 이전 버전 0.3.0의 단일 세계 실험

**같은 조건으로 다시 실행하면 같은 일이 일어날까요?** 시드 20개와 조건 세 가지를 조합해 SQLite와 PostgreSQL에서 각각 60회 실행했습니다. 두 결과의 **요약 60개와 사건 456,997건**이 순서와 내용까지 일치했습니다. 이전 버전의 SQLite 기록과 이번 버전의 결과도 같은 방법으로 대조했습니다.

검증일은 2027년 1월 1일입니다. Linux 한 대에서 Python 3.14.4와 시험용 PostgreSQL 18.7을 사용했습니다. 별도 장비 사이의 전송, 서버 장애 조치 시간, 최대 동시 접속 수는 측정하지 않았습니다.

### 당시의 실행 조건

```bash
python3 -m unittest discover -v
python3 -m nodera t18 --store sqlite
```

0.3.0에서는 [PostgreSQL 시험 환경](postgres.md)을 포함한 당시의 자동 테스트 **99개**가 통과했습니다. 아래 명령은 시험용 서비스를 사용합니다.

```bash
NODERA_TEST_DATABASE_URL='service=nodera_test' python3 -m unittest discover -v
```

| 확인하려는 내용 | 검증 결과 |
| --- | --- |
| 13개 기능이 한 세계에서 이어지는가 | T18에서 사건 3,534건, 최종 9개체, 예약 전달 1회, 중복 0회 |
| 실행 도중 멈춰도 같은 결과가 나오는가 | SQLite 묶음 복구 후 사건 44,215건, PostgreSQL 묶음 복구 후 사건 4,414건이 각각 연속 실행과 일치 |
| 한 세계를 두 번 실행하면 어떻게 되는가 | 같은 폴더의 두 번째 실행과 PostgreSQL 중복 작성자 모두 거절 |
| 결과 일부가 누락되거나 섞이면 어떻게 되는가 | 실행 ID, 시드, 조건, 설정, 비용과 지표를 검사하고 오류 시 병합 중단 |
| 사용 안내의 행동을 실제로 재현할 수 있는가 | 13개 서비스의 JSON 행동 예시 21개를 승인된 T18 행동과 대조 |
| 규모를 늘리면 어떻게 되는가 | [초기 1,024개체 실험](scaling.md)과 [합성 결과 3만 건 병합](merging.md)을 따로 측정 |

### T18에서 따라간 사건

T18은 [정해진 행동과 일부 관측](../nodera/scenario.py)을 사용합니다. 모든 기능을 한 실행 ID에서 추적하기 위한 인수 시험입니다. AI가 자유롭게 행동을 고른 결과는 아래의 별도 실험에서 확인할 수 있습니다.

| 턴 | 확인한 사건 |
| --- | --- |
| 5 | 하늘의 A가 강의 B로 분기합니다. 분기 비용을 낸 뒤 A는 148점, B는 147점을 가집니다. |
| 105~106 | A가 관측을 담아 보낸 편지를 B가 한 번 엽니다. |
| 111~118 | B가 `00010111`을 받습니다. A는 실제 발송 기록 여덟 개로 작품을 등록합니다. |
| 114~117 | B가 114턴과 116턴에 틀린 예측을 합니다. 두 결과는 각각 다음 턴에 채점됩니다. |
| 119~124 | 두 실패와 반례의 사건 번호가 일치합니다. B는 과거 재생 결과를 미래 메모에 담습니다. C는 원작을 익혀 `11101000`으로 답합니다. |
| 125~127 | B는 기억을 정리하고 모델을 바꿉니다. 다음 세션에서 기호 2를 받자 예약이 한 번만 전달됩니다. |
| 131 | A와 B 모두 같은 기호를 다르게 해석했다는 결과를 받습니다. |

시작 예산은 8 × 300 = **2,400점**입니다. 사용한 46점을 빼면 **2,354점**이 남습니다. A 132점, B 128점, C 296점, D와 E 각각 299점, 나머지 네 개체 1,200점과 일치합니다. [T18 요약 JSON](../reports/t18-summary.json)에서 서비스별 비용을 확인할 수 있습니다.

<details>
<summary>요구사항 T01~T18과 테스트 코드 연결</summary>

| 시험 | 검증 내용 | 테스트 모듈 |
| --- | --- | --- |
| T01 | 분기 후 100턴의 대기와 편지 개봉 | [교류](../tests/test_social.py) |
| T02~T04 | 원본 발신 8건, 역순 답가, 청자별 학습과 문맥 검산 | [교류](../tests/test_social.py) |
| T05 | 요청 재시도, 충돌, 소유권과 복구 후 사건·잔액 | [실행기](../tests/test_engine.py) |
| T06~T07 | 무교류 500턴, 예산, 분기 상한, 기호와 외부 한도 | [실행기](../tests/test_engine.py) |
| T08~T10 | 기억 정리, 개인 실패 경고와 실제 반례 | [개인 도구](../tests/test_personal.py) |
| T11~T13 | 과거 재생, 모델 이전과 원복, 합성 연습 격리 | [개인 도구](../tests/test_personal.py) |
| T14 | 비공개 판단, 해석 불일치와 기한 종료 | [교류](../tests/test_social.py) |
| T15~T17 | 미검증 조건, 자기 계보 제외, 세션과 복구 후 단일 배달 | [개인 도구](../tests/test_personal.py) |
| T18 | 한 실행 ID에서 13개 서비스의 근거 사건과 비용 추적 | [실행기](../tests/test_engine.py) |

</details>

### 중단과 장애를 재현한 결과

- **묶음 일시 정지** · SQLite에서 여섯 세계 중 하나가 끝난 시점에 SIGTERM을 보냈습니다. 진행 중이던 두 세계의 체크포인트는 183턴과 0턴이었습니다. 두 작업에서 네 작업으로 동시 실행 수를 바꿔 재개했습니다. 먼저 끝난 요약 파일의 내용과 수정 시각이 그대로였고, 여섯 세계의 사건과 보고서가 연속 실행과 일치했습니다.
- **실행 관리자 강제 종료** · 단일 세계에서 510개 사건이 저장된 시점에 관리자만 SIGKILL로 종료했습니다. 작업 프로세스가 살아 있는 동안 중복 재개를 거절했습니다. 최종 턴이 저장된 뒤 `resume`으로 누락된 결과 파일을 만들었고, 사건 4,905건이 정상 실행과 일치했습니다.
- **PostgreSQL 복구** · 실행 역할로 두 세계가 6턴과 0턴에 있을 때 묶음을 정지했습니다. 세 조건 모두 40턴을 마친 뒤 같은 설정의 SQLite 결과와 대조했습니다. 중간에 SQL 오류를 발생시키는 별도 테스트에서는 해당 턴의 사건과 상태가 함께 원복됐습니다.
- **확장과 호환성** · 1,024개체가 같은 턴에 모두 분기하는 시험에서 다음 턴의 2,048개체와 예산 합계를 확인했습니다. 0.2.0에서 27턴까지 진행한 세계를 복구해 50턴까지 이어 갔을 때 기존 연속 실행의 사건 1,102건과 잔액이 일치했습니다.

[묶음과 중단 테스트](../tests/test_experiments.py) · [개체 수 테스트](../tests/test_population.py) · [PostgreSQL 테스트](../tests/test_postgres.py) · [문서 테스트](../tests/test_docs.py)

### 자유 선택 실험 재현하기

아래 실험은 초기 8개체, 최대 500턴으로 진행했습니다. PostgreSQL 연결을 준비하고, 이미 존재하는 출력 폴더가 있다면 새 이름을 쓰세요. `--jobs`는 장비의 여유에 맞게 줄일 수 있습니다.

```bash
python3 -m nodera experiment --store sqlite --seeds 20 --jobs 6 --out runs/reference

python3 -m nodera experiment --store postgres --seeds 20 --jobs 3 --shards 2 --shard 0 --out runs/pg-a &
worker_a=$!
python3 -m nodera experiment --store postgres --seeds 20 --jobs 3 --shards 2 --shard 1 --out runs/pg-b &
worker_b=$!
wait "$worker_a" && wait "$worker_b"
```

세 묶음 모두 `completed`가 되면 병합과 사건 대조를 실행하세요. 병합은 요약 파일의 일관성을 확인하고, [사건 검증기](verification.md)는 마지막 종료 사건까지 원본 기록을 한 줄씩 비교합니다.

```bash
python3 -m nodera merge runs/pg-a runs/pg-b --seeds 20 --out runs/pg-merged
python3 tools/verify_runs.py --reference runs/reference --seeds 20 runs/pg-a runs/pg-b
diff runs/reference/report.md runs/pg-merged/report.md
```

실행 ID와 자동 요청 ID 앞부분의 실행 ID를 확인해 맞춘 뒤 사건을 대조했습니다. 요약에서는 실행 ID와 경과 시간만 제외했습니다. 두 저장소에서 만든 최종 Markdown 보고서도 바이트 단위로 같았습니다.

60개 세계 모두 136~365턴 사이에 예산을 소진했습니다. 기본 조건에서 작품 284개가 등록됐고, 원작자가 답가를 들은 횟수는 63회였습니다. 같은 수신 일정에서 기호 값만 섞었을 때 적중 건수 차이는 **한 건**이었습니다. 이 실험만으로 공통의 의미가 생겼다고 결론 내리기는 어렵습니다.

[실험 보고서](../reports/reference/report.md) · [실행별 CSV](../reports/reference/comparison.csv) · [같은 시드의 차이](../reports/reference/deltas.csv) · [계산 방법](metrics.md)

#### 이전 버전의 기록

0.2.0의 PostgreSQL 17.6 시험에서는 125턴까지 저장한 T18을 복구한 뒤 SQLite 연속 실행과 사건 3,534건을 대조했습니다. 시드 1의 세 조건을 동시에 60턴씩 실행한 시험에서도 사건 6,930건과 잔액이 일치했습니다. 이번 버전의 대규모 시험은 별도 PostgreSQL 18.7 환경에서 진행했습니다.
