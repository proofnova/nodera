[홈](../README.md) · [실험 계획](https://github.com/proofnova/nodera/blob/1f33555edca5a6d16373da2d01a0ace0dd4a97f3/docs/apprentice-protocol.md) · [30개 설명](https://github.com/proofnova/nodera/tree/87b1afe5e49eca113b515a68a84648eb33520460/nodera/lessons) · [채점 전 구현](https://github.com/proofnova/nodera/tree/db275b9e466dc21b52b451acb902edbf80c0b4b6/nodera) · [결과 표](../reports/apprentice/trials.csv) · [다음 AI의 수정](revision.md)

# AI가 글로 가르치고 다른 AI가 따라 해 본 결과

**선생님 AI가 예시를 보고 남긴 글만 읽고, 학생 AI가 이전에 풀지 못한 30문제 중 25문제를 풀었습니다.** 학생은 문제 그림과 정답을 보지 않고 글을 코드로 옮겼습니다. 그 코드를 실행해 처음 보는 시험 입력에 대한 답을 만들었습니다.

[한국어 수업 탐색기 내려받기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/apprentice/explorer.html) 후 저장한 파일을 브라우저에서 여세요. 수업 01의 빛이 두 번째 거울에서 어느 쪽으로 갈지 상상한 뒤 **정답 보기**를 누르세요. **실패**를 고르면 첫 풀이가 어디에서 멈췄고 다음 AI가 어떤 결과를 냈는지 볼 수 있습니다. 화면은 입력을 전송하거나 저장하지 않습니다.

[![거울에 반사되는 빛을 그리는 수업의 예시와 학생 AI의 첫 답](../assets/apprentice.jpg)](../reports/apprentice/explorer.html)

## 글이 전달된 과정을 확인하려면

1. [이전 프로그램](repertoire.md)이 모든 시험 입력을 맞히지 못한 문제 314개에서 출발했습니다. 공개 훈련과 평가 묶음에서 예시의 총 칸 수가 가장 작은 15개씩을 골랐습니다. 작은 예시를 의도적으로 고른 표본입니다.
2. [예시 묶음 생성기](../tools/apprentice_packets.py)가 문제 이름과 시험 입력·정답을 제외했습니다. 선생님 역할의 AI 세 개가 각자 열 문제의 예시만 보고 영어로 풀이를 썼습니다. 30개를 모두 공개한 후 다음 단계로 넘어갔습니다.
3. 대화 이력이 없는 학생 역할의 AI 세 개가 각각 자기 묶음의 **글만** 받아 실행 가능한 규칙으로 바꿨습니다. [A](../nodera/reader_a.py)·[B](../nodera/reader_b.py)·[C](../nodera/reader_c.py)의 풀이를 공개하고 시험을 시작했습니다. 두 역할 모두 시험 정답을 받지 않았습니다.
4. [채점기](../tools/study_apprentice.py)는 예시를 전부 재현한 규칙만 사용했습니다. 314문제의 시험 입력 387개에 대한 예측을 먼저 확정하고, 한 문제에 속한 **모든 입력**에서 첫 답의 크기와 모든 칸이 맞을 때만 성공으로 셌습니다.

| 묶음 | 수업 수 | 예시 전부 재현 | 지정된 풀이로 성공 | 자동 선택으로 성공 | 엉뚱한 규칙을 연결한 대조군 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 공개 훈련 | 15 | 15 | 13 | 13 | 0 |
| 공개 평가 | 15 | 14 | 12 | 12 | 0 |

두 묶음에서 각각 3개 이상 풀어야 하는 사전 기준을 통과했습니다. 선생님과 학생의 조합별로 A는 9개, B는 10개, C는 6개를 풀었습니다. 대조군에는 같은 묶음에서 바로 다음 수업의 규칙을 연결했습니다. 마지막은 처음으로 돌아갑니다.

**자동 선택**은 문제 이름이나 정답을 받지 않습니다. [선택기](../nodera/apprentice.py)는 매번 예시를 모두 통과하고 해당 입력에 답을 낸 규칙 중 번호가 가장 작은 것을 씁니다. 30번은 예시부터 틀렸고 06·07·18번은 시험 입력 일부 또는 전부에서 답을 내지 못했습니다. 21번은 답을 냈지만 경로가 달랐습니다.

## 무엇이 전달되지 않았나

선생님이 예시를 보지 않은 **다른 문제에서는 훈련 0/197, 평가 0/87**이었습니다. 해당 문제의 예시를 전부 통과한 규칙 자체가 없었습니다. 후보를 세 개까지 허용해도 결과는 같았습니다. 새 유형을 풀려면 어떤 규칙들을 결합해야 할지 스스로 찾아내는 일이 남습니다.

여섯 역할은 같은 환경에서 분리된 대화를 사용했습니다. 서로 다른 모델 여섯 종을 비교하거나 물리적 격리를 보장한 실험이 아닙니다. 공개 자료가 모델 훈련에 이미 포함됐을 가능성도 있습니다. 글이 없는 단독 AI와 비교하지 않았으므로 협업으로 인한 향상 폭은 알 수 없습니다. 새로 AI에게 글과 코드를 쓰게 하면 지금과 다른 결과가 나올 수 있습니다.

## 직접 해 보기

```bash
python3 -m nodera research lessons
python3 -m nodera research induce examples/lesson.json --apprentice
python3 -m nodera research audit --teaching --check reports
python3 -m nodera brief reports/apprentice --lang ko
```

[연습 파일](../examples/lesson.json)의 `query`를 바꿔 보세요. 기본 예제에서는 03번 규칙이 각 행의 신호 색과 빈칸을 서로 바꿉니다. 제안은 정답 인증이 아닙니다. 감사 명령은 공개 집계표의 해시와 숫자를 대조합니다.

원자료로 다시 풀려면 [고정된 두 자료의 준비 방법](unseen.md)을 따르세요. 탐색기에는 [ARC-AGI-2 원본](https://github.com/arcprize/ARC-AGI-2/tree/f3283f727488ad98fe575ea6a5ac981e4a188e49)의 예시 일부와 시험 입력·정답을 다시 그렸습니다. 원본 저장소 최상위의 `LICENSE`를 `runs/arc2/LICENSE`에 복사하세요. 탐색기 하단에서 출처와 Apache 2.0 전문을 읽을 수 있습니다.

```bash
python3 tools/study_apprentice.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/apprentice
python3 tools/build_apprentice_view.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --license runs/arc2/LICENSE --check reports/apprentice/explorer.html
```

[전체 집계](../reports/apprentice/summary.json)에서 `criterion_met`은 30개 수업의 전달 결과, `transfer_met`은 그 밖의 284문제에 대한 결과입니다. [다음 AI가 실패를 수정한 기록](revision.md)은 별도로 남겼습니다.
