[홈](../README.md) · [채점 전에 공개한 계획과 코드](https://github.com/proofnova/nodera/tree/26e352f729fde974e7c7ea9fd1a66bfd13f1d0b8) · [과제별 결과](../reports/synthesis/trials.csv) · [전체 집계](../reports/synthesis/summary.json)

# 지난번에 모두 놓친 네 문제는 풀렸을까?

**확장판은 네 문제 모두 첫 번째 답을 맞혔습니다.** 네 문제의 예시와 질문을 보고 사람이 규칙을 추가했습니다. 이를 얼마나 넓게 쓸 수 있는지 알아보기 위해, 이번에 처음 채점한 공개 훈련 문제 400개에도 같은 확장판을 적용했습니다. 다섯 문제를 더 풀었지만, 다섯 개 모두 다른 공간 규칙으로 얻은 정답이었습니다.

## 어떤 실패에서 무엇을 배웠나

앞선 [그림 추론 실험](induction.md)의 [400행](../reports/induction/trials.csv) 가운데 `human_three`와 `machine_three`가 모두 0인 행을 전부 뽑았습니다. 사람은 과제별로 관측한 제출 가운데 한 명이라도 세 번 안에 정답을 내면 성공으로 셌습니다. 프로그램에는 정답 피드백 없이 후보를 세 개까지 허용했습니다.

| 이전에 놓친 과제 | 참여한 사람 | 시범 예시에서 찾은 규칙 | 첫 답 |
| --- | ---: | --- | --- |
| [310f3251](https://github.com/fchollet/ARC-AGI/blob/399030444e0ab0cc8b4e199870fb20b863846f34/data/evaluation/310f3251.json) | 7명 | 무늬를 한 칸 옮겨 그림자를 만듭니다. 가장자리를 넘으면 반대편에 이어 붙이고 타일을 반복합니다. | 일치 |
| [79fb03f4](https://github.com/fchollet/ARC-AGI/blob/399030444e0ab0cc8b4e199870fb20b863846f34/data/evaluation/79fb03f4.json) | 6명 | 가장자리에서 시작해 장애물을 만나면 옆으로 돌아갑니다. 막다른 길에 남은 흔적도 그립니다. | 일치 |
| [8719f442](https://github.com/fchollet/ARC-AGI/blob/399030444e0ab0cc8b4e199870fb20b863846f34/data/evaluation/8719f442.json) | 7명 | 가운데 무늬를 크게 그린 뒤 가장자리의 색칠된 칸 바깥에 원래 무늬를 찍습니다. | 일치 |
| [a8610ef7](https://github.com/fchollet/ARC-AGI/blob/399030444e0ab0cc8b4e199870fb20b863846f34/data/evaluation/a8610ef7.json) | 8명 | 그림을 위아래로 뒤집어 포갰을 때 겹치는 칸과 나머지 칸을 다른 색으로 칠합니다. | 일치 |

**원자료의 예외**도 있습니다. `310f3251`에서 성공으로 표시된 사람의 제출 두 건이 공식 목표 그림과 달랐습니다. 사전에 정한 대로 실제 칸을 대조했습니다. 어느 판본이 참가자 화면에 보였는지 확인할 수 없습니다. 이 네 표본만으로 사람의 한계를 판단할 수 없습니다.

규칙을 설계할 때 사용한 자료에는 시범 정답과 시험 입력이 들어 있었습니다. 시험 정답은 가렸지만, 문제 자체가 공개돼 있고 이전 실험에서 실패 여부를 확인했습니다. 특히 우회 규칙에는 막다른 길의 흔적을 지워도 시범 예시와 맞는 경우가 있었습니다. 채점 전 고정한 순서대로 흔적을 남기는 후보를 먼저 냈습니다.

**그림을 돌리거나 색을 바꿔도 될까요?** [사후 변형 검사](variants.md)에서 원본을 포함한 320조건 모두 첫 답이 맞았습니다. 네 문제의 구조를 그대로 유지했으므로 새로운 문제에 대한 검증은 별도로 읽어야 합니다.

## 다른 문제에도 통했나

첫 시험 입력 하나만 사용하는 [사람과의 비교](partnership.md)와 달리, 아래 표에서는 한 문제에 시험 입력이 여러 개면 **각 입력의 첫 답이 전부 맞아야** 정답 한 개입니다. 각 입력에 최대 세 후보를 허용한 결과도 함께 표시했습니다.

| 문제 묶음 | 입력 수 | 기존 첫 답 | 확장 첫 답 | 확장 세 후보 이내 |
| --- | ---: | ---: | ---: | ---: |
| 훈련 앞 200개 | 208 | 35 | 37 | 38 |
| 훈련 뒤 200개 | 208 | 28 | 31 | 31 |
| **훈련 전체 400개** | **416** | **63** | **68** | **69** |
| 기존 평가 중 네 문제를 뺀 396개 | 415 | 24 | 27 | 27 |
| **기존 평가 전체 400개** | **419** | **24** | **31** | **31** |

훈련 앞뒤에서 각각 최소 한 문제씩 늘고 기존 정답을 잃지 않아야 한다는 기준을 충족했습니다. 영역 안팎을 구분해 3개, 무늬를 축소판처럼 반복해 1개, 가로세로로 같은 색을 연결해 1개를 더 풀었습니다. 네 문제에서 얻은 규칙 중 좌우 반사를 이용한 변형은 **기존 평가**의 다른 문제 하나에 도움이 됐습니다. **훈련 400개에서는 네 규칙으로 추가한 정답이 0개**였습니다.

[확장판](../nodera/synthesis.py)은 기존 후보가 있으면 순서까지 보존하고, 답이 없을 때만 [타일](../nodera/tile_rules.py), [겹침과 경로](../nodera/pattern_rules.py), 그 밖의 공간 규칙을 시도합니다. 기존 정답을 잃지 않은 것은 이 설계로 보장됩니다. 확장판이 모든 입력에 답을 낸 문제도 훈련 74개, 기존 평가 33개에 그칩니다.

기존 평가에서 사람의 모든 제출과 확장판의 후보를 모아 정답표로 사후 선택하면 첫 입력 400개에 모두 맞는 답이 하나 이상 있었습니다. **400/400은 정답표를 보고 고를 때의 상한**입니다. 누가 맞을지 미리 알 방법이 필요합니다. 실제로 답을 고르는 [별도 실험](partnership.md)에는 기존 프로그램만 사용했습니다.

## 정답 없이 규칙을 시험해 보기

[작은 예제](../examples/grid-panels.json)에는 가운데 5를 기준으로 양쪽 네 칸이 있습니다. 같은 위치에서 한쪽에만 색이 있으면 7을 쓰고 나머지는 0으로 둡니다. 입력 숫자가 바뀌면 기존 풀이기는 답을 보류합니다. 확장판은 색의 유무를 비교해 `[[7,0,7,0]]`을 제안합니다.

```bash
python3 -m nodera research induce examples/grid-panels.json
python3 -m nodera research induce examples/grid-panels.json --extended
python3 -m nodera research audit --check reports
```

마지막 명령은 개인 기록 없이 공개된 세 표 2,000행을 다시 셉니다. 원자료까지 확인하려면 [ARC-AGI-1 압축 파일](https://github.com/fchollet/ARC-AGI/archive/399030444e0ab0cc8b4e199870fb20b863846f34.zip)의 `data` 아래 두 폴더를 `runs/arc`에 둡니다. [채점 도구](../tools/study_synthesis.py)는 파일과 코드의 해시를 대조하고, 835개 입력의 후보를 모두 만든 뒤에만 정답과 비교합니다. 실행할 때 개인별 제출 기록은 필요 없습니다.

```bash
python3 tools/study_synthesis.py --training runs/arc/training --evaluation runs/arc/evaluation --jobs 4 --check reports/synthesis
python3 -m unittest tests.test_spatial tests.test_pattern_rules tests.test_tile_rules tests.test_study_synthesis
```

`--check reports/synthesis` 대신 `--out runs/new-synthesis`를 쓰면 새 경로에 결과를 저장합니다. CSV의 `_input0` 열은 첫 입력, `coverage`는 모든 입력에서 답을 제시한 과제, `proposed`는 답을 제시한 입력 수입니다. `rule`은 첫 입력에 적용한 첫 규칙입니다. `predictions_sha256`은 입력별로 순서가 있는 확장판 후보 목록 전체를 검산하는 데 씁니다.
