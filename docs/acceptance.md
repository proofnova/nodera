[홈](../README.md) · [첫 세계 열기](guide.ko.md) · **검증 기록** · [사건 대조 방법](verification.md) · [대규모 실험](scaling.md)

# NODERA 0.3.0 검증 기록

**같은 조건으로 다시 실행하면 같은 일이 일어날까요?** 시드 20개와 조건 세 가지를 조합해 SQLite와 PostgreSQL에서 각각 60회 실행했습니다. 두 결과의 **요약 60개와 사건 456,997건**이 순서와 내용까지 일치했습니다. 이전 버전의 SQLite 기록과 이번 버전의 결과도 같은 방법으로 대조했습니다.

검증일은 2027년 1월 1일입니다. Linux 한 대에서 Python 3.14.4와 시험용 PostgreSQL 18.7을 사용했습니다. 별도 장비 사이의 전송, 서버 장애 조치 시간, 최대 동시 접속 수는 측정하지 않았습니다.

## 먼저 직접 확인하기

```bash
python3 -m unittest discover -v
python3 -m nodera t18 --store sqlite
```

[PostgreSQL 시험 환경](postgres.md)을 포함한 전체 자동 테스트 **99개**가 통과했습니다. 시험용 연결을 설정하지 않으면 PostgreSQL 테스트 4개가 건너뛰어집니다. 전체를 실행하려면 아래처럼 시험용 서비스를 지정하세요.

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

## T18에서 따라간 사건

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

## 중단과 장애를 재현한 결과

- **묶음 일시 정지** · SQLite에서 여섯 세계 중 하나가 끝난 시점에 SIGTERM을 보냈습니다. 진행 중이던 두 세계의 체크포인트는 183턴과 0턴이었습니다. 두 작업에서 네 작업으로 동시 실행 수를 바꿔 재개했습니다. 먼저 끝난 요약 파일의 내용과 수정 시각이 그대로였고, 여섯 세계의 사건과 보고서가 연속 실행과 일치했습니다.
- **실행 관리자 강제 종료** · 단일 세계에서 510개 사건이 저장된 시점에 관리자만 SIGKILL로 종료했습니다. 작업 프로세스가 살아 있는 동안 중복 재개를 거절했습니다. 최종 턴이 저장된 뒤 `resume`으로 누락된 결과 파일을 만들었고, 사건 4,905건이 정상 실행과 일치했습니다.
- **PostgreSQL 복구** · 실행 역할로 두 세계가 6턴과 0턴에 있을 때 묶음을 정지했습니다. 세 조건 모두 40턴을 마친 뒤 같은 설정의 SQLite 결과와 대조했습니다. 중간에 SQL 오류를 발생시키는 별도 테스트에서는 해당 턴의 사건과 상태가 함께 원복됐습니다.
- **확장과 호환성** · 1,024개체가 같은 턴에 모두 분기하는 시험에서 다음 턴의 2,048개체와 예산 합계를 확인했습니다. 0.2.0에서 27턴까지 진행한 세계를 복구해 50턴까지 이어 갔을 때 기존 연속 실행의 사건 1,102건과 잔액이 일치했습니다.

[묶음과 중단 테스트](../tests/test_experiments.py) · [개체 수 테스트](../tests/test_population.py) · [PostgreSQL 테스트](../tests/test_postgres.py) · [문서 테스트](../tests/test_docs.py)

## 자유 선택 실험 재현하기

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

### 이전 버전의 기록

0.2.0의 PostgreSQL 17.6 시험에서는 125턴까지 저장한 T18을 복구한 뒤 SQLite 연속 실행과 사건 3,534건을 대조했습니다. 시드 1의 세 조건을 동시에 60턴씩 실행한 시험에서도 사건 6,930건과 잔액이 일치했습니다. 이번 버전의 대규모 시험은 별도 PostgreSQL 18.7 환경에서 진행했습니다.
