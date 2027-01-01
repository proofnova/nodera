[홈](../README.md) · [계산 전에 공개한 계획](https://github.com/proofnova/nodera/blob/da43fb5eb5b2e422d7ad147fd533d5686823fc15/docs/scalinglaw-protocol.md) · [고정한 학습기](https://github.com/proofnova/nodera/blob/77ff3a67efc3b0e18cd1aa0ca56e07f3c2b533f7/nodera/size_model.py) · [실행별 비교](../reports/scalinglaw/trials.csv) · [전체 결과](../reports/scalinglaw/summary.json)

# 여덟 개의 예시로 다른 집단의 몸무게를 더 잘 예측할 수 있을까?

**새 펭귄 자료에서 평균절대오차가 400.11g에서 357.70g으로 10.60% 줄었습니다.** 다섯 분할에서 모두 개선돼 사전 기준인 전체 5% 이상 감소와 다섯 분할 중 네 곳 이상 개선을 충족했습니다. 100회 중 70회에는 오차가 줄었고 30회에는 늘었습니다.

## 전복에서 배운 점

[이전 실험](adaptation.md)은 나무에서 찾은 식을 통째로 쓸지, 가지고 있는 예시 여덟 개로 새로 찾을지 결정했습니다. 전복 자료에서는 혼자 식을 찾는 쪽보다 오차가 2.84% 컸습니다.

이번에는 전체 크기와 비율을 나눠 생각했습니다. 가로와 세로를 두 배로 키우는 변화와 가로는 그대로 두고 세로만 두 배로 키우는 변화는 다릅니다. 이 둘에 같은 확신을 두지 않아도 됩니다. 첫 학습자가 나무 31그루에서 찾은 지수 2와 1을 전달합니다. 받는 쪽은 두 지수의 합 3을 전체 크기의 출발점으로, 두 번째 지수의 절반 0.5를 모양에 대한 출발점으로 씁니다. 예시를 관측하면서 두 값을 조정합니다.

- 첫 치수를 x, 둘째를 h라고 하면 예측식은 `배율 × x^s × (h/x)^t`입니다. 두 치수를 함께 두 배로 하면 예측값은 2의 s제곱 배, h만 두 배로 하면 2의 t제곱 배가 됩니다.
- 훈련 자료에서 자연로그로 계산한 제곱오차의 합에 `(s−3)² + 0.5(t−0.5)²`를 더해 최소화합니다. 배율은 현지 자료에서 추정합니다.
- 전복 4,175건에서 [설정 32개](../reports/scalinglaw/settings.csv)를 비교한 뒤 선택했습니다. 같은 예시와 시험 대상을 다시 썼을 때 자체 학습보다 오차가 7.28% 작았습니다. 이 숫자는 개발 중 본 결과입니다.

## 처음 평가한 펭귄 자료

첫 치수는 물갈퀴처럼 생긴 날개 길이, 둘째는 부리 길이와 깊이의 기하평균입니다. 두 값 모두 mm입니다. 이 치수는 몸집을 간접적으로 알려 줍니다. 세 종의 개체를 함께 사용했고 종, 연도, 성별, 섬은 학습기에 전달하지 않았습니다.

| 방법 | 펭귄 평균절대오차 | 새 방식이 더 나은 실행 |
| --- | ---: | ---: |
| 예시 여덟 개로 직접 지수 탐색 | 400.11g | 70/100 |
| 나무의 두 지수를 그대로 사용 | 421.59g | 95/100 |
| 기존 방식으로 둘 중 하나를 선택 | 398.94g | 79/100 |
| 제약 없는 로그 선형 회귀 | 412.82g | 71/100 |
| 크기 3, 모양 0.5를 고정하고 배율만 학습 | 360.04g | 63/100 |
| **크기와 모양을 나눠 보정** | **357.70g** | 비교 대상 |

고정한 식과의 차이는 **0.65%**입니다. 10.60% 전체가 학습자 사이의 소통 덕분이라고 볼 수 없습니다. 사람이 같은 출발점을 지정해도 같은 계산을 할 수 있습니다. 다른 연구자가 측정한 새 집단으로 얼마나 잘 이어지는지도 더 확인해야 합니다.

344개 기록 중 필요한 값이 빠진 2개를 제외해 342마리를 평가했습니다. 같은 입력은 한 묶음으로 두고 다섯 부분을 번갈아 가렸습니다. 남은 부분에서 정답이 있는 예시 여덟 개만 뽑아 모든 방법에 똑같이 제공했습니다. 표본을 바꿔 20번 반복했습니다. 6,840개 예측에는 같은 개체가 여러 번 등장합니다. 완전히 새로운 종을 가려 둔 실험은 아닙니다.

## 내 자료로 사용하기

[합성 예시](../examples/size.json)에는 학습용 관측 8건, 독립 검증용 2건, 예측할 입력 2건이 있습니다. 첫 파일은 이전에 만든 적 없는 경로를 사용하세요.

```bash
python3 -m nodera research discover examples/rule-donor.json --export runs/size-rule.json
python3 -m nodera research size examples/size.json --lesson runs/size-rule.json --max-error 0.05
python3 -m nodera research size examples/size.json --lesson runs/size-rule.json --max-error 0.01
```

첫 예측은 약 230.71과 591.08입니다. 별도 검증 예시의 최대 절대 로그 오차는 약 0.0172라서 허용치를 0.01로 정한 경우에는 `abstained`로 보류합니다. 실제 사용에서는 예측을 보기 전에 허용치를 정하세요. 입력은 [수식 전달 형식](transmission.md)을 따르며 서로 독립적으로 변하는 두 양의 치수와 양의 지수 두 개가 필요합니다. 같은 첫 치수끼리 같은 단위를 쓰고 자료마다 열의 의미를 확인하세요. 펭귄 평가는 가리기 전에 여덟 개로만 학습한 성능이며 위 명령의 별도 검증 절차가 점수를 높이지 않았습니다.

## 재현 방법

[펭귄 CSV](https://raw.githubusercontent.com/allisonhorst/palmerpenguins/8957207b78d6ccd1b4654a9dd9c9041b657478ab/inst/extdata/penguins.csv), [전복 원본](https://archive.ics.uci.edu/ml/machine-learning-databases/abalone/abalone.data), [나무 CSV](https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/1dcc2bf5f955cc1224a3e1307256e1fe86b68dae/csv/datasets/trees.csv)를 각각 `penguins.csv`, `abalone.data`, `trees.csv`로 같은 폴더에 저장하세요. 아래 첫 두 명령은 원자료 없이도 실행됩니다.

```bash
python3 -m nodera research audit --progress --check reports
python3 -m unittest tests.test_size_model
python3 tools/study_scalinglaw.py --raw runs/size-raw --check reports/scalinglaw
```

원자료로 재현할 때는 세 파일의 해시와 전복 평가의 이전 네 방법의 점수도 대조합니다. [Palmer Station LTER와 Kristen Gorman의 관측](https://allisonhorst.github.io/palmerpenguins/reference/penguins.html)은 Horst, Hill, Gorman이 정리한 [palmerpenguins](https://doi.org/10.5281/zenodo.3960218)의 CC0 자료입니다. 전복 자료는 Nash, Sellers, Talbot, Cawthorn, Ford의 [UCI Abalone](https://doi.org/10.24432/C55C7W)이며 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)에 따라 가공한 집계만 공개합니다. 나무의 지름과 높이, 부피 정의는 [R trees](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/trees.html)를 따릅니다.
