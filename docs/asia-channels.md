# 아시아권 업무 메신저로 실험 요약 보내기

이미 쓰는 대화방 한 곳을 골라 NODERA 요약을 받아 보세요. 그룹 웹훅은 발급받은 주소가 방을 가리킵니다. 네이버웍스, Chatwork, 카카오워크는 인증 정보와 대화방 ID를 따로 지정합니다.

## 먼저 할 일

1. 아래에서 필요한 `[[channels]]` 블록만 `my-channels.toml`에 복사합니다. `name`은 받은편지함에서 방을 구분할 별명입니다. 다른 방에는 다른 별명을 사용하세요.
2. 각 `*_env`에는 **환경 변수의 이름**만 적습니다. 실제 웹훅 주소, 서명 키, 토큰, 방 ID는 실행 환경의 비밀 관리 기능으로 설정하세요. 웹훅 주소만 알아도 게시할 수 있으므로 화면 캡처나 저장소에 올리지 마세요.
3. 아래 명령으로 요약과 대상 목록을 확인합니다. 기본 동작은 로컬 저장입니다. 이 단계에서는 서버에 접속하지 않으므로 토큰의 유효성이나 방의 권한은 확인되지 않습니다.

```bash
python3 -m nodera brief reports/frontier/example
python3 -m nodera share reports/frontier/example --config my-channels.toml
```

아래 명령의 `--send`는 **설정한 모든 대상에 실제로 전송**합니다. 테스트용 방 한 곳부터 확인하세요.

```bash
python3 -m nodera share reports/frontier/example --config my-channels.toml --send
python3 -m nodera inbox --config my-channels.toml --format receipts
```

## WeCom 기업 위챗

1. [WeCom 그룹 로봇 설정](https://developer.work.weixin.qq.com/document/path/91770)에 따라 대상 그룹에서 메시지 전송용 로봇을 추가합니다.
2. `qyapi.weixin.qq.com`에서 발급한 `/cgi-bin/webhook/send?key=…` 주소 전체를 환경 변수에 저장합니다. 키만 넣으면 전송할 수 없습니다.

```toml
[[channels]]
name = "wecom-lab"
kind = "wecom"
url_env = "NODERA_WECOM_WEBHOOK"
```

링크를 포함해 UTF-8 2,048바이트 이내로 보내며, [WeCom 응답 코드](https://developer.work.weixin.qq.com/document/path/90313)의 `errcode`가 정수 0일 때 접수로 기록합니다.

## Lark와 Feishu

1. 사용하는 서비스의 안내를 따라 그룹 설정에서 사용자 지정 봇을 추가합니다. [Lark에서 봇 만들기](https://open.larksuite.com/document/uAjLw4CM/ukTMukTMukTM/bot-v3/use-custom-bots-in-a-group)와 [Feishu에서 봇 만들기](https://open.feishu.cn/document/client-docs/bot-v3/add-custom-bot)를 참고하세요.
2. `/open-apis/bot/v2/hook/…` 경로의 웹훅 주소를 복사합니다. Lark는 `open.larksuite.com`, Feishu는 `open.feishu.cn`을 사용합니다. 아래 두 블록 중 해당하는 것만 선택하세요.
3. 봇에 서명 검증을 설정했다면 `secret_env`가 가리키는 변수에 서명 키를 저장합니다. 서명 검증을 쓰지 않는 경우에는 해당 줄을 지웁니다. 서버 시계가 정확해야 합니다.

```toml
[[channels]]
name = "lark-lab"
kind = "lark"
url_env = "NODERA_LARK_WEBHOOK"
secret_env = "NODERA_LARK_SECRET"
```

```toml
[[channels]]
name = "feishu-lab"
kind = "feishu"
url_env = "NODERA_FEISHU_WEBHOOK"
secret_env = "NODERA_FEISHU_SECRET"
```

NODERA가 요청 시각을 초 단위로 넣고 서명합니다. 응답의 `code` 또는 이전 형식의 `StatusCode`가 정수 0인지 확인합니다. 봇에 키워드나 IP 제한이 있으면 요약 내용과 전송 환경이 해당 조건을 충족해야 합니다.

## DingTalk 딩톡

1. [그룹 로봇 만들기](https://open.dingtalk.com/document/dingstart/custom-bot-creation-and-installation)를 따라 그룹에 사용자 지정 로봇을 추가합니다. `oapi.dingtalk.com`의 `/robot/send?access_token=…` 주소를 그대로 저장합니다.
2. [로봇 보안 설정](https://open.dingtalk.com/document/dingstart/customize-robot-security-settings)에서 서명을 켰다면 제공된 키 전체를 `NODERA_DINGTALK_SECRET`에 설정합니다. 다른 보안 방식만 사용할 때는 `secret_env` 줄을 지우고 해당 방식의 발신 IP나 키워드 조건을 확인하세요.

```toml
[[channels]]
name = "dingtalk-lab"
kind = "dingtalk"
url_env = "NODERA_DINGTALK_WEBHOOK"
secret_env = "NODERA_DINGTALK_SECRET"
```

서명 모드에서는 NODERA가 밀리초 단위 시각과 서명을 요청마다 새로 계산합니다. 주소에 미리 붙이지 마세요. [그룹 메시지 응답](https://open.dingtalk.com/document/development/custom-robots-send-group-messages)에서 `errcode` 0을 확인합니다. `410100`은 호출 제한으로 처리하고 10분 뒤부터 재시도할 수 있습니다.

## 네이버웍스 NAVER WORKS

1. [Bot API 안내](https://developers.worksmobile.com/kr/docs/bot-api)에 따라 봇을 등록하고 대상 메시지방에 초대합니다. 개발자 콘솔의 숫자 봇 ID를 확인합니다.
2. 메시지방 서랍 메뉴에서 채널 ID를 복사합니다. [메시지방에 전송하기](https://developers.worksmobile.com/kr/docs/bot-channel-message-send)에 필요한 `bot.message` 또는 `bot` 권한으로 [액세스 토큰을 발급](https://developers.worksmobile.com/kr/docs/auth)합니다.
3. 토큰 값만 넣으세요. NODERA가 `Bearer`를 붙입니다. 토큰이 만료되면 발급 환경에서 갱신해야 합니다.

```toml
[[channels]]
name = "naver-works-lab"
kind = "naver_works"
token_env = "NODERA_WORKS_ACCESS_TOKEN"
bot_id_env = "NODERA_WORKS_BOT_ID"
channel_id_env = "NODERA_WORKS_CHANNEL_ID"
```

[텍스트 메시지 형식](https://developers.worksmobile.com/kr/docs/bot-send-text)으로 보내고 HTTP 201과 `messageId`를 확인합니다. 이 연결은 링크를 포함해 UTF-8 2,000바이트로 제한하므로 긴 한국어 요약은 끝이 줄어들 수 있습니다.

## 잔디 JANDI

1. 대상 대화방에서 [잔디 커넥트의 Incoming Webhook](https://support.jandi.com/ko/articles/21bc249f)을 추가합니다. 게시될 방과 발신자 이름을 확인하세요.
2. `wh.jandi.com`에서 발급받은 `/connect-api/webhook/…` 주소 전체를 저장합니다.

```toml
[[channels]]
name = "jandi-lab"
kind = "jandi"
url_env = "NODERA_JANDI_WEBHOOK"
```

공식 안내에 성공 메시지 ID가 명시되어 있지 않습니다. HTTP 성공 상태와 빈 응답 또는 명확한 성공 표시를 확인하면 웹훅 접수로 기록합니다. 오류 코드 `40000`은 요청 거절, `42900`은 호출 제한으로 처리합니다.

## Chatwork

1. [Chatwork API 시작하기](https://developer.chatwork.com/docs/getting-started)를 따라 해당 방에 글을 쓸 수 있는 계정의 API 토큰을 발급받습니다.
2. [메시지를 게시할 방](https://developer.chatwork.com/reference/post-rooms-room_id-messages)의 숫자 `room_id`와 토큰을 각각 저장합니다.

```toml
[[channels]]
name = "chatwork-lab"
kind = "chatwork"
token_env = "NODERA_CHATWORK_API_TOKEN"
room_id_env = "NODERA_CHATWORK_ROOM_ID"
```

NODERA는 [API 인증 방식](https://developer.chatwork.com/docs/endpoints)에 따라 `X-ChatWorkToken` 헤더에 토큰을 넣습니다. HTTP 200과 응답의 `message_id`를 확인합니다.

## 카카오워크 Kakao Work

1. [카카오워크 봇 개발 안내](https://docs.kakaoi.ai/kakao_work/botdevguide/)를 따라 조직의 봇을 등록하고 봇 앱 키를 발급받습니다. 개인 카카오톡 계정의 토큰은 사용할 수 없습니다.
2. 봇이 참여하고 메시지를 보낼 수 있는 [대화방](https://docs.kakaoi.ai/kakao_work/webapireference/conversations/)의 숫자 `conversation_id`를 확인합니다. 봇 앱 키와 방 ID를 따로 저장하세요.

```toml
[[channels]]
name = "kakao-work-lab"
kind = "kakao_work"
token_env = "NODERA_KAKAO_WORK_APP_KEY"
conversation_id_env = "NODERA_KAKAO_WORK_CONVERSATION_ID"
```

[메시지 보내기](https://docs.kakaoi.ai/kakao_work/webapireference/messages/) 응답에서 `success`가 참이고 메시지 ID가 있으며 반환된 대화방 ID가 요청한 방과 같아야 접수로 기록합니다.

## 전송 기록 읽기

- `sent`는 서비스가 요청을 접수했다는 뜻입니다. 수신자의 열람은 확인할 수 없습니다.
- `failed`라면 인증 정보, 대상 방, 봇의 게시 권한을 확인하세요. 일부 서비스에서 호출이나 전체 알림으로 해석할 수 있는 멘션 문법은 전송 전에 차단합니다.
- `retry`는 재시도 가능한 요청입니다. 호출 제한이 걸렸다면 안내된 대기 시간을 지켜 주세요.
- `unknown`이면 실제로 게시됐을 수 있습니다. 다시 보내기 전에 대상 방을 확인해 중복 게시를 피하세요.

다른 메신저와 전송 기록 관리 방법은 [공통 채널 안내](channels.md)에서 확인할 수 있습니다.
