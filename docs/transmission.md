[홈](../README.md) · [공개 계획](https://github.com/proofnova/nodera/blob/17de897e954f59bc26a3311a17425a4fbb059dd8/docs/transmission-protocol.md) · [고정한 프로그램](https://github.com/proofnova/nodera/commit/e69aaf45c244fde192bb9b77ae0f900a0367dc57) · [64회 내역](../reports/transmission/trials.csv) · [판정](../reports/transmission/summary.json)

# 한 학습자가 찾은 식을 다른 학습자가 써도 될까?

**배율이 달라도 식의 형태가 같으면 첫 시도에 재사용할 수 있었습니다.** 맞지 않는 식은 64회 모두 거절했습니다. 두 경우를 합쳐 검사한 후보 수가 17,314개에서 11,603개로 32.98% 줄었습니다. 이 실험에서는 식의 형태가 정해진 합성 자료를 썼습니다. [실제 나무와 다이아몬드](measurements.md)에서는 맞지 않는 조언에 따른 손실도 나타났습니다.

[한국어 탐색기 내려받기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/transmission/explorer.html) 후 브라우저에서 여세요. **추가 비용이 든 회차 보기**를 누르면 잘못된 조언이 왜 한 번의 검사를 더 필요로 했는지 볼 수 있습니다. 아래쪽에서 **나무 부피 → 2번 분할**을 고르면 실제 오차가 커진 구간이 보입니다. 오프라인으로 동작합니다.

[![후보 검사 횟수 비교와 실험 선택 화면](../assets/transmission.jpg)](../reports/transmission/explorer.html)

## 내 자료가 밖으로 나가지 않는 실습

저장소 루트에서 Python 3.11 이상으로 실행합니다. 첫 번째 명령만 새 파일을 만듭니다. 기존 파일은 덮어쓰지 않습니다.

```bash
python3 -m nodera research discover examples/rule-donor.json --export runs/lesson.json
python3 -m nodera research discover examples/rule-recipient.json --lesson runs/lesson.json
python3 -m nodera research discover examples/rule-mismatch.json --lesson runs/lesson.json
```

1. [첫 학습자](../examples/rule-donor.json)는 `2 × x² × y`를 찾습니다. 공유 파일에는 `{"version": 1, "powers_twice": [4, 2]}`만 들어갑니다. 반 단위 지수를 정수로 주고받기 위해 두 배로 적었습니다. 대상의 측정값이나 배율 2는 보내지 않습니다. 지수 자체도 민감할 수 있으니 전달 전 내용을 확인하세요.
2. [같은 형태](../examples/rule-recipient.json)는 새 자료에서 배율 5를 찾습니다. `peer`가 `accepted`이고 `probes`는 1입니다. 두 예측은 반올림하면 225와 360입니다.
3. [다른 형태](../examples/rule-mismatch.json)는 제안을 거절하고 `3 × x × y²`를 찾습니다. 첫 예측은 우연히 225로 같지만 두 번째는 72입니다. 예시 하나만 맞는다고 규칙이 맞지는 않습니다.

## 내 파일에 적용하기

[예시 JSON](../examples/rule-noisy.json)을 복사하세요. `train`은 식을 찾을 관측 4~2,048개, `validation`은 별도로 남겨 둔 관측 2~2,048개입니다. 한 관측은 `[[입력값들], 결과값]`입니다. `queries`에는 결과가 없는 입력 1~2,048개를 넣습니다. 모든 입력 조합이 서로 달라야 합니다. 입력은 1~3개이고 각 수는 10⁻¹² 이상 10¹² 이하여야 합니다. 각 입력이 독립적으로 달라지는 자료를 준비하세요. 열의 순서와 물리적 의미가 두 곳에서 맞는지 사람이 확인해야 합니다.

| 명령 | 후보를 고르는 방법 | 예측을 보류하는 경우 |
| --- | --- | --- |
| `discover` | 제안을 먼저 시험하고 단순한 식부터 탐색 | 학습과 검증의 최대 절대 로그 오차를 모두 만족하는 식이 없음 |
| `adapt` | 학습 오차와 예시 수로 제안과 자체 학습을 비교 | 선택한 식이 별도 검증 자료의 허용 오차를 초과 |

```bash
python3 -m nodera research adapt examples/rule-noisy.json --lesson runs/lesson.json --max-error 0.05
python3 -m nodera research adapt examples/rule-noisy.json --lesson runs/lesson.json --max-error 0.01
```

최대 오차는 `|ln(예측값 / 관측값)|`입니다. 예시의 검증 오차는 약 0.02134여서 첫 명령은 예측하고 둘째는 `abstained`를 반환합니다. 보류하면 예측 목록이 비고 수식도 저장하지 않습니다. 실제 작업에서는 결과를 보기 전에 허용치를 정하고 성능 평가는 다시 별도 자료로 하세요. [전복 연구](adaptation.md)는 8건만으로 식을 고르는 단계를 평가했습니다. 위 명령은 사용자가 준 검증 자료로 예측 직전에 한 번 더 확인합니다.

## 64회에서 무엇을 셌나요?

두 입력에 각각 −3부터 3까지 0.5 간격의 지수를 붙입니다. 두 지수가 모두 0인 경우를 빼면 168개입니다. 매회 세 학습자가 각자 서로 다른 24개 관측을 받았습니다. 처음 8개로 배율을 정하고 다음 8개로 검토한 뒤 마지막 8개의 답을 가리고 예측했습니다. 허용치는 0.000001입니다.

| 역할 | 따로 탐색 | 공유 후 | 가린 값 중 맞힌 수 |
| --- | ---: | ---: | ---: |
| 식을 전하는 학습자 | 5,806 | 5,806 | 두 조건 모두 512/512 |
| 같은 형태의 식을 받음 | 5,806 | 64 | 두 조건 모두 512/512 |
| 맞지 않는 식을 받음 | 5,702 | 5,733 | 두 조건 모두 512/512 |

잘못된 조언으로 든 검사 31회를 포함해 총 5,711회 절약했습니다. 탐색 횟수와 실제 실행 시간은 다릅니다. 식을 고르는 프로그램과 문제를 만드는 프로그램을 나눠 작성한 뒤, 두 파일이 처음 공개된 커밋 번호로 자료를 생성했습니다. 사람이 정한 수식 범위와 전달 경로 안에서의 결과입니다. 새로운 자연법칙의 발견이나 일반 지능의 수준을 판정할 수 없습니다.

```bash
python3 tools/study_transmission.py --check reports/transmission
python3 tools/build_transfer_view.py --check reports/transmission/explorer.html
python3 -m unittest tests.test_laws tests.test_hidden_worlds tests.test_transmission tests.test_transfer_view
```

실제로 사용하면서 정답을 한 건씩 확인할 수 있다면 [누적 절대오차를 제한하는 방법](safeguard.md)도 확인하세요.
