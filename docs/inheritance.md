[홈](../README.md) · [계획](https://github.com/proofnova/nodera/blob/7d0cdea845e0fdcfc478b440f417c124fe08f57f/docs/inheritance-protocol.md) · [고정 프로그램](https://github.com/proofnova/nodera/blob/3bd732b1784202e4367ce37a0f1b7a97c961c7ee/nodera/inheritance.py) · [문제별 채점](../reports/inheritance/trials.csv) · [집계](../reports/inheritance/summary.json)

# 다른 AI가 만든 코드를 물려받으면 무엇을 다시 풀 수 있을까?

**한 프로그램이 314문제 중 79개를 풀었습니다. 이전보다 41개 늘었고 정답을 잃은 문제는 없었습니다.** 증가분은 모두 이전 AI가 이미 풀이를 작성한 문제에서 나왔습니다. 별도로 남겨 둔 242문제에서는 추가 성공이 없었습니다.

| 문제를 고른 기준 | 이전 프로그램 | 풀이를 물려받은 프로그램 | 의미 |
| --- | ---: | ---: | --- |
| 이전 수업 30개 | 30 | 30 | 수업 내용 유지 |
| [첫 팀이 직접 푼 18개](workshop.md) | 1 | 18 | 예시로 기존 코드 찾기 |
| [새 팀이 푼 23개](paired.md) | 0 | 23 | 문제 번호 없이도 재사용 |
| 두 팀이 놓친 05번 | 0 | 1 | 정답을 본 뒤 수정 |
| 남겨 둔 훈련 188개 | 7 | 7 | 새로운 성공 없음 |
| 남겨 둔 평가 54개 | 0 | 0 | 새로운 성공 없음 |

[이전 프로그램](generalization.md)과 같은 묶음으로 보면 수업 이외의 훈련은 8/197에서 16/197, 평가는 0/87에서 33/87로 올랐습니다. 33개 모두 과거에 시험 입력을 보고 개별 코드를 작성했던 문제입니다. 사전에 정한 **재사용 기준은 통과**했고 **다른 문제로의 전이 기준은 미달**했습니다.

## 팀이 배운 규칙을 내 그림에 적용하기

```bash
python3 -m nodera research induce examples/hinge.json --inherit
python3 -m nodera research audit --progress --check reports
```

첫 명령은 예시 세 쌍과 새 입력으로 [경첩 규칙](../examples/hinge.json)을 찾습니다. 출력의 `rule`에서 `repair/hinge`를 찾으세요. 대각선의 첫 칸이 벽에 바로 이어지면 문을 닫고, 한 칸 떨어져 시작하면 열어 둡니다. **05번의 정답을 확인한 후** 만든 수정입니다. [새로 만든 그림](skills.md)으로도 따로 시험했습니다.

[선택기](../nodera/inheritance.py)는 문제 이름이나 정답, 사람 기록을 받지 않습니다. 기존 수업이 답을 내면 우선 사용합니다. 그 밖에는 수정한 경첩 규칙과 두 팀의 프로그램 42개를 고정 순서로 검사합니다. 예시를 모두 맞힌 코드만 새 입력에 답할 수 있습니다. 답이 없으면 이전의 네 가지 학습 방법을 사용합니다. 기권도 오답으로 셌습니다.

## 직접 검산하기

[격자 원본 준비](unseen.md) 후 실행하세요. 387개 입력의 예측이 모인 다음 공식 답과 대조합니다. 프로그램과 과거 결과의 해시도 확인합니다.

```bash
python3 tools/study_inheritance.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/inheritance
```

[남은 평가 54문제](remaining.md)는 개별 프로그램을 새로 작성한 후속 실험에서 다시 다룹니다. 그 결과가 이 표의 0/54를 바꾸지는 않습니다.
