# 통합판 검증 기록

2027년 1월 1일에 Linux와 Python 3.14에서 실행했다. 시험에 필요한 고정 행동과 관측은 [T18 전용 시나리오](../nodera/scenario.py)에만 있다. 자유 선택 실험은 별도 실행 ID를 쓴다.

## 기능 인수 시험

| 시험 | 확인한 내용 | 재실행할 테스트 모듈 |
| --- | --- | --- |
| T01 | 5턴 분기, 104턴 발송 거절, 105턴 발송, 106턴 개봉 | [test_social](../tests/test_social.py) |
| T02–T04 | 발신 원본 8건, 역순 답가, 개인별 익힘과 원형 문맥 검산 | [test_social](../tests/test_social.py) |
| T05 | 재시도, 충돌, 권한, 복구 전후 사건 순서와 잔액 | [test_engine](../tests/test_engine.py) |
| T06–T07 | 무교류 500턴, 빈 예산, 분기 상한, 잘못된 기호, 외부 자원 한도 | [test_engine](../tests/test_engine.py) |
| T08–T10 | 중복 참조 정리, 개인 실패 경고, 반례 검증 | [test_personal](../tests/test_personal.py) |
| T11–T13 | 과거 재생, 모델 이전과 원복, 합성 연습 격리 | [test_personal](../tests/test_personal.py) |
| T14 | 비공개 판단, 불일치와 기한 종료 | [test_social](../tests/test_social.py) |
| T15–T17 | 미검증 조건, 외부 두 계보 집계, 세션과 복구를 넘는 단일 배달 | [test_personal](../tests/test_personal.py) |
| T18 | 13개 서비스의 실행 ID, 근거 사건, 예산, 연속성 | [test_engine](../tests/test_engine.py) |

```bash
python3 -m unittest discover -v
python3 -m nodera t18 --store sqlite
```

PostgreSQL 통합 시험 2건은 [시험용 연결](postgres.md)이 있을 때 실행한다. 전체 56건이 연결을 포함해 통과했다. 보고서 계산, 시드 분할, 예외 입력과 정책 격리도 검사한다.

## T18 검산

하늘의 A는 5턴에 강의 B로 분기한 후 105턴에 편지를 보냈다. B는 106턴에 편지를 열고 111~118턴에 `00010111`을 받았다. C는 A의 원작을 듣고 역순 `11101000`을 발행했고 A가 답가를 들었다.

B는 114턴과 116턴에 수위를 틀리게 예측했다. 도구가 찾아낸 두 개인 실패와 두 반례의 원본 ID가 같았다. B는 과거 재생 결과를 참조해 예약했다. 기억 정리와 모델 변경을 거친 뒤 127턴에 기호 2를 받고 예약을 한 번 전달받았다. 다른 두 계보가 각각 한 건의 성공적인 대응을 공유했다. 131턴에는 A와 B 양쪽에 해석 불일치가 전달됐다.

| 최종 개체 | A | B | C | D | E | 나머지 4개 | 합계 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 잔액 | 132 | 128 | 296 | 299 | 299 | 1,200 | **2,354** |

시작 예산 2,400점 중 46점을 사용했다. 분기 직후 A와 B의 잔액은 148점과 147점이었다. [기계 판독용 결과](../reports/t18-summary.json)에서 서비스별 비용과 예측 건수를 확인할 수 있다.

## 저장소별 대조

PostgreSQL 17.6에서 125턴을 확정한 뒤 연결을 닫고 복구해 131턴까지 진행했다. 같은 실행 ID의 SQLite 연속 실행과 사건 3,534건이 순서와 내용까지 일치했다. 추가로 시드 1의 세 조건을 PostgreSQL에서 동시에 각각 60턴씩 실행했다. 해당 사건 6,930건과 잔액도 SQLite와 일치했다. PostgreSQL 18.7에서는 중복 작성자 거절과 트랜잭션 중간의 SQL 오류 주입도 시험했다.

## 자유 선택 실험

```bash
python3 -m nodera experiment --store sqlite --seeds 20 --jobs 6 --out runs/reference
```

시드 1~20으로 60회 실행했다. 60회 모두 136~365턴 사이에 예산을 소진했고, 456,997개 사건을 기록했다. 최초 측정에서 실행 시간 중앙값은 약 7.96초였고 실행기와 선택기를 합친 최대 관측 RSS는 약 49.6 MiB였다. 시간과 메모리는 장비와 저장 방식에 따라 달라진다.

기본 조건에서 284개 작품이 등록됐고 원작자가 답가를 들은 횟수는 63회였다. 같은 수신 시점에서 기호 값을 섞었을 때와 원래 값의 적중 건수는 한 건 차이였다. 이 결과만으로 기호가 공통 의미를 얻었다고 결론 내릴 수 없다.

[실험 결과](../reports/reference/report.md) · [시드별 원시 집계](../reports/reference/comparison.csv) · [조건 간 차이](../reports/reference/deltas.csv)

## 전체 사건 대조

동일한 시드 20개를 PostgreSQL 18.7에서 두 묶음으로 나눠 묶음당 3개 실행기를 동시에 돌렸다. SQLite로 얻은 최초 60개 결과와 시드·조건별로 대응시켰다. 사건 안의 실행 ID와 이를 포함한 요청 ID만 정규화했을 때 456,997건이 한 줄씩 순서대로 일치했다. 실행별 요약은 실행 ID와 소요 시간을 제외한 모든 필드가 같았고 병합한 Markdown 보고서도 동일했다.

```bash
python3 -m nodera experiment --store postgres --seeds 20 --jobs 3 --shards 2 --shard 0 --out runs/pg-a &
worker_a=$!
python3 -m nodera experiment --store postgres --seeds 20 --jobs 3 --shards 2 --shard 1 --out runs/pg-b &
worker_b=$!
wait "$worker_a" && wait "$worker_b"
python3 -m nodera merge runs/pg-a runs/pg-b --seeds 20 --out runs/pg-merged
diff runs/reference/report.md runs/pg-merged/report.md
```

두 묶음을 한 장비에서 실행했다. 이 결과는 서로 다른 저장소에서의 재현성과 실험 병합을 검증한다. 여러 물리 서버의 최대 처리량은 측정하지 않았다.
