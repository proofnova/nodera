[홈](../README.md) · [사람에게 소식 전하기](sharing.md) · [모든 채널](channels.md)

# 개인 기기 알림과 Nextcloud Talk

집이나 학교에서 관리하는 서버에는 Nextcloud Talk, ntfy, Gotify를 연결할 수 있습니다. 본인의 기기에서 짧은 알림을 받으려면 Pushover 또는 Pushbullet을 사용할 수도 있습니다. 계정 권한과 서비스 이용료를 확인하고 실제로 사용할 곳만 활성화하세요.

[설정 예제](../examples/channels.toml)를 복사한 뒤 해당 블록의 `enabled`를 `true`로 바꿉니다. 아래 블록을 직접 추가하면 기본으로 켜집니다. `*_env`에는 값을 넣지 말고 환경 변수의 이름만 적으세요. 특히 자체 서버 주소는 관리자가 신뢰하는 HTTPS 주소로 설정하세요. 주소 지정에 따라 해당 서버로 인증 정보도 전달됩니다.

## Nextcloud Talk

```toml
[[channels]]
name = "talk-room"
kind = "nextcloud_talk"
server_env = "NODERA_NEXTCLOUD_SERVER"
user_env = "NODERA_NEXTCLOUD_USER"
token_env = "NODERA_NEXTCLOUD_APP_PASSWORD"
room_id_env = "NODERA_NEXTCLOUD_ROOM"
```

서버 주소는 Nextcloud가 설치된 위치까지 지정합니다. 예를 들어 `https://cloud.example.org/nextcloud`로 설정하면 그 뒤에 [Talk 채팅 API 경로](https://nextcloud-talk.readthedocs.io/en/latest/chat/)가 붙습니다. 전용 사용자의 [앱 비밀번호](https://docs.nextcloud.com/server/latest/user_manual/en/session_management.html)와 해당 대화의 토큰을 준비하세요. 대화 참여자에게 쓰기 권한이 필요합니다. 생성 응답의 대화 토큰과 메시지 번호를 확인합니다.

## ntfy

```toml
[[channels]]
name = "private-topic"
kind = "ntfy"
server_env = "NODERA_NTFY_SERVER"
topic_env = "NODERA_NTFY_TOPIC"
token_env = "NODERA_NTFY_TOKEN"
```

[ntfy 발행 API](https://docs.ntfy.sh/publish/#publish-as-json)에 맞춰 서버 루트와 주제 이름을 따로 넣습니다. **읽기 권한이 제한된 주제**에 쓰기 가능한 액세스 토큰을 준비하세요. 토큰으로 발행한다고 해서 다른 사람의 구독이 자동으로 차단되지는 않습니다. 서버 응답의 주제와 메시지 ID를 검사합니다.

## Gotify

```toml
[[channels]]
name = "gotify-phone"
kind = "gotify"
server_env = "NODERA_GOTIFY_SERVER"
token_env = "NODERA_GOTIFY_APP_TOKEN"
```

[Gotify 앱을 등록](https://gotify.net/docs/pushmsg)한 뒤 서버 주소와 앱 토큰을 넣습니다. 주소의 끝에 `/message`를 직접 붙이지 마세요. 토큰은 요청 헤더로만 전송됩니다. 응답의 앱 번호와 알림 번호를 확인합니다.

## Pushover

```toml
[[channels]]
name = "pushover-phone"
kind = "pushover"
token_env = "NODERA_PUSHOVER_APP_TOKEN"
user_key_env = "NODERA_PUSHOVER_USER_KEY"
# device_env = "NODERA_PUSHOVER_DEVICE"
```

[Pushover 애플리케이션](https://pushover.net/api)을 등록한 후 앱 토큰과 사용자 키를 준비하세요. 기기를 지정하지 않으면 계정에 연결된 여러 기기로 전달될 수 있습니다. 잘못된 기기 이름이나 그룹 키 사용 시에도 여러 사람이 받을 수 있으므로 먼저 계정 설정을 확인하세요. 정상 상태와 요청 ID를 함께 검사합니다.

## Pushbullet

```toml
[[channels]]
name = "bullet-phone"
kind = "pushbullet"
token_env = "NODERA_PUSHBULLET_TOKEN"
device_env = "NODERA_PUSHBULLET_DEVICE"
```

[Pushbullet API](https://docs.pushbullet.com/#create-push)의 액세스 토큰과 본인 기기의 `iden`을 지정합니다. 기기 하나를 지정한 메모만 전송합니다. 응답의 대상 기기와 메모 ID를 확인합니다.

## 설정 확인하기

예를 들어 Nextcloud Talk만 점검하려면 다음을 실행하세요. 이 명령은 서버에 접속하지 않습니다. 권한과 실제 서비스의 수신 여부는 전송 후에 확인할 수 있습니다.

```bash
python3 -m nodera share reports/frontier/study --config my-channels.toml --channel talk-room --check
```
