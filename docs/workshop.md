[홈](../README.md) · [추첨과 채점 기준](https://github.com/proofnova/nodera/blob/ace82445aad5dbebdec9f6de62e46ff5f18f215a/docs/workshop-protocol.md) · [고정된 풀이](https://github.com/proofnova/nodera/tree/40e4e0798a647bd0e479590b6462c4ebe7744124/nodera) · [문제별 기록](../reports/workshop/trials.csv) · [집계](../reports/workshop/summary.json)

# AI가 문제마다 새 풀이를 작성한 결과

**무작위로 뽑은 18문제에서 세 AI가 시험 입력 22개를 모두 맞혔습니다.** 같은 문제에서 미리 작성해 둔 [고정 프로그램](generalization.md)은 한 문제를 완전히 풀었습니다. 이전 수업처럼 예시가 작은 문제를 고르지 않았습니다.

| 묶음 | 문제 | 시험 입력 | 고정 프로그램이 완전히 푼 문제 | 별도 코드를 작성해 푼 문제 |
| --- | ---: | ---: | ---: | ---: |
| 훈련 | 9 | 9 | 1 | 9 |
| 평가 | 9 | 13 | 0 | 9 |

[선정 도구](../tools/workshop_packets.py)가 이전 실패 284개를 묶음별로 나눠 계획이 처음 공개된 커밋 값과 각 파일명을 이용해 추첨했습니다. 대화 기록이 없는 AI 세 개가 여섯 문제씩 받았습니다. 각자 **예시와 시험 입력을 모두 보았고**, 시험 정답과 파일 이름, 다른 AI의 코드, 고정 프로그램의 점수는 받지 않았습니다.

[A](../nodera/workshop_a.py)·[B](../nodera/workshop_b.py)·[C](../nodera/workshop_c.py)의 문제별 풀이를 공개한 후 모든 예시를 다시 맞혔는지 확인했습니다. 한 예시라도 틀리면 그 문제의 시험 입력 전체를 실패로 세도록 했습니다. 두 묶음에서 각각 세 문제 이상을 풀어야 한다는 기준을 통과했습니다.

## 어디까지 활용할 수 있나

한 팀이 작성한 규칙을 검토하고 재실행할 수 있습니다. 예를 들어 02번은 사각형별로 바깥에 있는 표식을 세고, 04번은 거울에 닿은 선의 방향을 바꿉니다. 같은 그림에서 [문제별 결과](../reports/workshop/trials.csv)의 `hits`가 `1|1`이면 두 입력을 모두 맞힌 것입니다.

새 모델 호출과 구현 시간이 필요했고, 주어진 문제에 맞춘 프로그램이 18개입니다. `--learn` 명령을 실행한다고 매번 AI가 새 코드를 작성하지는 않습니다. 18개 성적을 284개의 성공률로 확대하거나 고정 프로그램의 점수에 합산할 수 없습니다. 공유 작업 공간에서 역할별로 정보를 제한했습니다. 공개 문제를 모델이 이미 접했을 가능성도 있습니다.

[사람의 첫 답이 어느 범위였는지](bounds.md)는 같은 입력의 사람 기록이 있는 평가 9문제에서만 비교할 수 있었습니다. [후속 검증](blindfold.md)에서는 시험 입력을 보지 않고 별도 평가 문제를 풀었습니다.

## 재현하기

[원자료 준비](unseen.md) 후 [채점 도구](../tools/study_workshop.py)가 추첨과 익명 자료를 재구성하고 이전 예측 기록, 프로그램과 입력 자료의 해시를 확인합니다.

```bash
python3 tools/study_workshop.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/workshop
python3 -m nodera research audit --learning --check reports
```

재현 대상은 공개된 코드의 예측입니다. 새 AI에게 같은 문제를 다시 주면 다른 코드를 만들 수 있습니다.
