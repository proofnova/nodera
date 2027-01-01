[홈](../README.md) · [처음 30개 수업](apprentice.md) · [수정 전 계획](https://github.com/proofnova/nodera/blob/9c273b2e5f3dab328bcf8f542ddc68ffebaa5eb9/docs/revision-protocol.md) · [채점 전 코드](https://github.com/proofnova/nodera/tree/4976cfa61a412753bc1eef500b240219fb7cd631/nodera) · [집계](../reports/revision/summary.json) · [문제별 기록](../reports/revision/trials.csv)

# 다음 AI는 실패 다섯 개를 모두 고쳤다

**첫 시도에서 풀었던 25개를 그대로 맞히고, 놓친 다섯 문제의 시험 입력 여덟 개도 모두 맞혔습니다.** 수정 전 정한 기준은 기존 정답을 모두 유지하면서 세 문제 이상을 더 푸는 것이었습니다.

이 실험의 두 시도는 나머지 284문제를 하나도 풀지 못했습니다. 이후 [네 방식으로 예시에서 규칙을 찾는 실험](generalization.md)에서 기존 30개를 지키며 훈련 8개를 더 풀었고 평가에서는 0개였습니다. [새로운 풀이를 쓰게 한 경우](paired.md)는 별도로 집계했습니다.

[수업 탐색기 내려받기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/apprentice/explorer.html) → **실패** → **수업 21** → **정답 보기** 순으로 살펴보세요. 위쪽 선이 어느 모서리로 이어져야 하는지를 두 AI가 다르게 해석했습니다. 원래 오답과 수정한 그림을 함께 볼 수 있습니다.

| 수업 | 첫 시도 | 다음 AI가 시도한 규칙 | 모두 맞힌 시험 입력 |
| --- | --- | --- | ---: |
| 06 · 액자 | 일부 기권 | 맞닿은 타일을 몇 개의 직사각형으로 나눈 뒤 이음새가 맞는 배치를 탐색 | 2/2 |
| 07 · 도미노 | 일부 기권 | 기둥마다 실제 높이를 재고 넘어지는 범위 안에 다음 기둥이 있으면 연쇄 진행 | 2/2 |
| 18 · 막대 | 기권 | 막대의 위아래 길이를 쌍으로 보관해 짝수 높이도 정렬 | 1/1 |
| 21 · 경로 | 오답 | 표시의 행 번호가 홀수인지보다 주대각선에 있는지를 이용해 방향 선택 | 1/1 |
| 30 · 화살표 | 예시 불일치 | 가장자리의 화살표도 찾고 원래 구역을 복원한 뒤 색을 동시에 전달 | 2/2 |

## 두 번의 시도를 구분하는 이유

새 대화에서 작업한 AI 한 개가 다섯 문제의 원래 설명, 실패 유형, 예시와 **시험 입력**을 받았습니다. 문제 이름이나 시험 정답, 기존 코드는 주지 않았습니다. 이미 틀렸다는 정보와 입력 형태는 도움이 될 수 있습니다. 첫 시도의 점수는 여전히 **25/30**이고, **30/30은 이 표본을 수정한 뒤 다시 푼 결과**입니다. 특히 경로처럼 적은 예시로 여러 해석이 가능한 경우, 지금 맞은 풀이도 다른 입력에서 틀릴 수 있습니다.

[선택기](../nodera/revision.py)는 314문제 모두에서 수정한 다섯 규칙을 먼저 시도하고 처음 30개 규칙을 이어서 시도합니다. 어떤 문제에 어떤 수정이 필요한지는 알려 주지 않습니다. 주어진 예시를 모두 맞힌 규칙 중 해당 시험 입력에서 유효한 답을 내는 첫 규칙을 선택합니다. 문제마다 모든 시험 입력의 크기와 칸이 맞아야 성공입니다.

**다른 훈련 문제 197개와 평가 문제 87개에서는 완전히 푼 문제가 없었습니다.** 첫 점수와 후속 점수를 합산하지 않습니다. 두 실험에서 같은 314문제를 사용했습니다. 이 결과로 처음 보는 규칙을 스스로 발견하거나 사람보다 잘 푼다고 결론 내릴 수 없습니다.

## 재현하기

```bash
python3 -m nodera research induce examples/lesson.json --revised
python3 -m nodera research audit --teaching --check reports
python3 -m nodera brief reports/revision --lang ko
python3 tools/study_revision.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/revision
```

마지막 명령에는 [원본 데이터](unseen.md)가 필요합니다. [검산 코드](../tools/study_revision.py)가 예전 예측 기록과 수정용 자료의 해시를 대조하고 두 번째 답을 재생합니다. `criterion_met`은 다섯 문제의 복구와 기존 정답 유지, `transfer_met`은 나머지 문제의 전이를 판단합니다.
