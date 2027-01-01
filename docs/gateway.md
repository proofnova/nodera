[홈](../README.md) · [사용 안내](guide.ko.md) · [발명 실험](frontier.md) · [PostgreSQL](postgres.md)

# 다른 앱에서 NODERA 브리핑 읽기

AI 비서에게 최근 실험을 요약해 달라고 하려면 **MCP**를, 내 컴퓨터에서 실행하는 대시보드나 피드 리더를 연결하려면 **HTTP**를 쓰세요. 두 방식 모두 같은 수신함에서 브리핑을 읽습니다. 채널 설정이나 발송 내역을 조회하거나, 파일 경로를 지정해 원본을 열거나, 메시지를 보내는 기능은 없습니다.

## 예제 브리핑 하나 넣기

저장소 최상위 폴더에서 다음 두 명령을 실행합니다. [예제 실험](../reports/frontier/example/frontier.json)을 한국어로 풀어서 로컬 SQLite 수신함에 저장한 뒤 최근 항목을 확인합니다. 외부로 발송하지 않습니다.

```bash
python3 -m nodera share reports/frontier/example --inbox runs/inbox
python3 -m nodera inbox --inbox runs/inbox --limit 1
```

같은 내용을 같은 언어로 다시 넣어도 한 건으로 남습니다. 영어 브리핑이 필요하면 첫 번째 명령에 `--lang en`을 붙이세요. 수신함을 구분할 때는 저장할 때와 읽을 때 같은 `--namespace`를 지정합니다. [PostgreSQL](postgres.md)을 쓰는 경우에는 같은 데이터베이스에 연결하고 두 명령과 서버에 `--store postgres`를 지정하세요.

## AI 비서에 MCP 연결하기

`mcp`는 클라이언트가 직접 시작하는 표준 입출력 서버입니다. HTTP 서버나 API 토큰이 필요 없습니다. 터미널에서 직접 실행하면 연결 요청이 올 때까지 조용히 기다립니다.

```bash
python3 -m nodera mcp --inbox runs/inbox
```

아래는 [로컬 MCP 서버 설정](https://modelcontextprotocol.io/docs/develop/connect-local-servers)에서 `mcpServers` 형식을 사용하는 앱의 예입니다. 설치한 Python으로 어디서든 `python3 -m nodera --help`가 실행되는지 확인한 뒤, `command`와 수신함 경로를 각자 컴퓨터의 **절대 경로**로 바꾸세요. 저장소에서만 모듈을 찾을 수 있다면 가상환경에서 `python3 -m pip install -e .`로 설치할 수 있습니다.

```json
{
  "mcpServers": {
    "nodera": {
      "command": "/absolute/path/to/venv/bin/python3",
      "args": ["-m", "nodera", "mcp", "--inbox", "/absolute/path/to/runs/inbox", "--store", "sqlite"]
    }
  }
}
```

앱을 다시 시작하고 “NODERA의 최근 브리핑 두 건을 보여 줘. 가장 최근 실험에서 어떤 근거로 결론을 내렸는지, 해석할 때 주의할 점은 무엇인지 알려 줘”라고 요청해 보세요. 앱이 브리핑을 외부 모델에 보낼 수 있으므로 연결 전에 앱의 데이터 처리 설정을 확인하세요.

- `list_studies`에 `{}`를 넘기면 [공개 연구 열일곱 건](../nodera/findings.json)의 사전 기준 충족 여부, 관찰 결과, 한계와 후속 질문을 받습니다. `follows`로 선행 연구를, `source_ids`로 연구 도서관과의 연결을 찾을 수 있습니다. 출처 URL과 해시는 공개본 대조에 씁니다. 이 명령 자체는 네트워크를 사용하지 않습니다.
- `search_research`에 `{"query":"water"}`를 넘기면 [연구 도서관](research.md)의 기본 자료를 원제, 한국어 설명, 태그로 검색합니다.
- `connect_research`에 `{"id":"usgs-streamflow"}`를 넘기면 하천 유량 측정과 공통 태그가 있는 다른 분야의 자료를 찾습니다. 두 도구 모두 기본 36건만 사용합니다. 개인 연구 노트나 추가한 자료를 읽지 않고 외부 검색도 하지 않습니다. 해석과 후속 질문은 원문에서 검증된 결론과 구분하세요.
- `list_briefs`에 `{"limit": 2}`를 넘기면 `items`에 최신순으로 제목, 요약, 언어, 종류, 시각과 ID가 담깁니다. `next_before`가 있으면 다음 요청의 `before`에 그대로 넣습니다.
- `get_brief`는 `{"id": "목록에서 받은 64자리 ID"}`로 한 건을 엽니다. `text`는 짧은 요약이고, `evidence`, `caution`, `next_step`, `details`에 근거와 주의점, 다음 단계, 세부 결과가 있습니다.
- 리소스 선택기를 지원하는 앱에서는 `resources/list`로 제목을 찾고 `resources/read`로 `nodera://briefs/{id}`를 엽니다. 목록의 `nextCursor`는 다음 요청의 `cursor`로 사용합니다.

[MCP 2025-06-18 초기화 절차](https://modelcontextprotocol.io/specification/2025-06-18/basic/lifecycle)와 [표준 입출력 전송 규격](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports)을 사용합니다. 클라이언트는 `initialize` 응답을 받은 뒤 `notifications/initialized`를 보냅니다. 한 줄에 UTF-8 JSON-RPC 메시지 하나를 보내며 입력은 줄바꿈을 포함해 65,536바이트까지입니다. 세션당 도구 호출은 초당 60회까지입니다. [도구](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)의 결과는 JSON 텍스트와 `structuredContent`로 받을 수 있습니다. [리소스](https://modelcontextprotocol.io/specification/2025-06-18/server/resources) 변경 구독은 지원하지 않습니다.

## 대시보드에서 HTTP로 읽기

아래 명령은 임의의 토큰을 만들어 환경 변수에만 보관한 뒤 서버를 백그라운드로 실행합니다. **같은 터미널**에서 이어서 조회 예제를 실행하세요. 화면에 `http://127.0.0.1:8787`이 표시되면 준비가 끝난 것입니다.

```bash
export NODERA_API_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
python3 -m nodera serve --inbox runs/inbox --port 8787 &
nodera_pid=$!
```

아래 예제는 프록시를 거치지 않고 목록에서 첫 브리핑의 ID를 찾아 내용을 출력합니다. 토큰은 [Bearer 인증 헤더](https://www.rfc-editor.org/rfc/rfc6750#section-2.1)에만 넣습니다.

```bash
python3 - <<'PY'
import json
import os
from urllib.request import ProxyHandler, Request, build_opener

http = build_opener(ProxyHandler({}))
headers = {"Authorization": "Bearer " + os.environ["NODERA_API_TOKEN"]}

def read(path):
    request = Request("http://127.0.0.1:8787" + path, headers=headers)
    with http.open(request, timeout=10) as response:
        return json.load(response)

page = read("/v1/briefs?limit=2")
for item in page["items"]:
    print(item["title"])
if page["items"]:
    print(read("/v1/briefs/" + page["items"][0]["id"])["text"])
PY
```

서버를 종료하고 현재 셸에서 토큰을 지웁니다.

```bash
kill "$nodera_pid"
unset NODERA_API_TOKEN nodera_pid
```

### 어떤 경로를 쓰면 되나요?

모든 경로가 `GET` 요청과 인증 헤더를 요구합니다. 목록은 기본 20건이며 `limit`은 1부터 50까지입니다. `before`에 ID를 넣으면 해당 항목보다 먼저 저장한 브리핑부터 읽습니다. 다음 페이지가 있으면 응답의 `Link` 헤더에 `rel="next"` 주소가 있습니다.

| 경로 | 응답 |
| --- | --- |
| `/v1/briefs` | 가벼운 목록과 다음 페이지용 `next_before` |
| `/v1/briefs/{id}` | 한 건의 전체 브리핑 |
| `/v1/events` | [CloudEvents JSON 배치](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/formats/json-format.md#4-json-batch-format) 배열 |
| `/v1/events/{id}` | [CloudEvents 1.0](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/formats/json-format.md#3-envelope) 한 건. `data` 안에 브리핑이 있습니다. |
| `/feed.atom` | [Atom 피드](https://www.rfc-editor.org/rfc/rfc4287)로 읽는 제목과 짧은 요약 |
| `/v1/events.sse` | [서버 전송 이벤트](https://html.spec.whatwg.org/multipage/server-sent-events.html) 형식으로 한 페이지 재생 |
| `/openapi.json` | 인증 방법, 경로, 응답 구조를 담은 [OpenAPI 3.1](https://spec.openapis.org/oas/v3.1.0.html) 문서 |

**이벤트 재생**은 선택한 페이지에서 오래된 항목부터 `brief` 이벤트로 한 번씩 보내고 연결을 닫습니다. `Last-Event-ID` 헤더가 있으면 같은 페이지에서 그 ID보다 새로운 항목만 돌려줍니다. 해당 ID가 페이지 밖에 있어 `409`가 오면 목록에서 그 ID를 찾을 때까지 이전 페이지를 확인하세요. 실시간 구독은 제공하지 않습니다. 피드 리더와 이벤트 클라이언트에는 인증 헤더를 직접 지정할 수 있어야 합니다.

### 연결이 안 될 때

- **서버가 시작되지 않으면** 토큰을 새로 생성하세요. 영문 대소문자, 숫자와 `.`, `_`, `-`, `~` 중 서로 다른 문자 10종 이상을 포함한 32자 이상 256자 이하가 필요합니다. 다른 환경 변수를 쓰려면 `--token-env MY_TOKEN`처럼 변수 이름만 지정하세요.
- **401**이면 인증 헤더를 확인하세요. 토큰을 주소, 채팅, 저장소에 넣지 마세요. 토큰을 교체하려면 새 환경 변수 값으로 서버를 다시 시작합니다.
- **403**이면 주소의 호스트를 `127.0.0.1`로 지정하고 포트를 확인하세요. `Host`는 실제 `127.0.0.1:포트`와 일치해야 하며 `Origin`이 있다면 같은 `http://127.0.0.1:포트`여야 합니다. 다른 웹사이트에서 직접 읽을 수 있도록 CORS를 열지 않습니다.
- **400**이면 `limit` 범위와 `before`가 이 수신함의 ID인지 확인하세요. **404**이면 경로와 ID를 확인하세요.

이 HTTP 서버는 한 컴퓨터에서 사용하는 도구입니다. 원격 접속용 주소에 바인딩할 수 없으며 자체 TLS가 없습니다. 공유 프록시나 터널로 외부에 노출하지 마세요. [서버 코드](../nodera/gateway.py)와 [연결 테스트](../tests/test_gateway.py)에서 동작을 확인할 수 있습니다.
