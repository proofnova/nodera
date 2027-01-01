[홈](../README.md) · [사전 계획](https://github.com/proofnova/nodera/blob/ace82445aad5dbebdec9f6de62e46ff5f18f215a/docs/generalization-protocol.md) · [코드 고정 시점](https://github.com/proofnova/nodera/tree/3dc35887de51579ad5369fc10be0d8d5aea92dfc/nodera) · [결과 표](../reports/generalization/trials.csv) · [집계](../reports/generalization/summary.json)

# 배운 적 없는 문제에서도 규칙을 찾았을까?

**고정 프로그램이 이전에 풀지 못한 훈련 문제 8개를 풀었습니다. 평가에서는 성공이 없었습니다.** 두 묶음 모두 한 문제 이상 풀고 기존 정답 30개를 유지해야 했으므로 전체 기준은 미달입니다.

| [이전 단계](revision.md)에서 남은 문제 | 모든 입력에 답을 제안 | 모든 첫 답이 정답 | 입력마다 후보 세 개까지 허용 |
| --- | ---: | ---: | ---: |
| 공개 훈련 197문제 | 71 | **8** | 9 |
| 공개 평가 87문제 | 11 | **0** | 0 |

시험 입력이 두 개라면 둘 다 맞아야 한 문제를 푼 것으로 셉니다. 기존에 풀었던 수업 30개는 전부 유지했고 표의 분모에서 제외했습니다. 표의 284개는 개발할 때 그림을 보지 않았지만 이전 풀이가 실패한 공개 문제라는 사실을 알고 있었습니다.

이후 [다른 AI의 풀이를 물려받은 프로그램](inheritance.md)은 이미 작업했던 평가 33개를 해결했습니다. 남겨 둔 54개에서는 고정 프로그램이 새로 푼 문제가 없었습니다. [문제마다 새로 작성한 코드](remaining.md)의 결과와 구분해 읽어 주세요.

## 작동 원리

도구에 문제 번호 대신 입력과 출력의 예시, 새 입력 하나를 줍니다. 기존 수업에 맞는 풀이가 있으면 그 답을 유지하고, 없으면 네 방식이 각자 현재 예시를 설명하는 규칙을 찾습니다. 학습한 규칙은 다음 문제에 자동으로 이어지지 않습니다.

| 방식 | 찾아보는 규칙 | 훈련에서 단독 첫 답으로 해결 |
| --- | --- | ---: |
| [구획](../nodera/panel_learner.py) | 그림을 나눈 뒤 각 조각의 대표색, 무늬, 겹침에서 출력 복원 | 0 |
| [무늬](../nodera/motif_learner.py) | 반복되는 모양과 대칭의 일부를 이용해 가려진 곳 복원 | 2 |
| [도형](../nodera/object_learner.py) | 연결된 도형의 넓이와 위치를 비교해 추출하거나 다시 칠하기 | 1 |
| [칸](../nodera/cell_learner.py) | 주변 색과 방향, 모서리까지의 관계를 조건으로 한 칸의 색 결정 | 7 |

여러 방식이 같은 문제를 풀 수도 있습니다. [선택기](../nodera/generalization.py)는 한 방식에서 같은 그림에 두 표를 줄 수 없게 합니다. 동점이면 먼저 제안된 순위, 이어서 표에 나온 방식 순서를 따릅니다. 네 방식 모두 예시와 맞는 답을 찾지 못하면 기권합니다. 이 기록은 새 풀이가 맞을 확률을 제공하지 않습니다.

## 직접 사용하기

```bash
python3 -m nodera research induce examples/panel-question.json --learn
python3 -m nodera research audit --learning --check reports
python3 -m nodera brief reports/generalization --lang ko
```

[연습 파일](../examples/panel-question.json)은 같은 색의 가로 두 칸, 세로 두 칸을 한 칸으로 줄이는 예시입니다. `query`를 바꿔 새 그림에서 동작을 확인하세요. `voters`는 그 답을 제안한 방식입니다. 예시를 완벽하게 설명해도 새 입력에서는 틀릴 수 있습니다.

[원자료 준비](unseen.md) 후 다음 명령으로 작업자 수를 바꿔 재현할 수 있습니다. [채점기](../tools/study_generalization.py)는 314문제의 387개 시험 입력에서 예측을 먼저 확정하고 이전 기록의 해시와 새 판정을 대조합니다.

```bash
python3 tools/study_generalization.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/generalization
```

[같은 문제를 AI에게 맡긴 실험](workshop.md)에서는 새 코드를 쓰는 비용이 추가됩니다. [사람의 기록과 대조한 결과](bounds.md)는 문제 단위의 완전한 성공과 별도로 입력별 성과를 측정했습니다.
