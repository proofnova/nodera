# WhatsApp·Messenger 답장과 LINE·Viber 알림

같은 실험 요약도 서비스마다 보낼 수 있는 대상이 다릅니다. WhatsApp과 Facebook Messenger는 상대가 요청한 보고서 한 건에 답장합니다. LINE과 Viber는 알림 수신에 동의한 대상에게 한 번에 한 건씩 보냅니다.

## 전송 전에 준비할 일

1. 사용할 서비스의 앱이나 봇을 직접 등록합니다. NODERA는 계정을 만들거나 권한을 신청하지 않습니다. 아래 TOML 블록 중 실제 사용할 대상만 `my-channels.toml`에 넣으세요. `*_env` 값에는 **환경 변수 이름**을 적습니다. 토큰 값은 서비스가 발급한 원문 그대로 실행 환경의 비밀 관리 기능에서 주입합니다.
2. 먼저 아래 명령으로 요약과 대상 이름을 확인합니다. 두 번째 명령은 받은편지함에 요약을 저장하고 64자리 이벤트 ID를 출력합니다. 여기까지는 외부에 보내지 않습니다.

```bash
python3 -m nodera brief reports/frontier/example
python3 -m nodera share reports/frontier/example --config my-channels.toml
```

3. 메시지를 받는 앱에서 원본 웹훅의 서명을 확인하고, 사용자가 요청한 보고서나 동의한 알림 대상을 확인합니다. 앱은 아래에 설명한 JSON 한 건을 해당 환경 변수로 넘깁니다. 예시의 ID와 시각은 형식 설명용입니다. 실제로 확인된 수신 기록에서 필요한 필드만 가져오세요. 수신 메시지 본문, 이름, 아바타는 넣지 않아도 됩니다.
4. 전송 직전까지 동의가 유효한지 확인한 뒤 아래 명령을 실행합니다. `--send`는 파일에서 활성화한 모든 대상에 전송을 시도합니다. 답장 전용 설정은 알림 대상과 분리해 두는 편이 안전합니다.

```bash
python3 -m nodera share reports/frontier/example --config my-channels.toml --send
python3 -m nodera inbox --config my-channels.toml --format receipts
```

`opt_in`과 `requested_event_id`는 수신 앱이 확인한 사항을 NODERA에 전달하는 필드입니다. 공급자가 보낸 웹훅에는 이 두 필드가 없습니다. 앱은 요청이나 동의가 없으면 해당 값을 생성하지 않아야 합니다. NODERA는 웹훅을 받거나 서명을 직접 검증하지 않으며 외부 구독 상태를 조회하지 않습니다. 동의가 철회되면 대기 중인 건까지 발송을 중단하세요. 장기 실행 중인 작업은 시작할 때 받은 환경 변수를 쓰므로, 변경된 값은 새 프로세스에 전달해야 합니다.

## WhatsApp Cloud API

```toml
[[channels]]
name = "whatsapp-reply"
kind = "whatsapp"
version = "v27.0"
token_env = "NODERA_WA_TOKEN"
account_id_env = "NODERA_WA_PHONE_NUMBER_ID"
conversation_env = "NODERA_WA_REQUEST"
```

1. WhatsApp Business Platform에서 발신 전화번호를 연결하고 [메시지 발송 권한이 있는 액세스 토큰](https://developers.facebook.com/documentation/business-messaging/whatsapp/access-tokens)을 준비합니다. `whatsapp_business_messaging` 권한이 필요합니다. `NODERA_WA_PHONE_NUMBER_ID`에는 발신 전화번호의 Meta ID를 넣습니다. 실제 전화번호나 사업자 계정 ID와 구분하세요.
2. 수신 앱에서 [Meta 웹훅 검증 절차](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/)에 따라 원본 요청과 앱 시크릿으로 `X-Hub-Signature-256`을 검증합니다. [수신 메시지](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/text)의 `changes[].value`에서 요청한 메시지 하나를 골라 아래 형태로 `NODERA_WA_REQUEST`에 전달합니다.
3. [WhatsApp 메시지 정책](https://business.whatsapp.com/policy)에 따른 수신 동의와 해당 요약 요청을 모두 확인하세요. `timestamp`는 수신 기록의 유닉스 **초 문자열**입니다. 24시간이 지난 요청, 미래 시각, 배달 상태 알림, 여러 메시지가 섞인 요청은 전송하지 않습니다. 지원하는 요청 유형은 `text`, `button`, `interactive`입니다.

```json
{
  "opt_in": true,
  "requested_event_id": "미리보기에서 확인한 이벤트 ID",
  "messaging_product": "whatsapp",
  "metadata": {"phone_number_id": "412"},
  "messages": [
    {"type": "text", "from_user_id": "KR.123ABC", "timestamp": "1700000000", "id": "wamid.example"}
  ]
}
```

답장은 원래 메시지 ID를 [답장 문맥](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/contextual-replies)에 넣습니다. 전화번호를 숨긴 사용자도 답장을 받을 수 있도록 [사업자 범위 사용자 ID](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids)인 `from_user_id`를 우선합니다. 이 필드가 없을 때만 같은 요청의 `from`에 있는 국제 전화번호 숫자를 씁니다. [텍스트 API](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/text-messages) 응답에서 요청 대상과 메시지 ID를 확인합니다. 24시간 밖에서의 템플릿 발송과 일괄 발송은 지원하지 않습니다.

## Facebook Messenger 페이지

```toml
[[channels]]
name = "messenger-reply"
kind = "messenger"
version = "v27.0"
token_env = "NODERA_FB_PAGE_TOKEN"
account_id_env = "NODERA_FB_PAGE_ID"
conversation_env = "NODERA_FB_REQUEST"
```

1. [Messenger 플랫폼](https://developers.facebook.com/docs/messenger-platform/send-messages/)에 Facebook 페이지를 연결하고 해당 페이지의 액세스 토큰과 `pages_messaging` 권한을 준비합니다. 페이지 ID를 `NODERA_FB_PAGE_ID`에 넣습니다. Meta 두 채널 모두 앱에서 [지원하는 Graph API 버전](https://developers.facebook.com/docs/graph-api/changelog/versions/)을 확인해 `version`에 적으세요.
2. 위와 같은 방법으로 Meta 웹훅 서명을 검증합니다. 해당 페이지의 수신 이벤트 `messaging[]`에서 보고서를 요청한 항목 한 건을 골라 `NODERA_FB_REQUEST`에 전달합니다. 이 서비스의 `timestamp`는 유닉스 **밀리초 정수**입니다.
3. `recipient.id`가 페이지 ID와 같고, 발신자가 해당 페이지에 먼저 보낸 메시지에 한해 24시간 안에 답장합니다. 요청자가 지정한 요약과 실제 이벤트 ID가 달라지면 전송하지 않습니다. 언어나 공개 링크가 달라져도 ID가 바뀝니다.

```json
{
  "opt_in": true,
  "requested_event_id": "미리보기에서 확인한 이벤트 ID",
  "sender": {"id": "312"},
  "recipient": {"id": "412"},
  "timestamp": 1700000000000,
  "message": {"mid": "example-message"}
}
```

수신 대상은 `sender.id`의 페이지 범위 사용자 ID(PSID)입니다. 페이지가 보낸 메시지의 에코나 삭제된 메시지는 사용할 수 없습니다. `messaging_type`을 `RESPONSE`로 보내고, 서비스가 돌려준 수신자 ID와 메시지 ID를 확인합니다.

## LINE Messaging API

```toml
[[channels]]
name = "line-notices"
kind = "line"
token_env = "NODERA_LINE_TOKEN"
recipient_env = "NODERA_LINE_TARGET"
```

1. LINE 공식 계정에서 Messaging API를 사용하도록 설정하고 채널 액세스 토큰을 발급합니다. LINE Developers 콘솔의 숫자 채널 ID를 `channel_id`에 문자열로 기록합니다.
2. 수신 앱에서 [LINE 서명 검증 안내](https://developers.line.biz/en/docs/messaging-api/verify-webhook-signature/)에 따라 가공 전 요청 본문과 채널 시크릿으로 `x-line-signature`를 확인합니다. [대상 ID](https://developers.line.biz/en/faq/)는 확인된 이벤트의 사용자, 그룹 또는 대화방 ID입니다. 검색용 LINE ID는 사용할 수 없습니다.
3. [푸시 발송 자격](https://developers.line.biz/en/reference/messaging-api/nojs/#send-push-message)과 수신 동의를 확인한 후 대상 하나를 `NODERA_LINE_TARGET`으로 전달합니다.

```json
{"channel_id":"123","id":"Uaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","opt_in":true,"friend":true}
```

- 개인 대화는 `U`로 시작하는 사용자 ID와 공식 계정 친구 여부를 넣습니다. 친구가 아닌 경우에는 해당 사용자가 공식 계정에 직접 보낸 마지막 일대일 메시지의 유닉스 밀리초 정수를 `last_direct_message_ms`에 넣습니다. 수신 후 7일 미만에만 보낼 수 있습니다.
- 그룹은 `C`, 여러 사람이 참여하는 대화방은 `R`로 시작합니다. 공식 계정이 실제로 참여 중일 때만 `friend` 대신 `"member":true`를 넣습니다.
- [LINE 재시도 키](https://developers.line.biz/en/docs/messaging-api/retrying-api-request/)는 채널 ID, 대상 ID, 이벤트 ID로 만듭니다. LINE의 중복 방지 유효 기간은 처음 요청한 뒤 24시간입니다. HTTP 409도 이미 접수된 메시지 ID가 돌아오는 경우만 성공으로 처리합니다. 차단 등으로 최종 도착하지 않을 수 있습니다.

## Rakuten Viber 챗봇

```toml
[[channels]]
name = "viber-subscribers"
kind = "viber"
token_env = "NODERA_VIBER_TOKEN"
recipient_env = "NODERA_VIBER_TARGET"
```

1. [Viber 공식 REST API](https://developers.viber.com/docs/api/rest-bot-api/)의 신청 절차에 따라 활성 챗봇과 인증 토큰을 준비합니다. 신규 챗봇은 상업 계약 대상이며 세션 밖의 메시지에 비용이 발생할 수 있습니다.
2. 수신 앱에서 원본 요청 본문과 봇 토큰으로 `X-Viber-Content-Signature`를 검증합니다. 구독과 해지 이벤트를 반영해 수신자의 구독 상태를 관리합니다. 대화를 열기만 한 사람은 대상에 넣지 마세요.
3. 현재 구독 중이며 알림 수신에도 동의한 한 사람의 Viber 사용자 ID를 아래 형태로 `NODERA_VIBER_TARGET`에 전달합니다. 구독이나 동의가 없으면 발송하지 않습니다.

```json
{"id":"A+BC/D==","subscribed":true,"opt_in":true}
```

발신자 표시 이름은 `NODERA`입니다. 응답의 `status`가 정수 0이고 메시지 토큰을 받았을 때만 접수로 기록합니다. 상태 6은 구독이 필요하다는 뜻이며 상태 12는 호출 제한입니다.

## 전송 기록을 읽는 법

`sent`는 서비스가 요청을 접수했다는 뜻입니다. 실제 기기 도착이나 열람까지 보장하지 않습니다. 결과를 확인하지 못한 `unknown`은 중복 발송 위험 때문에 자동으로 다시 보내지 않습니다. 자세한 절차는 [공통 전송 안내](channels.md)를 참고하세요.

이 네 채널은 짧은 요약과 선택한 공개 링크만 전송합니다. NODERA가 적용하는 UTF-8 본문 상한은 WhatsApp 4,096바이트, Messenger 2,000바이트, LINE 5,000바이트, Viber 7,000바이트입니다. 링크를 온전히 남기고 필요한 경우 본문 끝에 줄임표를 붙입니다. 예제는 모의 응답으로 시험했으며 실제 계정 권한과 수신 동의는 서비스 운영자가 확인해야 합니다.
