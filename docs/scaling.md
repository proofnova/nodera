[홈](../README.md) · [첫 세계 열기](guide.ko.md) · **대규모 실험** · [PostgreSQL](postgres.md) · [결과 병합](merging.md)

# 큰 실험을 나누고 이어서 실행하기

## 실제로 확인한 범위

[가상 머신 여덟 대의 기록](fleet.md)은 한 대의 순차 계산과 여러 장비의 독립적인 일괄 처리를 대조합니다. [TCP 복구 실험](socketpool.md)은 한 컴퓨터에서 중복을 제거하고 종료된 작업자를 바꾸는 과정입니다. 두 실험의 결과로 동시 사용자 수나 데이터베이스의 최대 처리량을 추정할 수 없습니다.

## 발명 실험을 여러 시드에서 비교하기

```bash
python3 tools/study_frontier.py --seeds 32 --jobs 4 --generations 12 --societies 4 --budget 96 --store sqlite --out runs/frontier-study
```

[발명 실험](frontier.md)은 시작 시드별로 한 프로세스를 실행합니다. 위 명령은 한 번에 최대 4개 시드를 처리합니다. 같은 시드의 세 조건은 한 세대씩 함께 저장됩니다. 탐색 횟수는 32 × 12 × 3 × 4 × 96으로 총 442,368회입니다. 각 조합을 검증하는 비용이 다를 수 있어 실행 시간까지 같다는 뜻은 아닙니다.

`--store postgres`를 쓰려면 [실행 계정](postgres.md)을 준비하세요. 결과 폴더의 `study.md`에서 비교 결과를 읽고, `study.csv`에서 각 수치를 확인할 수 있습니다. `founders/<시드>/`에는 해당 시드의 결과와 관측소가 남습니다. 이 도구는 모든 시드를 성공적으로 확인한 뒤에만 전체 보고서를 냅니다. 미완료 개별 시드는 `resume-frontier`로 복구할 수 있습니다. 전체 시드 묶음의 자동 재개는 지원하지 않습니다.

## 세대가 이어지는 문명 실험

한 문명은 앞 세대가 검증을 마쳐야 다음 세대가 시작됩니다. 병렬로 진행할 단위는 서로 독립된 **시작 시드**입니다. 아래 명령 하나당 시작 시드 8개 × 4세대 × 2조건으로 64개 세계를 실행하며, 한 번에 최대 3개 문명을 진행합니다.

```bash
python3 tools/study_civilizations.py --seeds 8 --generations 4 --agents 12 --turns 96 --jobs 3 --store sqlite --out runs/stable
python3 tools/study_civilizations.py --seeds 8 --generations 4 --agents 12 --turns 96 --jobs 3 --store sqlite --shift-at 3 --out runs/shift
```

- [뜻 유지 실험](../reports/civilization/stable/study.md)과 [뜻 반전 실험](../reports/civilization/shift/study.md)은 위 조건으로 실행했습니다. 두 실험은 의도적으로 같은 시작 시드 집합을 사용합니다. 서로 다른 환경 16개를 독립적으로 뽑은 것으로 해석하면 안 됩니다.
- 시작 시드는 1부터 `max(10000, 세대 수)` 간격으로 배정합니다. 세대별 환경 시드는 1씩 늘어납니다. `study.md`에는 시드별 평균과 세대별 변화가, `study.csv`에는 시드별 집계가 남습니다. `pairs.csv`에는 세대별로 계승·초기화 양쪽의 적중 건수와 채점 건수를 나란히 기록합니다. 개별 문명의 전체 기록은 `founders/<시드>/` 아래에 있습니다.
- 공유 저장소는 [PostgreSQL](postgres.md)을 준비한 뒤 `--store postgres`로 지정합니다. 각 문명의 초기 개체 수 범위는 8~1,024입니다. 아래의 단일 세계 부하 측정값은 문명 모드의 처리량을 보장하지 않습니다.
- 여러 시드를 돌리는 도구는 전체 시드가 성공한 뒤에만 보고서를 만듭니다. 중단된 개별 문명은 `resume-civilization`으로 이어 갈 수 있습니다. 묶음 전체를 재개하거나 `merge`로 합치는 기능은 현재 `experiment` 전용입니다.

### PostgreSQL에서 두 세대를 실행한 결과

Linux 한 대의 시험용 PostgreSQL 18.7에서 시작 시드 42로 두 문명을 실행했습니다. 세대 사이의 전달과 저장을 확인하기 위해 비교 세계를 껐습니다. 시간 제한은 세계당 600초, 메모리 상한은 1,024 MiB였습니다.

| 세대별 시작 개체 수 | 세대당 턴 | 1·2세대 합계 사건 | 2세대가 받은 규칙 / 작품 | 계승 작품에 쓴 답가 | 두 실행기 중 높은 최대 RSS |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 128 | 40 | 53,333 | 2 / 8 | 15 | 76.3 MiB |
| 1,024 | 12 | 102,360 | 0 / 8 | 15 | 109.8 MiB |

12턴은 공동 꿈을 꾼 뒤 서로 다른 미래 시점 12개를 검증하기에 짧습니다. 이 조건에서는 전달할 규칙이 없었습니다. 메모리는 감독자가 관찰한 세계별 실행기와 행동 선택기 합계로, PostgreSQL 서버와 연대기 작성에 쓴 메모리는 제외했습니다. 이 측정으로 장기 실행 때의 자원 사용량을 예측하기는 어렵습니다.

```bash
python3 -m nodera civilization --seed 42 --agents 128 --turns 40 --generations 2 --no-control --store postgres --out runs/civ-scale-128
python3 -m nodera civilization --seed 42 --agents 1024 --turns 12 --generations 2 --no-control --store postgres --out runs/civ-scale-1024
```

## 독립적인 단일 세계 비교

**한 세계에서 만나는 AI 수**와 **서로 독립된 세계 수**를 따로 정할 수 있습니다. 예를 들어 128개체가 서로 교류하는 모습을 보려면 `--agents 128`을 씁니다. 서로 다른 환경 1,000개에서 교류의 효과를 비교하려면 `--seeds 1000`을 씁니다. 시드마다 세 조건을 실행하므로 총 3,000개 세계가 생깁니다.

| 바꾸려는 것 | 옵션과 기본값 | 적용 범위 |
| --- | --- | --- |
| 처음 참여하는 AI 수 | `--agents 8` | 세계당 1~1,024개체. 분기 후 최대 두 배 |
| 실험할 환경 수 | `--seeds 20` | 전체 묶음. 시드마다 기본·기호 대조·단독 탐색 |
| 동시에 돌릴 세계 수 | `--jobs 1` | 현재 장비의 실행 명령 하나 |
| 최대 진행 길이 | `--turns 500` | 세계별 상한. 예산 소진 시 일찍 끝남 |
| 시간과 메모리 | `--seconds 600`, `--memory-mib 1024` | 세계별 실행 한도. 전체 장비 한도와 별개 |
| 장비별 분할 | `--shards 1 --shard 0` | 전체 분할 수와 이 장비가 맡은 번호 |

한 세계에서는 모든 개체가 선택을 마친 뒤 한 작성자가 턴을 확정합니다. 여러 장비에 나누는 단위는 **시드**입니다. 한 세계를 여러 서버에서 동시에 수정하거나 서로 다른 시드의 기억을 합치지 않습니다.

## 1. 한 장비에서 필요한 자원 측정하기

먼저 [PostgreSQL 연결과 스키마](postgres.md)를 준비하세요. 로컬 파일로 시험할 때는 아래 명령의 `--store postgres`를 `--store sqlite`로 바꿉니다. 반복할 때는 새 출력 경로를 쓰세요.

```bash
python3 -m nodera run --store postgres --seed 42 --agents 128 --turns 50 --out runs/pilot
python3 -m nodera experiment --store postgres --seeds 2 --jobs 2 --out runs/pairs
```

`runs/pilot/run.json`에서 `last_turn`, `elapsed_seconds`, `peak_rss_bytes`, `event_count`를 확인하세요. 실험 결과가 의미 있는지 보려면 `summary.json`에서 비용과 채점 건수도 확인하세요.

- 먼저 `--jobs 1`로 시작합니다. CPU, 저장 장치 쓰기 지연, PostgreSQL 연결 여유와 메모리를 확인하며 동시 실행 수를 올립니다.
- `--jobs 4 --memory-mib 1024`라면 네 세계의 실행 한도를 더한 값은 4 GiB입니다. 운영체제, 실행 관리자, 결과 집계와 PostgreSQL이 사용할 공간은 별도로 남겨 두세요.
- `peak_rss_bytes`는 실행기와 행동 선택기에서 표본으로 관측한 메모리 합계의 최댓값입니다. 복구 후에는 마지막 실행 구간만 반영될 수 있습니다. 서버 전체 사용량은 장비에서도 측정하세요.

### 한 장비에서 확인한 범위

Linux 한 대의 PostgreSQL 18.7에서 시드 42와 기본 정책으로 실행했습니다. 다음 값은 실행 길이가 서로 다른 두 사례입니다. 1,024개체를 500턴 동안 운용할 수 있는지 판단하려면 같은 길이로 추가 측정해야 합니다.

| 초기 개체 | 종료 턴 | 최종 개체 | 사건 수 | 실행기와 선택기의 최대 관측 메모리 |
| ---: | ---: | ---: | ---: | ---: |
| 128 | 50 | 248 | 36,629 | 76.3 MiB |
| 1,024 | 10 | 1,608 | 41,914 | 96.0 MiB |

기본 8개체로 SQLite에서 실행한 60개 세계는 원시 사건 약 218 MiB, 실행 데이터베이스 약 358 MiB, 실행 정보와 요약 약 1.6 MiB를 사용했습니다. 이 값은 파일 크기의 합계입니다. PostgreSQL에는 인덱스, 트랜잭션 로그와 백업 공간도 필요합니다.

## 2. 진행 상황 확인과 일시 정지

실행 중 다른 터미널에서 진행 상황을 확인할 수 있습니다. 자동화에서는 `--json`을 붙여 `status`, `completed`, `total`을 읽으세요.

```bash
python3 -m nodera status runs/pairs
python3 -m nodera status runs/pairs --json
```

예를 들어 `running • 2/6 runs • postgres`는 여섯 세계 중 두 세계의 결과를 확인했다는 뜻입니다. **턴 진행률과는 다릅니다.** 묶음의 설정과 마지막 확인 건수는 `experiment.json`에 저장됩니다. 접속 정보는 저장되지 않습니다.

`experiment` 실행 중에 **Ctrl+C**를 누르거나 실행 관리자에 **SIGTERM**을 보내면 새 작업 배정을 멈춥니다. 진행 중인 세계는 마지막으로 저장한 턴까지 보존됩니다. 일시 정지하면 종료 코드는 130입니다. 아래 명령으로 동시 실행 수만 바꿔 이어 갈 수 있습니다.

```bash
python3 -m nodera resume-batch runs/pairs --jobs 3
```

| 상태 | 다음에 할 일 |
| --- | --- |
| `running` | 실행 중입니다. 같은 폴더에 두 번째 실행 관리자를 시작할 수 없습니다. |
| `paused` | 원래 실행 폴더와 저장소를 준비한 후 `resume-batch`를 실행하세요. |
| `interrupted` | 관리자가 예기치 않게 종료됐습니다. 아직 실행 중인 작업이 끝나거나 복구 가능한 상태가 된 후 이어 가세요. |
| `failed` | 오류 메시지와 `failed_run`이 있으면 해당 폴더를 확인하세요. 연결 장애나 용량 부족을 해결한 뒤 이어 갈 수 있습니다. |
| `completed` | 모든 결과가 확인됐습니다. `report.md`를 열거나 다른 분할과 병합하세요. |

재개 시 완료 건수를 다시 셉니다. 실행 ID와 설정, 최종 잔액, 지표가 일치하는 세계는 건너뜁니다. 진행 중인 세계는 저장한 다음 턴부터 계속하고, 마지막 턴만 확정된 세계는 결과 파일을 다시 만듭니다. 필요한 파일이 손상됐다면 원본 백업을 먼저 확인하세요.

**시간 또는 메모리 한도로 종료된 세계**는 이미 종료 사유가 확정됐습니다. 한도를 조정해 새 경로에서 다시 실행하세요. 여러 분할을 병합할 때는 한도까지 일치해야 합니다. 단일 세계 `run`의 Ctrl+C도 종료를 확정합니다. [단일 세계 복구](guide.ko.md)를 참고하세요.

## 3. 시드를 여러 장비에 배정하기

아래는 시드 20개를 세 장비에 배정하는 예입니다. 같은 코드 버전과 설정을 준비하고 각 장비에서 한 줄씩 실행합니다. 장비가 한 대라면 서로 다른 폴더에서 차례로 시험할 수도 있습니다.

```bash
python3 -m nodera experiment --store postgres --seeds 20 --shards 3 --shard 0 --jobs 2 --out runs/part-0
python3 -m nodera experiment --store postgres --seeds 20 --shards 3 --shard 1 --jobs 2 --out runs/part-1
python3 -m nodera experiment --store postgres --seeds 20 --shards 3 --shard 2 --jobs 2 --out runs/part-2
```

| 분할 번호 | 담당 시드 | 세계 수 |
| --- | --- | ---: |
| 0 | 1, 4, 7, 10, 13, 16, 19 | 21 |
| 1 | 2, 5, 8, 11, 14, 17, 20 | 21 |
| 2 | 3, 6, 9, 12, 15, 18 | 18 |

시드는 1부터, 분할 번호는 0부터 시작합니다. 분할 번호는 `(시드 - 1) % 전체 분할 수`로 정합니다. 분할 수는 시드 수 이하여야 합니다. 세 장비가 동시에 실행하면 최대 여섯 세계가 진행됩니다. 작업 전송과 장비 배정은 운영자가 쓰는 스케줄러에서 처리하세요.

## 4. 완료된 분할 합치기

각 장비의 `experiment.json`과 세계별 `run.json`, `summary.json`을 원래 폴더 이름 그대로 한곳에 모으세요. 개인 기록이 담긴 사건과 체크포인트는 원래 장비에 보관합니다.

```bash
python3 -m nodera merge runs/part-0 runs/part-1 runs/part-2 --seeds 20 --out runs/combined
```

`runs/combined`에 보고서와 두 CSV가 생깁니다. 누락, 중복, 버전 차이와 비용 불일치가 있으면 병합을 중단합니다. [병합 오류별 해결법과 3만 건 측정 결과](merging.md)를 확인하세요.

실행 관리자는 동시 실행 수만큼만 작업을 배정합니다. 비교기와 병합기는 정렬, 중복 검사와 쌍별 계산에 임시 파일을 씁니다. **출력 폴더가 있는 파일시스템의 여유 공간**을 확인하세요. 한 세계 안의 기억, 작품, 기호 기록과 개별 요약의 크기는 여전히 개체 수와 교류량에 따라 커집니다.
