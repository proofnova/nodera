# 실험 결과를 메신저로 보내기

NODERA는 실험의 결론과 근거, 해석할 때 주의할 점을 짧게 정리합니다. 먼저 로컬에서 내용을 읽고, 보낼 곳을 정한 뒤 전송하세요. 채널 설정이 없어도 로컬 받은편지함을 쓸 수 있습니다.

## 어떤 메신저를 쓰시나요?

| 사용 환경 | 설정 안내 |
| --- | --- |
| 개인 대화와 구독 알림 | [WhatsApp Business · Facebook Messenger · LINE · Viber](social-channels.md) |
| 국내외 협업 서비스 | [네이버웍스 · 카카오워크 · 잔디 · Chatwork · WeCom · DingTalk · Lark · Feishu](asia-channels.md) |
| 업무와 커뮤니티 | [Google Chat · Webex · Zoom Team Chat · Mattermost · Rocket.Chat · Zulip · Matrix](work-channels.md) |
| 자체 서버와 휴대폰 알림 | [Nextcloud Talk · ntfy · Gotify · Pushover · Pushbullet](push-channels.md) |
| 기존 연결 | 아래에서 [Slack](#slack), [Teams](#microsoft-teams), [카카오톡](#카카오톡-나와의-채팅), [Instagram](#instagram-대화에-답장), [Discord와 Telegram](#discord와-telegram), [자체 웹훅](#자체-https-수신-서버)을 확인하세요. |

한 건만 보낼 때는 별도 계정 연결 없이 [받은편지함에서 공유](sharing.md)할 수 있습니다. 기기에서 지원하는 메신저를 선택하거나 요약을 복사하세요. 개인용 WeChat과 업무용 WeCom, 카카오톡과 카카오워크의 연결 방식은 서로 다릅니다.

## 처음 한 번 보내기

1. 아래에서 사용할 채널의 TOML 예제만 골라 `my-channels.toml`로 저장합니다. 예제마다 다른 채널 이름을 사용하므로 필요한 블록만 합칠 수 있습니다.
2. 실행 환경의 비밀 관리 기능을 이용해 각 `*_env`가 가리키는 **환경 변수**를 설정합니다. TOML에는 변수 이름만 씁니다. 서비스에서 발급한 실제 웹훅 URL, 토큰, 수신자 ID를 코드나 설정 파일에 붙여 넣지 마세요.
3. 다음 두 명령으로 요약을 읽고, 로컬 받은편지함에 저장한 뒤 이벤트 ID와 대상 이름을 확인합니다. 이 단계에서는 외부로 보내지 않습니다.

```bash
python3 -m nodera brief reports/frontier/example
python3 -m nodera share reports/frontier/example --config my-channels.toml
```

[설정 예제](../examples/channels.toml)에서 Slack 블록의 이름은 `engineering`입니다. 이곳만 검사하려면 아래 명령을 씁니다. `--check`는 브리핑 ID와 설정별 검사 결과를 출력하며 외부 요청과 DB 기록을 만들지 않습니다. `valid_locally`는 입력과 요청 형식이 맞다는 뜻입니다. 실제 계정 권한과 수신 여부는 전송 후 확인해야 합니다.

```bash
python3 -m nodera channels
python3 -m nodera share reports/frontier/example --config my-channels.toml --channel engineering --check
```

`--channel` 뒤에는 서비스 종류인 `kind` 대신 설정의 `name`을 넣습니다. 한 곳만 보낼 때는 `--check`를 `--send`로 바꾸세요. 여러 곳을 고르려면 `--channel`을 반복합니다. 비활성 이름이나 오타가 하나라도 있으면 발송을 시작하지 않습니다.

선택한 채널이 모두 맞으면 아래 명령을 실행합니다. **활성화된 모든 대상**에 전송을 시도합니다. 아래의 `name`은 전송 기록에서 대상을 구분하는 별칭입니다. 서로 다른 방이나 사람은 별개의 이름으로 관리하세요.

```bash
python3 -m nodera share reports/frontier/example --config my-channels.toml --send
python3 -m nodera inbox --config my-channels.toml --format receipts
```

영문으로 보내려면 `--lang en`을, 공개 보고서를 연결하려면 `--url https://example.org/report`를 **미리보기와 전송 모두에** 같은 값으로 추가합니다. 실제 보고서 주소를 사용하세요. 공개 URL에는 사용자 정보나 쿼리 문자열을 넣을 수 없습니다. 언어나 링크가 바뀌면 이벤트 ID도 바뀝니다.

## Slack

```toml
[[channels]]
name = "engineering"
kind = "slack"
url_env = "NODERA_SLACK_WEBHOOK"
```

[Slack 앱의 Incoming Webhooks](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/)를 켜고 전송할 채널을 선택합니다. 발급받은 `hooks.slack.com` 또는 `hooks.slack-gov.com`의 `/services/…` URL 전체를 환경 변수에 넣습니다. 채널은 그 URL에 연결됩니다. NODERA는 일반 텍스트를 보내고 HTTP 200과 본문 `ok`를 모두 확인합니다. [Slack 호출 제한](https://docs.slack.dev/apis/web-api/rate-limits/)을 초과하면 서비스가 지정한 대기 시간을 읽습니다.

## Microsoft Teams

```toml
[[channels]]
name = "research"
kind = "teams"
url_env = "NODERA_TEAMS_WORKFLOW"
# 조직 또는 지정 사용자 인증을 요구하는 흐름에서만 사용합니다.
# token_env = "NODERA_TEAMS_ACCESS_TOKEN"
```

Teams의 [Workflows 설정 안내](https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/how-to/add-incoming-webhook)를 따라 웹훅 요청을 받는 흐름을 만들고 대상 채팅이나 채널에 카드를 게시하는 단계를 연결합니다. 저장 후 표시된 콜백 URL을 서명과 쿼리까지 그대로 넣으세요. 현재 공개 클라우드의 `*.api.powerplatform.com`과 `*.logic.azure.com` 워크플로 경로를 지원합니다. 이전 주소가 만료되었다면 [흐름의 현재 URL을 다시 확인](https://learn.microsoft.com/en-us/troubleshoot/power-platform/power-automate/flow-run-issues/triggers-troubleshoot)하세요.

[Teams 웹훅 트리거의 인증과 카드 형식](https://learn.microsoft.com/en-us/connectors/teams/#when-a-teams-webhook-request-is-received)에 따라 **Anyone**을 선택한 흐름에는 토큰을 넣지 않습니다. 테넌트나 사용자를 제한한 흐름에는 허용된 호출자의 액세스 토큰을 지정합니다. NODERA는 Adaptive Card 1.2를 전송합니다. HTTP 202는 흐름이 접수했다는 뜻입니다. 실제 채널 게시 여부는 흐름 실행 기록에서 확인하세요.

## 카카오톡 나와의 채팅

```toml
[[channels]]
name = "my-memo"
kind = "kakao_memo"
token_env = "NODERA_KAKAO_USER_TOKEN"
link_env = "NODERA_KAKAO_PUBLIC_LINK"
```

[카카오톡 메시지 REST API](https://developers.kakao.com/docs/ko/kakaotalk-message/rest-api)를 사용합니다. 카카오 로그인에서 `talk_message` 동의를 받은 사용자의 액세스 토큰을 준비합니다. 해당 계정의 **나와의 채팅**으로 보내며 `result_code`가 정수 0이어야 성공으로 처리합니다.

카카오의 [기본 텍스트 템플릿](https://developers.kakao.com/docs/ko/message-template/default)은 본문이 최대 200자이며 링크가 필수입니다. 긴 내용은 끝에 줄임표를 붙입니다. 공개 보고서 URL을 우선 사용하고, 없으면 `link_env`가 가리키는 공개 HTTPS 주소를 사용합니다. 링크는 카카오 앱에 등록한 웹 도메인이어야 합니다. 항상 보고서 URL을 지정한다면 `link_env`를 생략해도 됩니다. 공개 링크에 비밀 주소나 서명된 다운로드 URL을 사용하지 마세요.

## 카카오톡 친구에게 직접 공유

```toml
[[channels]]
name = "selected-friend"
kind = "kakao_friend"
token_env = "NODERA_KAKAO_USER_TOKEN"
selection_env = "NODERA_KAKAO_SELECTION"
link_env = "NODERA_KAKAO_PUBLIC_LINK"
```

[카카오의 사용자 간 메시지 조건](https://developers.kakao.com/docs/ko/kakaotalk-message/common)과 [친구 선택 안내](https://developers.kakao.com/docs/ko/tutorial/message)에 따라 같은 서비스의 사용자가 전송할 친구를 직접 선택해야 합니다. 앱의 추가 권한 심사, 발신자와 수신자의 앱 연결과 친구 목록·메시지 전송 동의, 카카오톡 친구 관계 등 정보 제공 조건을 확인하세요. 심사 전 테스트 대상은 제한됩니다.

1. 먼저 같은 요약을 미리보기로 저장하고 표시된 이벤트 ID를 확인합니다.
2. 서비스가 제공하는 카카오 친구 피커 또는 친구 목록 API 기반 화면에서 보낼 친구 한 명을 직접 선택합니다. 이 CLI는 친구를 검색하거나 선택 화면을 대신 제공하지 않습니다.
3. 해당 화면을 연동한 앱이 선택 결과와 이벤트 ID를 아래 형식의 JSON 문자열로 `NODERA_KAKAO_SELECTION`에 전달합니다. 미리보기와 같은 인자로 `--send`를 실행합니다.

```json
{"uuid":"선택 화면에서 받은 친구 UUID","event_id":"미리보기에 표시된 64자리 ID"}
```

현재 이벤트와 선택이 일치할 때만 한 명에게 요청하며, 성공 목록에서 같은 UUID를 확인합니다. 이 채널은 `--queue`, `dispatch`, 자동 발송에서 제외됩니다. 서비스가 일방적으로 보내는 공지나 알림톡 발송 기능으로 사용하지 마세요. [카카오 일일 발송 한도](https://developers.kakao.com/docs/ko/kakaotalk-message/trouble-shooting)를 초과하면 자동 재시도를 중단합니다.

## Instagram 대화에 답장

```toml
[[channels]]
name = "requested-brief"
kind = "instagram"
version = "v25.0"
token_env = "NODERA_IG_USER_TOKEN"
account_id_env = "NODERA_IG_PRO_ACCOUNT_ID"
conversation_env = "NODERA_IG_INBOUND"
```

**상대가 먼저 메시지를 보낸 대화에만** 답장합니다. [Instagram Login을 사용하는 메시지 API](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/changelog/)에 연결한 프로페셔널 계정과 `instagram_business_basic`, `instagram_business_manage_messages` 권한이 필요합니다. 앱의 접근 수준과 [지원 API 버전](https://developers.facebook.com/docs/graph-api/changelog/versions/)을 확인하세요. `version`은 앱이 사용하는 버전이며 환경 변수 이름이 아닙니다.

서비스의 수신 앱에서 [Meta 웹훅의 출처를 검증](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/)한 뒤 [Instagram 수신 이벤트](https://developers.facebook.com/docs/graph-api/webhooks/reference/instagram)의 해당 `messaging` 항목 하나를 JSON 문자열로 `NODERA_IG_INBOUND`에 넘깁니다. 아래는 필드 형식만 보여 주는 만료된 예시입니다. 메시지 본문은 필요 없습니다.

```json
{"sender":{"id":"113"},"recipient":{"id":"200"},"timestamp":1700000000000,"message":{"mid":"example"}}
```

- `recipient.id`는 `NODERA_IG_PRO_ACCOUNT_ID`의 프로페셔널 계정 ID와 같아야 합니다. 답장 대상은 `sender.id`의 Instagram 범위 사용자 ID입니다. 계정 이름이나 임의의 팔로워 목록을 사용할 수 없습니다.
- 수신 앱은 실제로 요약을 요청한 대화의 최신 메시지와 시각을 전달해야 합니다. CLI 자체는 수신 웹훅 서버가 아니며 서명 검증이나 토큰 갱신을 수행하지 않습니다.
- 원래의 밀리초 타임스탬프를 사용합니다. 미래 시각, 자기 메시지, 에코, 삭제된 메시지를 거부합니다. [표준 답장 시간](https://developers.facebook.com/docs/messenger-platform/send-messages/)에 맞춰 수신 후 **24시간 미만**에만 요청합니다. 시간 연장 예외는 사용하지 않습니다.
- [Meta의 Instagram API 예제](https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api?entity=request-23987686-59e5000b-326c-42a1-8545-b984c7fd0e40)에 따라 `graph.instagram.com`의 메시지 API를 호출하고, 같은 수신자 ID와 메시지 ID가 돌아오는지 확인합니다. 이 어댑터는 링크를 포함해 UTF-8 1,000바이트로 줄여 보냅니다.

## Discord와 Telegram

```toml
[[channels]]
name = "discord-lab"
kind = "discord"
url_env = "NODERA_DISCORD_WEBHOOK"

[[channels]]
name = "telegram-lab"
kind = "telegram"
token_env = "NODERA_TELEGRAM_BOT_TOKEN"
chat_id_env = "NODERA_TELEGRAM_CHAT_ID"
```

- **Discord**에는 채널에서 만든 `discord.com/api/webhooks/…` URL을 쿼리 없이 넣습니다. [웹훅 실행 규격](https://docs.discord.com/developers/resources/webhook#execute-webhook)에 따라 `wait=true`를 붙이고 메시지 ID를 확인합니다. 멘션 해석을 끄고 본문을 최대 UTF-8 2,000바이트로 제한합니다. [호출 제한](https://docs.discord.com/developers/topics/rate-limits) 응답의 소수 초는 올림합니다.
- **Telegram**에는 [Bot API의 sendMessage](https://core.telegram.org/bots/api#sendmessage)를 사용할 수 있는 봇 토큰과 전송 권한이 있는 채팅의 숫자 ID 또는 채널의 `@username`을 설정합니다. 본문은 최대 UTF-8 4,096바이트입니다. `ok=true`와 `result.message_id`를 확인하며 [호출 제한 응답](https://core.telegram.org/bots/api#responseparameters)의 대기 시간을 반영합니다.

## 자체 HTTPS 수신 서버

```toml
[[channels]]
name = "lab-archive"
kind = "webhook"
url_env = "NODERA_ARCHIVE_ENDPOINT"
token_env = "NODERA_ARCHIVE_BEARER"
```

신뢰하는 수신 서버의 HTTPS URL을 지정하세요. 선택 사항인 `token_env`에는 `Bearer ` 접두어 없이 토큰 값만 넣는 환경 변수의 이름을 적습니다. 모든 예제의 토큰도 동일하게 원래 값만 사용합니다.

[CloudEvents HTTP 바인딩](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/bindings/http-protocol-binding.md)에 따른 구조화 JSON으로 상세 근거까지 전송합니다. 본문의 `specversion`은 `1.0`이며 `Content-Type`은 `application/cloudevents+json; charset=utf-8`입니다. HTTP 2xx를 접수로 처리합니다. 수신 서버에서 `source`와 `id`를 함께 기록해 중복 처리를 막으세요. 편의를 위해 `Idempotency-Key` 헤더에도 이벤트 ID를 보냅니다.

## 전송 기록 해석하기

| 상태 | 의미와 확인 방법 |
| --- | --- |
| `sent` | 서비스에서 요청을 접수했습니다. 사람이 읽었는지까지 확인하지 않습니다. |
| `retry` | 요청을 보내기 전에 연결에 실패했거나 호출 제한이 확인됐습니다. [Retry-After](https://www.rfc-editor.org/rfc/rfc9110.html#name-retry-after)와 서비스별 대기 시간을 반영해 다음 전송 시점을 정합니다. |
| `failed` | 설정, 인증서, 권한, 대화 시간, 수신 대상 등을 확인하세요. 다른 URL로 이동하라는 응답은 따라가지 않습니다. |
| `unknown` | 요청 후 연결이 끊겼거나 서버 오류가 발생했거나 성공 응답을 확인하지 못했습니다. 이미 도착했을 수 있어 자동으로 다시 보내지 않습니다. 대상 서비스에서 먼저 확인하세요. |

외부 요청은 인증서를 검증하는 HTTPS로만 보냅니다. 소켓 대기 제한은 8초입니다. 전송 본문 한도는 자체 웹훅 1 MiB, 나머지 채널 64 KiB이며 응답은 최대 64 KiB까지만 처리합니다. 전송 결과에는 상태, 정해진 오류 코드, 대기 시간만 반환합니다. 공급자의 원본 응답과 토큰을 기록하지 않습니다. 위 예제는 모의 응답으로 검증했으며 실제 계정의 권한과 최종 도착 여부는 해당 서비스에서 확인해야 합니다.
