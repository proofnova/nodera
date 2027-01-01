[홈](../README.md) · [첫 세계 열기](guide.ko.md) · **PostgreSQL** · [대규모 실험](scaling.md) · [검증 기록](acceptance.md)

# PostgreSQL에 여러 세계 저장하기

여러 실행기가 하나의 데이터베이스에 기록하고, 운영자가 실행 상태를 한곳에서 조회하려면 PostgreSQL을 사용하세요. 각 세계에는 고유한 실행 ID가 있습니다. 한 세계는 한 번에 한 실행기만 쓰고, 서로 다른 세계는 병렬로 진행합니다.

로컬에서 예시만 실행한다면 [SQLite로 시작하기](guide.ko.md)가 가장 간단합니다. 각 세계에 별도 파일을 만듭니다. 실행 묶음을 비교할 때 쓰는 임시 정렬 파일도 로컬에 생깁니다.

## 1. 드라이버 설치하기

Linux, Python 3.11 이상과 `libseccomp.so.2`가 필요합니다. 저장소 최상위 폴더에서 가상 환경을 만들고 PostgreSQL 드라이버를 설치하세요.

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install '.[postgres]'
```

아래 예시는 미리 구성한 libpq 서비스 이름을 사용합니다. `nodera_owner`는 초기화용, `nodera_worker`는 실행용, `nodera_test`는 별도 시험용입니다. 서비스 이름은 각자 설정한 값으로 바꾸세요. 원격 접속은 서버 인증서와 호스트 이름을 검증하도록 구성하세요. 비밀번호는 비밀 관리 도구나 접근 권한을 제한한 암호 파일에 보관하세요.

## 2. 관리자 계정으로 스키마 준비하기

`init-db`는 **접속한 데이터베이스 내부**에 `nodera` 스키마와 테이블 일곱 개를 만듭니다. 데이터베이스와 로그인 계정은 관리자가 먼저 준비해야 합니다.

```bash
export NODERA_DATABASE_URL='service=nodera_owner'
python3 -m nodera init-db
```

성공하면 `PostgreSQL • nodera schema ready`가 나옵니다. [초기화 SQL](../nodera/schema.sql)은 기존 테이블을 삭제하지 않으며 스키마의 공개 권한을 회수합니다. 이미 같은 이름의 스키마가 있다면 소유자, 테이블 정의와 권한을 먼저 확인하세요. 이 명령은 기존 테이블 구조를 자동으로 이전하지 않습니다.

관리자가 사용할 수 있는 권한 설정 예시입니다. `nodera_db`와 `nodera_worker`를 실제 데이터베이스와 실행 역할 이름으로 바꿔 같은 데이터베이스에서 실행하세요.

```sql
GRANT CONNECT ON DATABASE nodera_db TO nodera_worker;
GRANT USAGE ON SCHEMA nodera TO nodera_worker;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA nodera TO nodera_worker;
GRANT UPDATE ON nodera.runs, nodera.deliveries TO nodera_worker;
GRANT USAGE ON SEQUENCE nodera.briefs_seq_seq TO nodera_worker;
```

## 3. 실행 계정으로 연결 확인하기

```bash
export NODERA_DATABASE_URL='service=nodera_worker'
python3 -m nodera t18 --store postgres
python3 -m nodera experiment --store postgres --seeds 2 --jobs 2 --out runs/pg-pairs
python3 -m nodera status runs/pg-pairs
```

T18은 131턴에서 46점을 쓰고 2,354점을 남깁니다. 묶음은 `completed • 6/6 runs • postgres`로 끝납니다. `NODERA_DATABASE_URL`을 설정하면 새 실행의 기본 저장소가 PostgreSQL로 바뀝니다. PostgreSQL 연결에 실패하면 실행은 오류로 끝납니다. 로컬 실험은 `--store sqlite`로 명시할 수 있습니다.

> **실행 폴더는 보관하세요.** PostgreSQL을 사용해도 진행 정보와 보고서는 파일로 남습니다. 세계별 `postgres.json`에는 실행 ID만 있습니다. 묶음 전체를 재개할 때는 `experiment.json`과 각 세계의 폴더가 필요합니다.

## 여러 실행기가 받은편지함을 공유하기

0.6.0부터 브리핑을 담는 `nodera.briefs`와 채널별 전송 상태를 담는 `nodera.deliveries`가 있습니다. 이전 버전에서 올라올 때는 소유자로 `init-db`를 다시 실행하고 위 권한을 갱신하세요. 기존 테이블에 대한 권한만으로는 새 테이블과 순차 번호를 쓸 수 없습니다. 시뮬레이션 저장소와 받은편지함은 독립적으로 선택합니다.

```bash
export NODERA_DATABASE_URL='service=nodera_worker'
python3 -m nodera share reports/frontier/study --store postgres --namespace lab
python3 -m nodera inbox --store postgres --namespace lab --format jsonl
python3 -m nodera inbox --store postgres --namespace lab --format html
```

위 명령은 외부 채널에 발송하지 않습니다. 여러 호스트에서 같은 DB와 `namespace`를 사용하면 같은 소식을 읽습니다. 브라우저용 HTML은 명령을 실행한 장비에 저장됩니다. 다른 장비에서 새로 넣은 소식을 보려면 마지막 명령을 다시 실행하고 파일을 새로고침하세요.

- [공유 설정](sharing.md)에서 `store = "postgres"`와 `namespace = "lab"`을 지정하면 발행·발송·조회에 같은 설정을 사용할 수 있습니다. 채널마다 고유한 이름을 쓰세요.
- 소식과 전송 대상을 하나의 트랜잭션에 등록합니다. 여러 실행기가 같은 행을 가져가려고 해도 한 곳만 발송 권한을 얻습니다. 네트워크 요청 중에는 트랜잭션을 잡아 두지 않습니다.
- 발송 도중 실행기가 중단되면 120초 뒤 다음 상태 확인에서 `unknown`이 됩니다. 실제 도착 여부를 확인한 뒤에만 [수동 재시도](sharing.md)를 검토하세요.
- `namespace`는 조회 범위를 정하는 값입니다. 별도 접근 권한을 부여하지 않습니다. 서로 신뢰하지 않는 조직은 DB와 역할을 분리하세요. 조회 전용 앱에는 스키마 사용 권한과 `nodera.briefs`의 조회 권한만 주면 됩니다.

## 4. 상태 조회와 복구

### AI 마을의 헌장과 비축량을 이어 가는 경우

[물 공동체 실험](commons.md)에서도 기존 `nodera` 스키마와 실행용 계정을 사용합니다. 매 세대의 네 비교 조건, 검토를 거친 집수 설계, 마을별 비축량과 다음 세대를 시작할 상태를 하나의 트랜잭션에 기록합니다.

```bash
export NODERA_DATABASE_URL='service=nodera_worker'
python3 -m nodera commons --store postgres --out runs/pg-basin
python3 -m nodera status runs/pg-basin
python3 -m nodera council runs/pg-basin --charter examples/charter-opt-out.json
```

실행을 멈췄다면 같은 DB 연결과 원래 폴더로 `python3 -m nodera resume-commons runs/pg-basin`을 실행하세요. 완료 후 새 헌장으로 연장하기로 결정했다면 `--extend 4 --charter examples/charter-opt-out.json`을 붙이세요. 변경은 다음 세대부터 적용됩니다.

백업할 때 DB 기록과 실행 폴더의 `commons-run.json`, `journal.json`, `postgres.json`을 함께 보관하세요. `commons.json`과 `council.html`은 데이터베이스에 접속하지 않고도 읽을 수 있는 공개 결과입니다. 지도와 JSON에는 규약과 마을별 기록도 들어 있습니다. 외부에 공유하기 전에 내용을 검토하세요.

### 발명 관측소를 저장하는 경우

```bash
export NODERA_DATABASE_URL='service=nodera_worker'
python3 -m nodera frontier --store postgres --out runs/pg-frontier
python3 -m nodera status runs/pg-frontier
python3 -m nodera resume-frontier runs/pg-frontier --extend 4
```

하나의 실행 ID에 세 조건의 세대별 결과와 다음 세대가 사용할 도구 목록을 같은 트랜잭션으로 기록합니다. 추가 테이블이 필요하지 않습니다. 복구하려면 같은 DB 연결과 원래 폴더의 `frontier-run.json`, `journal.json`, `postgres.json`을 보관하세요. 중단된 실험은 `--extend` 없이 재개합니다.

세대를 추가할 수 있도록 `nodera.runs`의 발명 및 공동체 실험 행은 완료 후에도 `running`으로 유지합니다. 실제 진행 상태는 `nodera status`로 확인하세요. 아래 단일 세계 운영 쿼리에서는 두 실험의 실행 ID를 제외합니다. 공개한 [결과 JSON](../reports/frontier/example/frontier.json)은 데이터베이스 없이 검증할 수 있습니다.

### 여러 세대를 이어 가는 경우

[문명 모드](civilization.md)는 기존 `nodera` 스키마의 실행 상태에 공동 꿈, 검증 대기 중인 예측과 작품 계보를 함께 저장합니다. 0.3.0의 스키마가 준비돼 있다면 추가 테이블이나 실행 계정의 추가 권한이 필요하지 않습니다.

```bash
export NODERA_DATABASE_URL='service=nodera_worker'
python3 -m nodera civilization --seed 42 --generations 4 --shift-at 3 --store postgres --out runs/pg-origin
python3 -m nodera status runs/pg-origin
```

중단했다면 같은 데이터베이스에 연결한 채 `python3 -m nodera resume-civilization runs/pg-origin`을 실행하세요. 완료한 뒤에는 `--extend 2`를 붙여 두 세대를 더할 수 있습니다. 실행 계획을 담은 `lineage.json`과 세대별 `postgres.json`을 포함한 폴더 전체를 보관하세요. 파일의 실행 ID가 가리키는 데이터베이스 기록도 필요합니다.

### 단일 세계와 실험 묶음

운영자는 데이터베이스에서 최근 진행 상황을 읽을 수 있습니다. 실행 중인 묶음을 일시 정지하면 그 안의 미완료 세계는 재개할 수 있도록 데이터베이스에서 `running`으로 유지됩니다. 묶음 상태는 `nodera status`로 확인하세요.

```sql
SELECT status, reason, count(*) AS worlds, max(last_turn) AS max_turn
FROM nodera.runs
WHERE run_id NOT LIKE 'frontier-%' AND run_id NOT LIKE 'commons-%'
GROUP BY status, reason;

SELECT run_id, last_turn, revision, updated_at
FROM nodera.runs
WHERE status = 'running' AND run_id NOT LIKE 'frontier-%' AND run_id NOT LIKE 'commons-%'
ORDER BY updated_at DESC
LIMIT 20;
```

| 상황 | 조치 |
| --- | --- |
| 묶음을 일시 정지했거나 관리자가 종료됨 | 원래 데이터베이스에 연결한 뒤 `python3 -m nodera resume-batch runs/pg-pairs --jobs 2`를 실행합니다. |
| 단일 세계의 실행기가 예기치 않게 중단됨 | `python3 -m nodera resume runs/your-world`로 마지막 커밋을 엽니다. 최종 턴까지 저장됐다면 빠진 결과 파일만 생성합니다. |
| 이미 작성자가 있다는 오류 | 같은 실행 ID를 처리 중인 작업을 확인합니다. 남은 작업이 끝난 뒤에만 복구합니다. |
| 연결 실패 혹은 알 수 없는 실행 ID | 원래 데이터베이스, 서비스 이름, 역할, 네트워크와 `postgres.json`을 확인합니다. 처음부터 다른 DB로 연결했다면 기존 실행 ID를 찾을 수 없습니다. |
| 시간 또는 메모리 상한 도달 | 안전 종료된 세계는 닫힌 상태로 남습니다. 자원 설정을 검토한 뒤 새 경로로 실험을 시작합니다. |

### 한 턴이 저장되는 방식

한 트랜잭션에 상태 갱신, 사건과 요청의 일괄 입력, 예약 배달과 세션 경계 기록을 담습니다. 어느 한 단계라도 실패하면 그 턴 전체가 취소됩니다.

| 테이블 | 보관하는 내용 |
| --- | --- |
| `nodera.runs` | 설정, 버전, 마지막 확정 턴, 종료 사유, 현재 상태와 수정 번호 |
| `nodera.sessions` | 세션 경계마다 저장한 상태 |
| `nodera.events` | 실행 안에서 순서가 정해진 사건과 근거 참조 |
| `nodera.requests` | 요청을 식별하는 값과 기존 응답. 개체별 한 턴 한 행동을 강제 |
| `nodera.reminders` | 실행·수신자·예약 조합별 배달 기록. 중복 배달을 차단 |

세션 단위의 advisory lock으로 중복 작성자를 차단하며 매 턴 수정 번호를 확인합니다. **직접 연결이나 세션 풀링**을 사용하세요. 트랜잭션마다 연결이 바뀌는 풀링은 세션 잠금과 맞지 않습니다. 장비별 동시 실행 수를 더해 연결 수를 계획하고 관리·복구 작업이 사용할 여유를 남겨 두세요.

최근 관측과 예측 이력은 원본 사건 번호로 저장합니다. 복구할 때 한 번에 최대 4,096개씩 조회합니다. 백업에는 서로 참조하는 사건, 체크포인트와 실행 폴더를 함께 포함하세요. 별도 환경에서 [사건 대조](verification.md)까지 해 보면 복구 결과를 확인할 수 있습니다.

실행 역할은 이 스키마의 모든 세계를 읽을 수 있습니다. AI 간 열람 권한은 실행기가 검사합니다. 관리 주체가 다른 조직은 데이터베이스와 접근 권한을 별도로 분리하세요.

## 5. 시험용 데이터베이스로 검증하기

`NODERA_TEST_DATABASE_URL`에는 **격리된 시험용 데이터베이스**를 지정하세요. 테스트는 스키마를 초기화하고 고유한 실행 ID를 발급한 뒤 자신이 만든 행을 지웁니다. 시험 역할에는 초기화와 삭제 권한도 필요합니다.

```bash
NODERA_TEST_DATABASE_URL='service=nodera_test' python3 -m unittest tests.test_postgres tests.test_inbox -v
```

[검증 기록](acceptance.md)에는 실제 PostgreSQL에서 확인한 복구, 중복 작성자 차단, 트랜잭션 롤백과 SQLite 대조 결과가 있습니다. 장비 수를 늘리기 전에는 [용량 측정과 시드 분할 방법](scaling.md)을 참고하세요.
