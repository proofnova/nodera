[홈](../README.md) · [채점 전 기준](deliberate-protocol.md) · [고정한 풀이](https://github.com/proofnova/nodera/tree/b402f1e2be60a8f8c2de0e877357c8876c113996/nodera) · [문제별 채점표](../reports/deliberate/trials.csv) · [판정과 근거](../reports/deliberate/summary.json)

# 기존 답이 있어도 다른 풀이를 들어보면 어떨까?

**새로 평가한 두 묶음 모두 정답이 늘었습니다.** 답이 없을 때만 다른 풀이를 부르던 방식과 비교하면 한 줄 그림은 158개, 작은 격자는 2개 더 맞혔습니다. 두 묶음에서 처음 맞았다가 틀린 문제도 3개 있었습니다.

| 평가 대상 | 이전 프로그램 | 기권할 때만 추가 | 함께 검토 | 함께 검토하며 고침 · 잃음 |
| --- | ---: | ---: | ---: | ---: |
| 한 줄, 최대 30칸 | 431/615 | 432/615 | **590/615** | 159 · 1 |
| 5×5 격자 | 69/149 | 69/149 | **71/149** | 4 · 2 |
| 긴 한 줄, 31~93칸 | 지원 안 함 | 지원 안 함 | **232/286** | 비교 불가 |

한 줄 615개에서는 오답이 25개 남았습니다. 작은 격자에서는 71개를 맞히고 71개를 틀렸고, 7개는 답을 내지 않았습니다. 긴 문제에는 비교할 수 있는 이전 방식이 없어 승리로 세지 않았습니다. 기권도 실패로 셌습니다.

## 직접 비교해 보기

```bash
python3 -m nodera research induce examples/review.json --review
```

[예제](../examples/review.json)의 색칠된 칸은 오른쪽으로 한 칸 움직입니다. 여러 풀이에서 어떤 답을 냈는지 `proposals`로 확인할 수 있습니다. `previous`는 [기존 방식](concepts.md)의 답, `fallback`은 기존 방식이 기권할 때만 한 줄 풀이를 추가한 답, `review`는 검토 후 답입니다. `supporting_methods`에 같은 답을 낸 방법이, `changed`에 검토로 두 번째 답이 바뀌었는지가 표시됩니다.

프로그램은 예시와 시험 입력만 받습니다. 색이 이어지는 구간, 물체 이동, 물체 구조, 공간 규칙, 이전 AI가 남긴 규칙을 사용합니다. 방법별 첫 제안을 한 표로 세고, 답을 내지 못한 방법은 빼고 가장 많이 나온 격자를 택합니다.

- 한 줄이면 구간, 이동, 구조, 공간, 이전 규칙 순으로 동률을 풉니다.
- 두 줄 이상이면 이동, 구간, 구조, 이전 규칙, 공간 순입니다.
- 30칸보다 긴 한 줄이면 [구간 규칙](../nodera/strips.py)만 시도합니다. 최대 128칸까지 입력할 수 있습니다.

여러 풀이에 공통된 가정이 있을 수 있습니다. 찬성한 방법 수가 정답일 확률은 아닙니다. 기존 방식은 유지되며 사용자가 `--review`를 지정할 때만 이 검토를 실행합니다.

## 같은 기준으로 다시 본 160문제

[첫 시험](concepts.md)에서 32문제를 푼 뒤 고른 후속 방식입니다. 이전에 냈던 후보들의 순서와 세부 결과를 다시 확인하고 같은 480개 그림에 적용했습니다.

**새로 6문제를 풀었고 기존에 풀었던 5문제를 놓쳤습니다.** 32개가 33개로 늘었지만 세 문제 이상 순증하고 기존 입력 정답을 모두 지키라는 조건에 미달했습니다. 그림 단위로는 정답이 185개에서 188개로 늘었고 14개를 고쳤으며 11개를 잃었습니다. 이 결과는 새 자료에서의 주 평가와 따로 발표합니다.

## 재현과 출처

[1D-ARC 연구진의 자료](https://github.com/khalil-research/1D-ARC/tree/1e74dc4cb4c58d8160e1fbd0ba638eb745f37147/dataset)와 [논문](https://arxiv.org/abs/2305.18354), [Kim 등의 Mini-ARC](https://github.com/ksb21ST/Mini-ARC/tree/792d082c40d496f2f106f63fa7125bb115c8230b/data/MiniARC)와 [논문](https://openreview.net/forum?id=F4RNpByoqP)을 참고했습니다. 고정한 폴더에 실제로 있는 파일은 901개와 149개입니다. 두 폴더의 모든 문제를 사용했습니다. 사람의 풀이 이력은 읽지 않습니다. 시범 예시와 시험 입력이 같은 문제가 이전 두 ARC 자료와 ConceptARC에 없는지 확인했습니다.

[이전 자료와 ConceptARC 준비](concepts.md) 후 다음을 실행하세요.

```bash
git clone https://github.com/khalil-research/1D-ARC.git runs/linear
git -C runs/linear switch --detach 1e74dc4cb4c58d8160e1fbd0ba638eb745f37147
git clone https://github.com/ksb21ST/Mini-ARC.git runs/mini
git -C runs/mini switch --detach 792d082c40d496f2f106f63fa7125bb115c8230b
python3 tools/study_deliberate.py --training runs/arc/training --evaluation runs/arc/evaluation \
  --arc2 runs/arc2 --corpus runs/concept/corpus --linear runs/linear/dataset \
  --mini runs/mini/data/MiniARC --jobs 4 --programs-commit b402f1e2be60a8f8c2de0e877357c8876c113996 \
  --check reports/deliberate
```

[채점 프로그램](../tools/study_deliberate.py)은 모든 예측을 모은 뒤에만 정답과 대조합니다. 공개 문제에 대한 비교이며 사람이 직접 풀었을 때의 점수나 다른 분야에서의 효과는 알 수 없습니다.
