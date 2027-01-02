[분산 실험 탐색기 내려받기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/sustained/explorer.html) · [첫 계획](fleet-protocol.md) · [후속 계획](sustained-protocol.md) · [TCP 장애 복구](socketpool.md) · [운영 안내](scaling.md)

# 가상 머신 여덟 대에서 노데라를 나눠 실행하기

**후속 실험에서는 24,576개 세계를 세 번씩 계산하는 데 한 대로 395.75초, 여덟 대로 52.22초가 걸렸습니다.** 같은 출발 조건을 가진 세계에서 발견한 풀이 목록이 실행할 때마다 일치했습니다. 준비와 종료까지 포함하면 한 대는 403초, 여덟 대는 59초였습니다.

이 방법은 여러 출발 조건에서 협력 규칙을 비교할 때 유용합니다. 예를 들어 서로 다른 모자이크 세계 24,576개를 만들고, 각 세계 안에서 네 공동체가 공개된 예시를 보고 새 조합을 제안합니다. 한 세계의 시행착오는 다른 세계에서 정답을 찾는 데 쓸 수 없습니다. 그래서 세계별로 계산을 나눠 맡길 수 있습니다.

[![첫 실험과 후속 실험을 비교하는 한국어 화면](../assets/fleet.png)](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/sustained/explorer.html)

## 같은 결과를 동시에 만들었을까?

[GitHub 호스팅 실행 환경](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners)에서 Ubuntu 24.04 가상 머신 여덟 대와 대조용 한 대를 사용했습니다. 각 장비에서 한 프로세스로 계산했습니다. 물리 서버의 위치와 장비별 성능은 통제하지 못했습니다.

| 기준 | [첫 실험](https://github.com/proofnova/nodera/actions/runs/53233399815) | [후속 실험](https://github.com/proofnova/nodera/actions/runs/53233708212) |
| --- | ---: | ---: |
| 서로 다른 세계 | 2,048 | 24,576 |
| 반복과 대조군 포함 실행 수 | 12,288 | 147,456 |
| 한 대에서 순서대로 계산한 시간 합계 | 25.43초 | 395.75초 |
| 여덟 대의 첫 계산 시작부터 마지막 종료까지 | 9.58초 | 52.22초 |
| 처리 속도 배율 | 2.65배 | 7.58배 |
| 준비·종료 포함 한 대 / 여덟 대 | 34초 / 17초 | 403초 / 59초 |
| 첫 계산을 시작한 시각의 최대 차이 | 6.89초 | 7.39초 |
| 동시에 계산한 최대 대수 | 6대 | 8대 |
| 여덟 대 모두 계산한 시간의 합 | 0초 | 22.98초 |
| 사전 기준 | 미달 | 충족 |

첫 실험은 여러 대가 더 빨리 끝냈어도 여덟 대가 한꺼번에 계산한 구간이 없었습니다. 그래서 [첫 실행 기록](../reports/fleet/receipts.json)을 남기고, **새로운 세계에서 작업량을 열두 배로 늘리는 계획**을 먼저 공개했습니다. 어느 실험에도 시작을 맞추려고 대기하는 코드를 넣지 않았습니다.

### 세 번의 작업을 따로 보면

| 후속 실험 | 한 대 계산 합계 | 여덟 대 경과 시간 | 배율 |
| --- | ---: | ---: | ---: |
| 1회차 | 132.02초 | 19.08초 | 6.92배 |
| 2회차 | 131.89초 | 25.46초 | 5.18배 |
| 3회차 | 131.84초 | 31.97초 | 4.12배 |

각 머신은 다른 머신을 기다리지 않고 다음 회차로 넘어갑니다. 그래서 먼저 시작한 머신의 2회차와 늦게 시작한 머신의 1회차가 겹칩니다. 회차별 경과 시간을 더하면 겹친 시간을 반복해서 세게 됩니다. 주 판정은 세 회차를 통틀어 처음부터 끝까지 한 번만 잽니다. **3회차만 보면 동시 계산은 최대 일곱 대였습니다.** 전체 22.98초는 회차 사이에 계산이 없던 틈을 빼고 여덟 대에서 작업 구간이 겹친 시간입니다.

## 결과를 바꿀 수 없도록 대조하기

[MapReduce 연구](https://research.google/pubs/mapreduce-simplified-data-processing-on-large-clusters/)처럼 독립적인 입력을 분할하고 결과를 모으는 방식을 적용했습니다. 노데라에는 각 묶음의 출처와 풀이 목록을 대조하는 절차가 있습니다.

1. 0~7번 작업자에게 같은 크기의 묶음을 한 개씩 배정합니다. 다음 회차에는 묶음 번호를 한 칸씩 옮깁니다. 대조용 한 대는 매번 전부 풉니다.
2. 후속 실험 한 회차에는 25,026,057개 조합을 시도했습니다. 24,576개 세계 모두 검증된 풀이 32개 이상에 도달했습니다. 세계별 출발 조건, 시도 수, 풀이 수, 다른 공동체의 발견을 쓴 횟수와 풀이 목록의 해시를 정해진 순서로 모아 묶음별 해시를 만듭니다.
3. [작업별 기록 48건](../reports/sustained/receipts.json)을 [공개 작업 상태](../reports/sustained/jobs.json)와 대조합니다. 장비 수, 실행 회차, 시각, 중복·누락 여부와 [독립 계산 결과](../reports/sustained/reference.json)를 검산합니다. 한 건이라도 달라지면 판정을 중단합니다.
4. [첫 판정](../reports/fleet/summary.json)과 [후속 판정](../reports/sustained/summary.json)에 등재한 시간을 다시 계산합니다. 한 머신의 계산 시간은 단조 시계로, 여러 머신의 겹침은 각 머신이 기록한 UTC 시각으로 측정했습니다. 시계 간 오차를 따로 측정하지 않았습니다. 초 단위인 전체 작업 시각은 호스팅 서비스에서 가져왔습니다.

## 재현하기

Python 3.11 이상에서 아래 첫 두 명령은 수집된 기록을 오프라인으로 검산합니다. 세 번째 명령에 `--replay`를 주면 실제로 서로 다른 세계를 전부 한 번씩 다시 풉니다. 공개 실행에는 Python 3.14를 사용했습니다. 독립 검산은 원래의 그림 계산법을 사용하며 속도 측정에서 제외합니다.

```bash
python3 tools/study_fleet.py --check reports/fleet
python3 tools/study_fleet.py --check reports/sustained
python3 tools/study_fleet.py --check reports/sustained --replay --jobs 4
python3 tools/build_fleet_view.py --check reports/sustained/explorer.html
```

각 장비에서 직접 실행하려면 같은 버전의 코드를 준비하고 아래 `ROLE`에 그 장비의 번호를 넣습니다. 작업자는 0~7번, 순차 대조는 -1번입니다. 표준 출력을 서로 다른 파일로 저장해 한 디렉터리에 모으세요. 짧은 첫 실험을 재현하려면 `--sustained`를 빼고 확인할 폴더도 `reports/fleet`으로 바꿉니다.

```bash
ROLE=0
python3 -m nodera.fleet --role "$ROLE" --sustained > "role-${ROLE}.log"
```

```bash
python3 tools/study_fleet.py --check reports/sustained --logs runs/fleet-logs
```

마지막 명령은 `role--1.log`와 `role-0.log`부터 `role-7.log`까지 읽습니다. 새 파일에서는 결과의 일치 여부만 확인하며, 출력의 시간과 동시 실행 수는 공개 실행의 값입니다.

## 적용 범위

같은 세계를 동시에 수정하거나 서버끼리 매 순간 지식을 동기화하는 구조는 시험하지 않았습니다. 계산 후 작업별 기록을 모았습니다. 실시간 사용자 처리량, 지리적으로 떨어진 서버 간 지연, 데이터베이스 장애 조치와 장시간 운영 성능은 별도로 확인해야 합니다. [응답 유실과 작업자 교체](socketpool.md)는 한 컴퓨터에서 따로 시험했습니다.
