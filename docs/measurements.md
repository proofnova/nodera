[홈](../README.md) · [채점 전에 공개한 기준](https://github.com/proofnova/nodera/blob/17de897e954f59bc26a3311a17425a4fbb059dd8/docs/measurements-protocol.md) · [고정한 학습기](https://github.com/proofnova/nodera/blob/e69aaf45c244fde192bb9b77ae0f900a0367dc57/nodera/laws.py) · [분할별 오차](../reports/measurements/trials.csv) · [전체 판정](../reports/measurements/summary.json)

# 나무에서 배운 식을 다이아몬드에도 쓸 수 있을까?

**같은 학습기로 두 자료를 따로 학습하면 두 곳 모두 선형 회귀보다 오차가 작았습니다. 다른 자료에서 배운 지수를 그대로 쓰는 실험은 한 방향에서만 기준을 통과했습니다.**

다이아몬드에서 배운 식으로 나무 부피를 계산하자 자체 학습보다 평균 오차가 **26.77%** 늘었습니다. 반대로 나무에서 배운 식을 다이아몬드에 적용하면 오차가 **0.58%** 늘었습니다. 사전 기준은 두 방향 모두 선형 회귀보다 오차가 작고 자체 학습 대비 증가율이 10% 이하여야 한다는 것이었습니다.

## 가려 둔 측정값을 얼마나 잘 맞혔나요?

각 행의 예측값과 실측값 차이에 절댓값을 취해 평균했습니다. 숫자가 작을수록 잘 맞습니다. 두 자료의 단위가 다르므로 같은 행 안에서 읽어 주세요.

| 예측 대상 | 평가한 행 | 자체 학습 | 다른 자료의 지수 | 선형 회귀 | 연속 지수 회귀 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 목재 부피(세제곱피트) | 31 | **1.94649** | 2.46755 | 3.40354 | 2.03608 |
| 다이아몬드 무게(캐럿) | 53,920 | 0.013438 | 0.013516 | 0.073830 | **0.012360** |

**다이아몬드에서는 연속 지수 회귀가 가장 정확했습니다.** 이 방법은 지수를 0.5 간격으로 제한하지 않고 로그로 바꾼 입력과 목표에 회귀식을 맞춥니다. 이 결과에서 자체 학습이 두 자료 모두에서 앞선 비교 대상은 원 단위의 선형 회귀입니다.

- [R의 검은벚나무 자료](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/trees.html)에서 줄기 지름과 나무 높이로 목재 부피를 구했습니다. 열 이름이 `Girth`인 값은 실제로 지름입니다. 31개 행 모두를 사용했고 서로 다른 입력 조합은 29개였습니다.
- [ggplot2의 다이아몬드 자료](https://ggplot2.tidyverse.org/reference/diamonds.html)에서는 가로와 세로의 평균, 깊이로 무게를 구했습니다. 53,940개 중 길이가 하나라도 0 이하인 20개를 제외했습니다. 양수인 극단값과 같은 치수가 반복된 행은 모두 남겼습니다. 서로 다른 입력 조합은 18,136개였습니다.

같은 입력은 한 묶음으로 두고 묶음을 다섯 부분으로 나눴습니다. 한 부분의 목표값을 가리고 나머지 네 부분으로 학습했습니다. 가릴 부분을 바꿔 모든 행을 한 번씩 평가했습니다. 각 자료의 전체 오차는 다섯 부분의 절대오차 합을 전체 행 수로 나눈 값입니다.

## 왜 두 방향의 결과가 달랐나요?

학습기는 두 입력을 각각 몇 제곱한 뒤 곱할지 고릅니다. 사람이 두 자료의 입력 순서를 정하고 지수 후보를 −3부터 3까지 0.5 간격으로 정했습니다. 자체 학습은 지수 두 개와 배율을 모두 맞춥니다. 전이할 때는 상대 자료의 학습 부분에서 정한 지수 두 개만 받아오고, 대상 자료의 학습 부분에서 배율을 다시 구합니다.

다섯 번 중 네 번은 양쪽이 똑같이 **첫 입력의 제곱 × 두 번째 입력**을 골랐습니다. 이때 전이와 자체 학습의 예측은 같습니다. 나머지 한 번인 [분할 번호 2](../reports/measurements/trials.csv)에서만 차이가 났습니다.

| 분할 번호 2의 평가 대상 | 자체 학습의 지수 | 상대 자료의 지수 | 자체 학습 오차 | 전이 오차 |
| --- | --- | --- | ---: | ---: |
| 나무 7개 | (2, 1) | (1.5, 1.5) | 2.99175 | 5.29928 |
| 다이아몬드 11,060개 | (1.5, 1.5) | (2, 1) | 0.012329 | 0.012709 |

나무 표본은 특히 작습니다. 두 자료의 전체 전이 차이가 한 분할에서 나왔으므로 다른 모집단에서도 한 방향이 더 낫다고 판단할 수 없습니다. 사람이 입력을 정했고 대상 자료에서 배율도 맞췄습니다. 새 분야에서 필요한 변수를 스스로 찾거나 자료 없이 곧바로 예측하는 능력은 평가하지 않았습니다.

## 별도 계산 점검에서 케플러의 지수가 나왔나요?

[NASA/JPL 표](https://ssd.jpl.nasa.gov/sats/elem/)에서 위성의 궤도 긴반지름과 공전 주기의 절댓값을 한 행성씩 모아 같은 학습기로 지수를 구했습니다. 네 행성 모두 케플러 제3법칙과 같은 **1.5**를 골랐습니다.

| 행성 | 표의 행 수 | 고유 위성 코드 | 지수 | 적합 평균절대오차(일) |
| --- | ---: | ---: | ---: | ---: |
| 목성 | 115 | 115 | 1.5 | 0.10790 |
| 토성 | 292 | 292 | 1.5 | 0.08195 |
| 천왕성 | 30 | 29 | 1.5 | 0.11033 |
| 해왕성 | 16 | 16 | 1.5 | 0.92344 |

천왕성 위성 퍼크(코드 715)는 원표에 서로 다른 수치로 두 번 나와 두 행을 모두 유지했습니다. [보존한 네 열](../reports/measurements/satellites.csv)에는 총 453개 행과 452개 고유 코드가 있습니다. JPL의 평균 궤도 요소는 수치 궤도에 맞춰 얻은 값입니다. 모든 행으로 식을 맞추고 그 행의 오차를 구했으므로 새 관측의 예측 성능으로 해석할 수 없습니다.

## 다시 계산하기

저장소 최상위에서 Python 3.11 이상으로 다음 명령을 실행합니다. 인터넷 연결 없이 공개 집계의 분할별 행 수, 지수 전달 방향, 오차와 판정을 검산하고 위성 표에서 지수를 다시 구합니다.

```bash
python3 -c 'from nodera.measurements import verify; print(verify("reports"))'
python3 -m unittest tests.test_measurements
```

두 자료의 학습부터 재현하려면 Vincent Arel-Bundock의 Rdatasets에서 고정한 [trees.csv](https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/1dcc2bf5f955cc1224a3e1307256e1fe86b68dae/csv/datasets/trees.csv)와 [diamonds.csv](https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/1dcc2bf5f955cc1224a3e1307256e1fe86b68dae/csv/ggplot2/diamonds.csv)를 `runs/measurements-raw/`에 저장합니다. 아래 명령은 저장소에 있는 JPL 자료 네 열을 사용합니다.

```bash
python3 tools/study_measurements.py --raw runs/measurements-raw \
  --projection reports/measurements/satellites.csv --check reports/measurements
```

원본 JPL HTML이 있다면 같은 폴더에 `satellites.html`로 저장하고 `--projection reports/measurements/satellites.csv`를 생략합니다. [재현 프로그램](../tools/study_measurements.py)은 원본 해시가 바뀌면 중단합니다. 새 결과 폴더를 만들려면 `--check reports/measurements` 대신 `--out runs/measurements-replay`를 사용합니다. 분할별 오차는 유효숫자 12자리로 저장하고 반올림 전후 판정이 같은지 확인합니다.
