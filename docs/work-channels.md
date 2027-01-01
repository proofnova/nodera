[홈](../README.md) · [소식 읽고 나누기](sharing.md) · [전체 채널 안내](channels.md)

# 실험 소식을 팀 대화방으로 보내기

팀에서 쓰는 대화방 한 곳에 실험 요약과 공개 자료 링크를 보낼 수 있습니다. Google Chat, Mattermost, Rocket.Chat은 방에 연결된 웹훅 주소가 필요합니다. Webex, Zoom Team Chat, Zulip, Matrix는 발신 계정의 인증 정보와 수신처를 따로 지정합니다.

## 한 곳에서 먼저 확인하기

1. 아래에서 사용할 서비스의 설정 **한 블록만** 골라 `my-channels.toml`에 저장하세요. 각 예제는 기본으로 켜져 있습니다. 여러 방에 보낼 때는 방마다 다른 `name`과 환경 변수 이름을 쓰세요.
2. `*_env`에는 **환경 변수의 이름**만 적습니다. 실제 값은 실행 환경의 비밀 관리 기능으로 전달하세요. 웹훅 주소도 해당 방에 게시할 권한을 주는 비밀 정보입니다. 토큰은 발급받은 값만 넣고 `Bearer`나 따옴표를 붙이지 마세요.
3. 다음 명령으로 브리핑과 대상 이름을 확인하세요. 로컬 받은편지함에 저장되며 외부로 전송되지 않습니다. 이 단계에서는 실제 계정 권한이나 수신처를 확인할 수 없습니다.

```bash
python3 -m nodera share reports/frontier/example --config my-channels.toml
```

**활성화된 모든 대상에 보내려면** 다음 명령을 실행하세요. 첫 전송 뒤에는 실제 대화방과 전송 기록을 함께 확인하세요.

```bash
python3 -m nodera share reports/frontier/example --config my-channels.toml --send
python3 -m nodera inbox --config my-channels.toml --format receipts
```

공개 보고서를 연결하려면 미리보기와 전송 모두에 `--url https://example.org/report`를 추가하고 주소를 실제 공개 링크로 바꾸세요. 이 문서의 채널은 짧은 본문과 링크만 보냅니다. 둘을 합쳐 UTF-8 기준 4,000바이트가 넘으면 본문 끝을 줄이고 링크를 보존합니다.

## Google Chat

```toml
[[channels]]
name = "google-chat-research"
kind = "google_chat"
url_env = "NODERA_GOOGLE_CHAT_WEBHOOK"
```

1. 웹용 Google Chat에서 대상 스페이스를 엽니다. 스페이스 이름을 눌러 **앱 및 통합**에서 웹훅을 추가하세요. 메뉴가 없다면 조직에서 수신 웹훅을 허용하는지 관리자에게 확인하세요.
2. [Google Chat 웹훅 만들기](https://developers.google.com/workspace/chat/quickstart/webhooks)에 따라 생성한 URL **전체**를 `NODERA_GOOGLE_CHAT_WEBHOOK`에 저장하세요. 주소는 `https://chat.googleapis.com/v1/spaces/스페이스ID/messages` 뒤에 `key`와 `token`이 붙는 형태입니다. URL 끝의 인코딩된 문자도 그대로 둡니다.

NODERA는 주소에 포함된 [스레드 옵션](https://developers.google.com/workspace/chat/api/reference/rest/v1/spaces.messages/create)인 `threadKey`와 `messageReplyOption`을 유지합니다. 처음에는 발급된 기본 주소를 그대로 쓰세요. 응답의 메시지 이름이 지정한 스페이스에 속해야 접수로 기록합니다.

## Mattermost

```toml
[[channels]]
name = "mattermost-research"
kind = "mattermost"
url_env = "NODERA_MATTERMOST_WEBHOOK"
```

1. **Integrations → Incoming Webhooks → Add Incoming Webhook**에서 보낼 채널을 고릅니다. 가능하면 웹훅의 게시 대상을 이 채널로 고정하세요.
2. [Mattermost 수신 웹훅 안내](https://docs.mattermost.com/developers/integrate/webhooks/incoming)에 따라 발급된 `https://서버주소/hooks/웹훅키` 전체를 환경 변수에 넣습니다.

NODERA는 본문만 전송합니다. 채널이나 발신자 이름을 덮어쓰지 않습니다. HTTP 200과 본문 `ok`가 함께 와야 접수로 기록합니다.

## Rocket.Chat

```toml
[[channels]]
name = "rocket-chat-research"
kind = "rocket_chat"
url_env = "NODERA_ROCKET_CHAT_WEBHOOK"
```

1. 관리 화면의 **Integrations**에서 [Incoming WebHook](https://docs.rocket.chat/docs/integrations)을 만듭니다. 게시할 사용자와 방 하나를 지정하고 활성화하세요. 대상 변경과 사용자 지정 스크립트는 끄세요.
2. 생성한 `https://서버주소/hooks/통합ID/토큰` 전체를 환경 변수에 넣습니다. Mattermost와 달리 `/hooks/` 뒤에 두 값이 옵니다.

[기본 웹훅 응답](https://github.com/RocketChat/Rocket.Chat/blob/develop/apps/meteor/server/api/webhooks.ts)에서 HTTP 200과 `success: true`를 확인합니다. 여러 대상의 처리 결과가 각각 들어 있는 응답은 접수 여부를 확정하지 않습니다.

## Webex

```toml
[[channels]]
name = "webex-research"
kind = "webex"
token_env = "NODERA_WEBEX_TOKEN"
room_id_env = "NODERA_WEBEX_ROOM_ID"
```

1. 게시할 스페이스에 봇 또는 발신 계정을 초대하세요. 해당 스페이스에 메시지를 쓸 수 있는 액세스 토큰을 준비합니다.
2. [Webex의 스페이스와 메시지 예제](https://developer.webex.com/docs/create-spaces-add-participants-post-messages-from-postman)를 참고해 스페이스의 `id`를 확인합니다. `NODERA_WEBEX_ROOM_ID`에 표시 이름 대신 이 값을 넣으세요.

[메시지 생성 API](https://developer.webex.com/messaging/docs/api/v1/messages/create-a-message)에 `roomId`와 본문을 보냅니다. 응답에 새 메시지 ID가 있고 `roomId`가 설정한 값과 같은지 확인합니다.

## Zoom Team Chat

```toml
[[channels]]
name = "zoom-team-research"
kind = "zoom"
token_env = "NODERA_ZOOM_TOKEN"
channel_id_env = "NODERA_ZOOM_CHANNEL_ID"
```

1. 대상 채널에 참여한 사용자가 OAuth 앱에 메시지 발송을 허용합니다. [Zoom Team Chat API](https://developers.zoom.us/docs/api/chat/#tag/chat-messages)의 **Send a chat message**에서 세분화된 권한 `team_chat:write:user_message` 또는 기존 `chat_message:write`를 확인하세요.
2. 해당 사용자의 액세스 토큰과 Team Chat 채널의 고유 ID를 각각 설정하세요. 회의 번호나 사용자 이메일은 쓸 수 없습니다.

NODERA는 `/v2/chat/users/me/messages`에 `to_channel`을 지정해 인증된 사용자로 즉시 게시합니다. 회의 중 채팅이나 개인 메시지 발송은 지원하지 않습니다. HTTP 201과 메시지 ID를 함께 확인합니다.

## Zulip

```toml
[[channels]]
name = "zulip-research"
kind = "zulip"
server_env = "NODERA_ZULIP_SERVER"
email_env = "NODERA_ZULIP_EMAIL"
token_env = "NODERA_ZULIP_API_KEY"
channel_id_env = "NODERA_ZULIP_CHANNEL_ID"
topic_env = "NODERA_ZULIP_TOPIC"
```

1. 조직의 루트 주소를 `https://조직이름.zulipchat.com` 형식으로 넣으세요. [Zulip 인증 안내](https://zulip.com/api/http-headers)에 따라 게시 권한이 있는 봇의 이메일과 API 키를 각각 설정합니다.
2. 대상 채널의 양의 정수 ID와 주제 이름을 지정하세요. 예를 들어 주제를 `세대별 실험 결과`로 두면 같은 주제로 소식이 모입니다. 이 연결에서는 공백으로 시작하거나 끝나지 않는 1~60자의 주제를 받습니다. 조직별 길이 제한도 확인하세요.

[메시지 전송 API](https://zulip.com/api/send-message)에 호환성을 위해 `type=stream`을 사용합니다. 채널 ID는 Zulip 2.0 이상에서 지원됩니다. 성공 응답과 양의 정수 메시지 ID를 확인합니다.

## Matrix

```toml
[[channels]]
name = "matrix-research"
kind = "matrix"
server_env = "NODERA_MATRIX_SERVER"
token_env = "NODERA_MATRIX_TOKEN"
room_id_env = "NODERA_MATRIX_ROOM_ID"
plain_room_env = "NODERA_MATRIX_CONFIRMED_PLAIN_ROOM"
```

**종단 간 암호화를 쓰지 않는 방에서만 사용하세요.** 이 연결은 서버와 HTTPS로 통신하며 메시지 본문은 서버가 읽을 수 있습니다. NODERA는 방의 암호화 상태를 조회하거나 암호화 키를 관리하지 않습니다.

1. 발신 계정이 참여한 방의 보안 설정과 [암호화 상태](https://spec.matrix.org/latest/client-server-api/#mroomencryption)를 확인합니다. 암호화가 켜져 있거나 상태를 모르면 설정을 중단하세요.
2. 클라이언트 API를 제공하는 홈서버의 HTTPS 루트 주소와 액세스 토큰을 지정합니다. 방의 내부 ID를 `NODERA_MATRIX_ROOM_ID`에 넣으세요. `!방ID:서버` 형식과 [버전 12의 도메인 없는 방 ID](https://spec.matrix.org/latest/appendices/#room-ids)를 지원합니다. `#`으로 시작하는 별칭은 사용할 수 없습니다.
3. 운영자가 암호화되지 않은 방임을 확인한 뒤, **별도의 환경 변수** `NODERA_MATRIX_CONFIRMED_PLAIN_ROOM`에도 해당 방 ID를 그대로 입력합니다. `true`나 `yes`는 허용되지 않습니다. 두 변수를 자동으로 동기화하지 마세요. 방이 바뀌거나 암호화를 켤 예정이면 발송 작업부터 멈추고 확인용 변수를 지우세요.

[Matrix 발송 API](https://spec.matrix.org/latest/client-server-api/#put_matrixclientv3roomsroomidsendeventtypetxnid)에 자동 알림 형식인 `m.notice`를 보냅니다. 같은 소식을 다시 보낼 때 같은 [거래 ID](https://spec.matrix.org/latest/client-server-api/#transaction-identifiers)를 사용하는 PUT 요청으로 중복 위험을 줄입니다. 서버가 기기와 요청 경로를 구분하므로 재로그인으로 기기가 달라지면 중복이 생길 수 있습니다.

## 운영할 때 확인할 점

- Mattermost, Rocket.Chat, Zulip, Matrix에서는 운영자가 신뢰하는 HTTPS 서버만 지정하세요. 주소는 `chat.example.org`처럼 점으로 구분된 도메인 이름을 사용합니다. 포트 번호를 추가할 수 있습니다. IP 주소, `localhost`, 하위 경로에 설치한 서비스는 지원하지 않습니다.
- 본문과 공개 링크에는 단체 호출 문법을 넣지 마세요. Google Chat의 `<users/`, Mattermost와 Rocket.Chat의 `@here` 같은 전체 알림, Zulip의 `@*`가 들어간 요청은 발송 전에 차단됩니다.
- 발신 계정의 권한은 필요한 방과 작업으로 제한하세요. NODERA가 액세스 토큰을 갱신하지 않으므로 만료되면 운영 환경에서 새 토큰을 지정하세요.
- `sent`는 서비스가 요청을 접수했다는 뜻입니다. `unknown`이면 대화방에서 먼저 해당 소식을 찾으세요. 응답이 유실된 뒤 다시 보내면 두 번 게시될 수 있습니다. [대기열과 전송 복구 안내](sharing.md#전송이-멈췄을-때)에서 상태별 대처 방법을 확인하세요.
