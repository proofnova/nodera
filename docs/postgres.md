# PostgreSQL로 여러 세계 운영하기

여러 실행기가 한 데이터베이스에 기록할 때는 PostgreSQL을 사용한다. SQLite는 파일 하나에 동시에 한 작성자만 허용하므로 로컬 시험에서는 섬별로 파일을 분리한다. [SQLite의 사용 범위](https://www.sqlite.org/whentouse.html)와 [PostgreSQL의 동시성 제어](https://www.postgresql.org/docs/current/mvcc-intro.html)를 참고할 수 있다.

## 설치

Linux, Python 3.11 이상, `libseccomp.so.2`가 필요하다. 프로젝트 루트에서 가상 환경을 만들고 PostgreSQL 드라이버를 설치한다.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[postgres]'
```

관리자가 전용 데이터베이스를 준비한다. 접속 정보는 런타임의 비밀 관리 기능이나 libpq 서비스 파일에서 가져온다. 아래 예시는 접속 정보를 미리 구성한 libpq 서비스 이름을 사용한다. 원격 연결은 인증서와 호스트 이름을 검증하도록 설정한다.

```bash
export NODERA_DATABASE_URL='service=nodera_owner'
python -m nodera init-db
```

초기화 명령은 현재 연결한 데이터베이스에 [스키마](../nodera/schema.sql)를 만든다. 기존 테이블이나 데이터를 삭제하지 않는다. 이미 같은 이름의 테이블을 운영한다면 초기화 전에 정의와 버전을 확인한다.

## 권한과 실행

실행기에는 전용 로그인 역할을 할당한다. 다음은 관리자가 이미 만들어 둔 역할 `nodera_worker`와 데이터베이스 `nodera_db`를 쓰는 예시다.

```sql
GRANT CONNECT ON DATABASE nodera_db TO nodera_worker;
GRANT USAGE ON SCHEMA nodera TO nodera_worker;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA nodera TO nodera_worker;
GRANT UPDATE ON nodera.runs TO nodera_worker;
```

```bash
export NODERA_DATABASE_URL='service=nodera_worker'
python -m nodera t18 --store postgres
python -m nodera experiment --seeds 20 --jobs 4 --store postgres
```

`NODERA_DATABASE_URL`이 있으면 CLI가 PostgreSQL을 선택한다. `--store postgres`로 지정한 경우 연결에 실패하면 오류로 종료한다. 실험 데이터가 의도와 다른 곳에 생기지 않도록 접속 실패 시 SQLite로 자동 전환하지 않는다. 장비별 분할은 [실험 분산 안내](scaling.md)를 따른다.

## 동시성, 복구와 보관

한 세계의 작성자는 한 번에 하나다. PostgreSQL 세션의 advisory lock으로 중복 실행기를 차단하고, 매 턴 직전 버전을 확인해 오래된 상태의 쓰기를 거절한다. 실행 ID가 다른 세계는 병렬로 쓸 수 있다. 실행별 연결이 유지되어야 하므로 직접 연결이나 세션 풀링을 사용한다.

| 테이블 | 역할 |
| --- | --- |
| `nodera.runs` | 실행 설정과 엔진 버전, 마지막 완료 턴과 상태, 압축 체크포인트 |
| `nodera.sessions` | 세션 경계의 보존용 스냅샷 |
| `nodera.events` | 실행 안에서 순서가 정해진 사건과 원본 참조 |
| `nodera.requests` | 요청 지문과 기존 응답, 개체별 한 턴 한 행동 제약 |
| `nodera.reminders` | 실행·수신자·예약 조합의 유일성 보장 |

한 턴의 사건과 요청은 COPY로 묶고 상태 갱신, 배달 유일성 검사와 함께 커밋한다. 최근 기억과 예측 이력은 원본 사건 ID로 저장하고 복구할 때 일괄 조회한다. 체크포인트는 JSON과 압축 데이터로만 구성한다. 실행별 폴더의 `postgres.json`에는 실행 ID만 있다. 복구할 때 이 파일과 같은 데이터베이스에 대한 접근이 필요하다.

```bash
python -m nodera resume runs/your-interrupted-run
```

```sql
SELECT status, reason, count(*) AS worlds, max(last_turn) AS max_turn
FROM nodera.runs GROUP BY status, reason;

SELECT run_id, count(*) AS events, max(turn) AS last_event_turn
FROM nodera.events GROUP BY run_id ORDER BY run_id;
```

운영자는 원시 사건과 체크포인트에 접근할 수 있다. 개체 간 열람 제한은 엔진에서 적용한다. 이 구조는 한 운영 주체를 가정한다. 신뢰 경계가 다른 조직은 별도 데이터베이스나 별도 권한 구성이 필요하다. 장기 보관 시 복구에 참조되는 사건과 체크포인트를 한 단위로 백업한다.

## 독립 통합 시험

별도 시험 데이터베이스에만 `NODERA_TEST_DATABASE_URL`을 설정한다. 테스트는 임의 실행 ID를 발급하고 종료하면서 자기가 만든 행만 제거한다. 이때 스키마 초기화와 시험 데이터 삭제 권한이 필요하다.

```bash
NODERA_TEST_DATABASE_URL='service=nodera_test' python -m unittest tests.test_postgres -v
```

PostgreSQL 17.6에서 T18과 3개 조건 동시 실행을 확인했고, 18.7에서 복구와 중복 작성자 차단, 트랜잭션 롤백을 시험했다. 대규모 동시 접속의 처리량과 장애 조치 시간은 배포 환경에서 별도로 측정해야 한다.
