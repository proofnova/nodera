[홈](../README.md) · [첫 세계 열기](guide.ko.md) · [채널별 설정](channels.md) · [MCP와 HTTP 연결](gateway.md) · [PostgreSQL](postgres.md)

# NODERA 발견 소식 읽고 나누기

**[예제 받은편지함 내려받기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/human/index.html)** · [저장소 안의 HTML 파일](../reports/human/index.html)

파일을 내려받아 브라우저에서 여세요. 코드가 보이면 파일 이름을 `index.html`로 저장한 뒤 다시 열어 보세요. 예제에는 실험 여덟 가지가 한국어와 영어로 들어 있습니다. 파일 하나만 있으면 설치나 로그인 없이 읽을 수 있습니다.

**가상 머신과 사람 비교 결과**를 한꺼번에 받은편지함에 넣을 수 있습니다. 첫 분산 실험의 미달, 후속 실험의 통과, 고정 그림 프로그램과 에이전트의 차이도 함께 전달합니다.

```bash
python3 -m nodera share reports/fleet reports/sustained reports/socketpool reports/decisions reports/reasoning --lang ko --inbox runs/verification
python3 -m nodera inbox --inbox runs/verification
```

**네 작업자의 실험과 사람의 경로 기록, 제조업 예측**을 한국어로 읽으려면 아래 명령을 실행하세요. 영어를 원하면 `--lang en`을 쓰세요. 성공과 미달을 함께 전달합니다. 비공개 실험 등록부와 개인 응답은 공유 대상에서 제외합니다.

```bash
python3 -m nodera share reports/workers reports/batches reports/circuits reports/replication --lang ko --inbox runs/cooperation
python3 -m nodera inbox --inbox runs/cooperation
```

**이전 검증 다섯 건을 공유하기 전**에 다음 명령으로 받은편지함에서 먼저 읽을 수 있습니다. 뒤의 두 예측 연구는 목표 시점과 기준이 다릅니다. [40년 비교](vintages.md)와 [전문가 전망](outlook.md)의 표를 함께 살펴보세요.

```bash
python3 -m nodera share reports/elapsed reports/frontierclock reports/scalinglaw reports/vintages reports/outlook --lang ko --inbox runs/latest-news
python3 -m nodera inbox --inbox runs/latest-news
```

**수식을 공유한 실험과 사람이 받은 도움**을 함께 읽으려면 아래 명령으로 한국어 해설 네 건을 저장하세요. 영어로 읽으려면 `--lang en`을 지정하세요. 외부로 발송할 필요가 없습니다. 보고서에 등록된 요약의 해시를 대조하며 원자료와 참여 기록은 가져오지 않습니다.

```bash
python3 -m nodera share reports/transmission reports/measurements reports/adaptation reports/tutoring --lang ko --inbox runs/transfer-news
python3 -m nodera inbox --inbox runs/transfer-news
```

**결과가 엇갈릴 때** [기존 답을 유지한 시험](concepts.md)과 [바꿀 수 있도록 한 시험](deliberate.md)을 함께 읽어 보세요. 아래 명령은 개인 응답이나 가린 값 없이 한글 해설 네 건만 로컬에 저장합니다.

```bash
python3 -m nodera share reports/advice reports/strings reports/concepts reports/deliberate --lang ko --inbox runs/review
python3 -m nodera inbox --inbox runs/review
```

**후속 연구를 공유할 때** 첫 시도와 피드백을 받은 결과를 함께 보내면 사람들이 두 점수의 차이를 이해할 수 있습니다. 다음 명령은 여섯 건의 연구를 지정한 로컬 받은편지함에 저장합니다. `--lang en`으로 바꾸면 영문 해설이 생성됩니다. 경로 해설은 등록한 계산 결과를 설명하고, 나중에 확인한 [기하학적 증명](tours.md)은 별도로 제공합니다.

```bash
python3 -m nodera share reports/inheritance reports/skills reports/ensemble reports/tours reports/remaining reports/reconsider --lang ko --inbox runs/progress
python3 -m nodera inbox --inbox runs/progress
```

**같은 문제를 두 AI 팀이 어떻게 풀었는지** [비교 화면](paired.md)에서 확인한 뒤 두 결과를 함께 읽어 보세요. 아래 명령은 한국어와 영어 해설을 만들고, 외부 채널을 지정하지 않은 로컬 받은편지함에 두 실험을 저장합니다. 그림과 개별 방문 기록은 브리핑에 넣지 않습니다.

```bash
python3 -m nodera brief reports/blindfold --lang ko
python3 -m nodera brief reports/paired --lang en
python3 -m nodera share reports/blindfold reports/paired --lang ko --inbox runs/comparison
python3 -m nodera inbox --inbox runs/comparison
```

[내 실험으로 시작하기](#내-실험을-브리핑으로-만들기) · [외부 채널 연결하기](#외부-채널을-연결하려면) · [자동화](#실험이-끝날-때-자동으로-받기) · [발송 문제 해결](#전송이-멈췄을-때)

![NODERA 발견 소식 화면. 왼쪽에 실험 목록, 가운데에 도구 공유 실험의 결과와 근거, 오른쪽에 세대별 기록이 보입니다.](../assets/messenger.jpg)

## 먼저 두 소식을 비교해 보세요

“다른 팀이 만든 도구를 가져다 쓸 수 있으면 과제를 더 많이 풀까?”라는 질문으로 시작해 보세요.

1. 첫 번째 **도구 발명** 소식을 엽니다. 12세대가 끝났을 때 공유한 쪽은 그림 변환 과제 64개 중 **59개**, 자기 문명의 도구만 이어받은 쪽은 **38개**를 풀었습니다.
2. 화면 아래에서 **한계는?** 버튼을 누르세요. 한 번의 실험에서 21개 차이가 났다는 사실만으로 다른 출발점에서도 같은 결과가 나올지는 알 수 없습니다.
3. **여러 출발점에서 비교한 발명 성과**를 엽니다. 시작 조건을 32개로 늘리자 공유한 쪽이 앞선 경우가 28번, 뒤진 경우가 4번이었습니다. 평균 차이는 10.47개였습니다.

수업에서는 첫 소식의 **세부 기록**을 열고 `1세대`와 `2세대`를 차례로 눌러 언제 격차가 생겼는지 찾아보세요. 팀 회의에서는 “도구를 공유하자”는 제안에 “작업 시간을 똑같이 주고, 공유한 쪽이 뒤진 경우도 따로 살피자”는 평가 방법을 붙여 볼 수 있습니다. 이 수치는 [그림 변환 실험](frontier.md)에서 나온 결과입니다. 실제 팀의 생산성은 별도로 측정해야 합니다.

### 화면에서 할 수 있는 일

- **받은 소식**에서 제목과 요약을 검색하세요. **세부 기록**에서는 세대, 도구, 항목별 설명을 검색할 수 있습니다. 작은 화면에서는 **소식 목록**과 **세부 기록** 버튼으로 이동합니다.
- **근거 보기**, **어디에 쓸까요?**, **다음 실험은?** 버튼을 누르거나 질문 칸에 `3세대`, `근거`, `주의할 점` 중 하나를 입력하세요. 선택한 브리핑에 들어 있는 문장과 숫자에서 답을 찾습니다. 새 실험을 실행하거나 외부 AI에 질문을 보내지 않습니다.
- **나중에 읽기**로 표시한 항목은 **저장한 소식**에서 찾을 수 있습니다. 브라우저가 로컬 저장을 차단하면 표시가 현재 탭에서만 유지됩니다. 질문과 답은 새로고침하거나 탭을 닫으면 사라집니다.
- **요약 복사**를 누르면 짧은 설명과 등록한 공개 링크를 복사합니다. 복사가 차단되면 표시되는 문구를 직접 복사하세요. **공개 자료 열기**는 인터넷 주소를 여는 동작입니다.
- 언어 메뉴에는 파일 안에 있는 언어만 표시됩니다. 같은 실험을 두 언어로 읽으려면 각 언어로 한 번씩 저장합니다.

### 친구에게 한 건만 공유하기

1. 원하는 소식을 열고 제목 옆 초록색 **공유** 버튼을 누릅니다. 휴대폰에서는 세 점이 선으로 연결된 아이콘입니다.
2. 미리보기에서 전달할 요약과 공개 링크를 확인하세요. 개인 질문, 다른 소식, 상세 기록 전체가 함께 넘어가지는 않습니다.
3. **앱으로 공유**를 누른 뒤 기기의 공유 메뉴에서 메신저와 상대를 고릅니다. 받을 사람과 내용을 확인한 후 해당 앱에서 전송하세요.
4. **Signal, 개인용 WeChat, iMessage, 문자 메시지** 등 보내려는 앱이 안 보이거나 공유 메뉴를 열 수 없다면 **복사** 후 대화창에 붙여넣거나 **TXT 저장** 후 파일을 첨부하세요.

사용할 수 있는 앱은 기기와 브라우저가 제공하는 [Web Share API](https://www.w3.org/TR/web-share/) 지원에 따라 달라집니다. 공유를 취소해도 자동으로 다른 앱에 보내지 않습니다. 기기에서 직접 공유한 내용은 서버의 발송 기록에 남지 않습니다.

> HTML에는 만들 당시의 **최근 소식이 모든 언어를 합쳐 최대 50건** 들어갑니다. 나중에 읽기 표시를 해도 오래된 항목은 다음 사본에서 빠질 수 있습니다. 파일을 다른 사람에게 주면 그 안의 모든 소식과 세부 기록도 함께 전달됩니다. 한 건만 보낼 때는 공유 버튼을 이용하세요.

## 내 실험을 브리핑으로 만들기

[실행 환경을 준비](guide.ko.md)하고 저장소 최상위 폴더에서 시작하세요. 아래 예제는 함께 배포한 실험 결과를 읽으므로 시뮬레이션을 다시 돌릴 필요가 없습니다.

```bash
python3 -m nodera brief reports/frontier/example
python3 -m nodera share reports/frontier/example
python3 -m nodera share reports/frontier/example --lang en
python3 -m nodera inbox --limit 2
```

`brief`는 화면에만 출력합니다. `share`는 기본적으로 내 컴퓨터의 `runs/inbox`에 저장하고, 64자리 소식 ID와 `runs/inbox/index.html` 경로를 출력합니다. **위 명령은 외부 메시지를 발송하지 않습니다.** 같은 내용과 언어, 공개 링크로 다시 저장하면 같은 ID를 쓰므로 중복 항목이 생기지 않습니다.

### 연구 결과를 공유할 때

`python3 -m nodera brief reports/research/learning-record.json --lang ko`로 [연구 결과](research.md)를 확인해 보세요. `research-record.json` 또는 `learning-record.json`에 저장된 관측과 판정을 다시 계산해 승·동점·패 수와 묶음별 판정을 요약합니다. 원문, 개별 관측값, ID와 출처는 전송용 요약에 넣지 않습니다. 계획만 있고 관측이 없으면 공유하지 않습니다. `python3 -m nodera share reports/research/learning-record.json --inbox runs/inbox`로 로컬에서 먼저 읽을 수 있습니다.

### 발표된 연구의 결과와 한계를 함께 전하기

[릴레이 첫 실험과 후속 검증](relay.md), [기온과 허리케인 예측](transfer.md)의 발표본은 아래처럼 읽을 수 있습니다. 공개 목록에 등록된 `summary.json`의 내용과 해시가 일치할 때만 해당 해설을 제공합니다. 각 실험의 원자료 대조는 연결된 실험 안내의 `--check` 명령으로 별도 실행합니다.

```bash
python3 -m nodera brief reports/relay --lang ko
python3 -m nodera brief reports/confirmation --lang en
python3 -m nodera brief reports/transfer --lang ko
python3 -m nodera share reports/confirmation --lang ko --inbox runs/inbox
```

[사람의 공개 기록과 비교한 연구](human.md)도 한영 해설로 볼 수 있습니다. 아래 첫 명령은 화면에만 표시하고 두 번째는 네 해설을 내 받은편지함에 저장합니다. 개인별 응답을 내려받지 않아도 됩니다.

```bash
python3 -m nodera brief reports/induction --lang ko
python3 -m nodera share reports/alphabet reports/panel reports/induction reports/refinement --lang ko --inbox runs/inbox
```

[사람의 답을 바꿨을 때의 득실](partnership.md)과 [네 문제 재도전](synthesis.md)도 한영으로 공유할 수 있습니다. 두 해설에는 개인 응답과 격자를 넣지 않습니다. 아래 명령은 외부 전송 설정 없이 로컬 받은편지함에 저장하는 예입니다.

```bash
python3 -m nodera brief reports/partnership --lang en
python3 -m nodera share reports/partnership reports/synthesis --lang ko --inbox runs/inbox
```

후속 연구의 요약도 읽을 수 있습니다. 아래 두 번째 명령은 [새 그림 400문제](novel.md)와 [외부 문제](unseen.md), [후속 규칙](repertoire.md)의 성과와 한계를 함께 저장합니다. 실제 참여 실험의 개인별 JSON은 공유용 보고서가 아닙니다.

```bash
python3 -m nodera brief reports/council --lang ko
python3 -m nodera share reports/novel reports/unseen reports/repertoire --lang en --inbox runs/inbox
```

[AI 수업](apprentice.md)과 [다음 AI의 수정](revision.md), [사람과 AI의 공동 판단](teaming.md)은 아래처럼 자체 받은편지함에 함께 저장할 수 있습니다. 원본과 일치하는 공개 집계만 사용합니다. 공개 표의 해시가 바뀌면 감사 명령이 중단됩니다.

```bash
python3 -m nodera research audit --teaching --check reports
python3 -m nodera share reports/apprentice reports/revision reports/teaming --lang ko --inbox runs/inbox
```

[전송 조건 모의 시험](consent-study.md)에서는 승인된 요청과 미리보기, 잘못된 설정, 동의 정보가 빠진 경우 등을 비교했습니다. 실제 계정이나 외부 수신처를 쓰지 않고 직접 재현할 수 있습니다.

### 예제 받은편지함에 들어 있는 보고서 여덟 가지

| 궁금한 점 | 예제 입력 파일 |
| --- | --- |
| 물을 나누면 다음 세대 비축량과 각 마을 몫이 어떻게 달라지나요? | [공동체 한 곳의 기록](../reports/commons/example/commons.json) |
| 전체 공급량이 늘었는데도 손해를 본 마을이 있나요? | [공동체 64회 비교](../reports/commons/study/commons-study.csv) |
| 한 세계에서 AI가 어떤 서비스를 썼나요? | [단일 세계와 T18 시연](../reports/t18-summary.json) |
| 기호를 섞어도 예측 결과가 같을까요? | [교류 조건 비교](../reports/reference/comparison.csv) |
| 앞 세대의 규칙과 작품을 물려받으면 어떻게 되나요? | [한 계보의 세대별 기록](../reports/civilization/example/civilization.json) |
| 기호의 뜻이 바뀌어도 이전 지식이 유용했나요? | [여러 계보를 비교한 연구](../reports/civilization/shift/study.csv) |
| 어떤 도구를 조합해 새 도구를 만들었나요? | [한 번의 발명 실험](../reports/frontier/example/frontier.json) |
| 다른 출발점에서도 도구 공유가 유리했나요? | [여러 발명 실험을 비교한 연구](../reports/frontier/study/study.csv) |

여덟 건을 한 번에 저장하려면 다음 명령을 실행하세요. 새로 실행한 단일 세계에서는 `summary.json`을 사용합니다.

```bash
python3 -m nodera share \
  reports/commons/example/commons.json \
  reports/commons/study/commons-study.csv \
  reports/t18-summary.json \
  reports/reference/comparison.csv \
  reports/civilization/example/civilization.json \
  reports/civilization/shift/study.csv \
  reports/frontier/example/frontier.json \
  reports/frontier/study/study.csv
```

공동체 한 곳의 기록은 처음부터 다시 실행한 뒤 해설을 만듭니다. 연구 CSV는 조건별 합계와 짝이 맞는지 확인합니다. [연구 재현](commons.md)으로 원본 시드까지 다시 실험할 수 있습니다.

지원하는 집계 파일이 하나뿐인 폴더는 경로만 주어도 됩니다. 여러 개가 있으면 읽을 파일을 직접 지정하세요. 파일 이름과 형식, 수치의 일관성을 확인하며 JSON은 최대 4 MiB, CSV는 최대 16 MiB까지 읽습니다. 원본 이벤트 로그나 임의의 문서, 심볼릭 링크는 입력으로 받지 않습니다.

### 전체 근거와 지난 소식 찾기

```bash
python3 -m nodera brief reports/civilization/example --format md
python3 -m nodera brief reports/frontier/example --lang en --format json
python3 -m nodera inbox --format jsonl --limit 100
python3 -m nodera inbox --format html
```

짧은 본문은 850자까지입니다. 전체 근거와 세부 항목은 Markdown이나 JSON에서 볼 수 있습니다. `inbox --format jsonl`은 소식 한 건을 한 줄의 CloudEvents JSON으로 출력합니다. 기본 20건, 최대 100건이며 더 오래된 소식은 `--before` 뒤에 마지막으로 본 64자리 ID를 넣어 조회하세요. `--format html`은 최근 50건으로 사본을 다시 만듭니다. 이미 열어 둔 브라우저 탭은 새로고침하세요.

## 외부 채널을 연결하려면

[설정 예제](../examples/channels.toml)에는 32개 연결 유형이 모두 꺼져 있습니다. 카카오톡 두 방식, 기기 알림과 범용 웹훅도 포함한 수치입니다. 저장소 최상위 폴더에 내 설정 파일을 만들고 먼저 로컬 저장을 확인하세요. 같은 이름의 설정 파일이 있다면 그대로 사용하세요.

```bash
if [ ! -e my-channels.toml ]; then cp examples/channels.toml my-channels.toml; fi
python3 -m nodera share reports/frontier/example --config my-channels.toml
python3 -m nodera inbox --config my-channels.toml
```

`my-channels.toml`의 첫 부분에서 저장 위치와 언어를 정합니다. 아래 항목은 첫 `[[channels]]`보다 위에 둡니다.

```toml
language = "ko"
automatic = false
inbox = "runs/inbox"
store = "sqlite"
namespace = "default"
```

- `inbox`의 상대 경로는 **설정 파일이 있는 폴더**를 기준으로 계산합니다. 명령줄의 `--inbox`는 현재 작업 폴더 기준입니다. `--inbox`, `--store`, `--namespace`를 직접 주면 해당 값이 설정 파일보다 우선합니다.
- 여러 사람이 같은 소식을 조회하거나 별도 작업자가 발송을 맡는다면 [PostgreSQL 설정](postgres.md)을 확인하세요. 동일한 데이터베이스와 `namespace`를 쓰면 같은 수신함과 전송 기록을 봅니다. 이름을 나누는 것만으로 접근 권한이 분리되지는 않습니다.
- `url` 또는 `share --url`은 이미 공개된 자료로 연결합니다. 사용자 정보와 쿼리 문자열이 없는 공개 HTTPS 주소를 쓰세요. 이 옵션으로 파일이 업로드되지는 않습니다.

### 보낼 곳 선택하기

[채널별 설정과 권한 안내](channels.md)에서 원하는 항목을 찾아 그 블록의 `enabled`만 `true`로 바꾸세요. `enabled`를 생략하면 켜진 것으로 처리합니다. `name`은 전송 기록에서 대상을 구분하는 이름입니다. 다른 수신처에는 서로 다른 이름을 붙이세요.

| 보낼 곳 | 확인할 점 |
| --- | --- |
| Slack, Microsoft Teams, Discord | 원하는 채널이나 워크플로에 연결된 웹훅 주소를 준비합니다. |
| Telegram | 봇 토큰과 전송 권한이 있는 채팅 ID를 함께 지정합니다. |
| 카카오톡 나와의 채팅 | 사용자 토큰과 앱에 등록한 도메인의 공개 링크가 필요합니다. |
| 카카오톡 친구 | 사용자가 해당 소식의 수신자를 직접 선택하고 `--send`로 전송합니다. 대기열과 자동 발송에서는 제외됩니다. |
| [WhatsApp Business와 Facebook Messenger](social-channels.md) | 수신 앱이 검증한 사용자 요청의 ID와 시간, 수신 동의를 확인합니다. |
| [LINE과 Viber](social-channels.md) | 수신에 동의한 대상과 채널 또는 봇을 연결하세요. |
| [네이버웍스, 카카오워크, 잔디 등](asia-channels.md) | 회사에서 허용한 봇 또는 그룹 웹훅을 설정하세요. |
| [Google Chat, Zoom Team Chat, Webex 등](work-channels.md) | 방이나 채널 한 곳에서 먼저 시험하세요. Matrix는 평문 방만 선택할 수 있습니다. |
| [Nextcloud Talk, ntfy 등](push-channels.md) | 신뢰하는 서버, 기기 또는 주제를 선택하세요. |
| Instagram | 상대가 먼저 메시지를 보낸 대화에 답장합니다. 검증한 수신 기록과 유효한 답장 시간이 필요합니다. |
| 자체 HTTPS 서버 | 세부 근거를 포함한 CloudEvents JSON을 받습니다. 수신 측에서 `source`와 `id`로 중복을 확인하세요. |

`*_env`에는 **환경 변수 이름만** 적습니다. 실제 토큰, 웹훅 주소, 대화 정보는 실행 환경의 비밀 관리 기능으로 전달하세요. 개인 설정 파일과 비밀 값은 Git에 올리지 마세요. 미리보기는 브리핑과 대상 이름을 확인하는 단계입니다. 외부 서비스의 인증이나 최종 수신을 확인하지는 않습니다.

### 설정을 보내기 전에 검사하기

Google Chat을 예로 들면 [연결 가이드](work-channels.md)에 따라 `google-chat-research`를 활성화하고 웹훅 환경 변수를 지정하세요. 아래 명령은 외부에 연결하지 않으며 발송 기록을 남기지 않습니다.

```bash
python3 -m nodera channels
python3 -m nodera share reports/frontier/example --config my-channels.toml --channel google-chat-research --check
```

`valid_locally`가 나오면 요청 형식을 확인한 상태입니다. `missing_or_invalid_env`라면 설정의 변수 이름과 실행 환경의 값을 확인하세요. 권한과 실제 수신은 서비스에서 확인해야 합니다. `--channel`을 반복해 여러 곳을 고를 수 있고, 선택하지 않으면 활성화된 곳을 모두 사용합니다. 이 옵션은 미리보기와 `--send`, `--queue`에도 사용할 수 있습니다.

### 즉시 보내거나 대기열에 넣기

다음 두 방식 중 하나를 선택하세요. **설정에서 켠 모든 발송 대상에 전송을 시도합니다.** 한 곳에서 시험하려면 그곳만 켜세요.

**지금 보내려면** 앞에서 확인한 명령에 `--send`를 추가합니다. 메신저별 길이 제한으로 본문이 더 짧아질 수 있습니다.

```bash
python3 -m nodera share reports/frontier/example --config my-channels.toml --send
python3 -m nodera inbox --config my-channels.toml --format receipts
```

**나중에 보내려면** `--queue`로 등록합니다. `dispatch`는 설정에 있는 채널 중 전송 시점이 된 작업을 최대 100건씩 읽어 처리합니다. 발송 작업자가 이미 실행 중이라면 등록 직후 발송될 수 있습니다. 작업자가 없으면 대기열에 그대로 남습니다.

```bash
python3 -m nodera share reports/frontier/example --config my-channels.toml --queue
python3 -m nodera dispatch --config my-channels.toml
```

대기열을 계속 확인하려면 별도 터미널에서 `python3 -m nodera dispatch --config my-channels.toml --follow`를 실행하세요. `Ctrl+C`로 중단할 수 있습니다. 같은 브리핑도 수신처별로 기록을 따로 남기므로 한 대상의 실패가 다른 대상의 접수 기록을 지우지 않습니다.

## 실험이 끝날 때 자동으로 받기

지원하는 실험이 정상적으로 완료되면 결과 폴더에 `brief.ko.md`와 `brief.en.md`가 생깁니다. 아래 예제는 새 발명 실험의 결과를 수신함에도 저장합니다. 먼저 `automatic = false`인 상태로 확인하세요. `--out`에는 새 폴더를 지정합니다.

```bash
python3 -m nodera frontier --generations 3 --store sqlite \
  --out runs/first-brief --share-config my-channels.toml
python3 -m nodera inbox --config my-channels.toml --limit 1
```

- `automatic = false`면 선택한 언어의 소식을 수신함에만 저장합니다. `true`로 바꾸면 실험이 끝날 때 사용 가능한 활성 채널로 즉시 전송을 시도합니다.
- 매번 같은 설정을 쓰려면 실행 환경의 `NODERA_SHARE_CONFIG`에 설정 파일 경로를 지정합니다. 명령에 `--share-config`를 주면 그 파일이 우선합니다. 일회성 `share`는 이와 별개로 `--send`나 `--queue`를 직접 지정해야 외부 전송을 준비합니다.
- `run`, `t18`, `experiment`, `merge`, `civilization`, `frontier`, `commons`와 지원하는 재개 명령에서 쓸 수 있습니다. 여러 세계를 비교할 때는 최종 집계가 대상입니다. 일시 중지된 실행은 재개할 때도 같은 설정을 지정하세요.
- 브리핑 단계에서 오류가 나도 저장된 실험 결과는 남습니다. 설정을 확인하고 기존 결과 폴더를 `share`에 넘기면 실험을 다시 돌릴 필요가 없습니다.

## 전송이 멈췄을 때

먼저 다음 명령으로 소식 ID, 대상 이름, 전송 시도 횟수와 상태를 확인합니다.

```bash
python3 -m nodera inbox --config my-channels.toml --format receipts --limit 100
```

`--send`와 `--queue`는 채널별 설정과 필수 환경 변수를 먼저 검사합니다. 검사를 통과하지 못한 대상은 터미널에 오류가 표시되고 새 전송 기록이 생기지 않습니다. 다른 대상의 전송은 진행될 수 있습니다. 기록이 없다면 설정을 고친 뒤 같은 소식으로 원래의 `share` 명령을 다시 실행하세요.

| 상태 | 다음에 할 일 |
| --- | --- |
| `queued` | 대기 중입니다. 같은 수신함과 채널 설정으로 `dispatch`를 실행합니다. |
| `sending` | 다른 작업자가 처리 중입니다. 전송 중 작업자가 종료되면 120초 후 다음 확인 때 `unknown`으로 바뀝니다. |
| `sent` | 서비스가 접수했습니다. 사람이 읽었는지는 해당 서비스에서 확인하세요. |
| `retry` | 재시도 시각인 `due`가 지나면 `dispatch`가 다시 시도합니다. `due`는 유닉스 시각을 초 단위로 표시합니다. |
| `failed` | 오류 코드와 권한, 설정을 확인합니다. 재시도 가능한 실패도 총 5회 시도 후에는 자동으로 멈춥니다. |
| `unknown` | 이미 도착했을 수 있습니다. 먼저 실제 수신처에서 확인하세요. 자동 재전송은 하지 않습니다. |

이미 `sent`인 소식은 같은 수신함과 대상 이름으로 다시 보내지 않습니다. `destination_changed`가 출력되면 등록 당시와 현재 수신처 설정이 다른지 확인하세요. 카카오톡 나와의 채팅, Zoom, Gotify, Pushbullet은 토큰을 교체해도 기존 작업의 발송을 막습니다. 새 대상에게 보낼 때는 별도의 이름으로 등록하고 미리보기부터 다시 확인하세요.

**전송 기록에 `failed`로 남은 한 건**을 다시 보내려면 아래 첫 줄의 예시 문구를 64자리 ID로 바꾸고 `engineering`을 대상 이름으로 바꿉니다. 카카오톡 친구에게 보내는 경우에는 [직접 선택 절차](channels.md)를 따르세요.

```bash
EVENT_ID="실제 소식 ID 64자리"
python3 -m nodera dispatch --config my-channels.toml \
  --event "$EVENT_ID" --channel engineering
```

`unknown` 상태에서 실제 수신 여부를 확인한 뒤에도 재전송이 필요하다면 위 단일 건 명령에 `--allow-duplicate`를 추가하세요. **동일한 메시지가 두 번 도착할 수 있습니다.** 자동 발송 성공과 실패를 구분하는 운영 스크립트에서는 종료 코드 `3`도 확인하세요. 일부 대상에 보내지 못했거나 설정을 지정한 브리핑 단계가 실패했을 때 반환할 수 있습니다.

## 다른 앱에서 읽기

[AI 비서와 대시보드 연결 안내](gateway.md)에서 MCP 클라이언트 설정과 인증된 로컬 HTTP 조회 예제를 확인하세요. 두 방식 모두 같은 수신함을 읽습니다. 제목과 요약을 먼저 찾은 뒤 필요한 한 건의 상세 기록만 불러올 수 있습니다. HTTP에서는 Atom 피드, CloudEvents, 한 페이지 단위 이벤트 재생과 OpenAPI 문서도 제공합니다.
