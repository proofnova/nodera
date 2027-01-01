[홈](../README.md) · [다시 풀기 전 등록한 기준](https://github.com/proofnova/nodera/blob/06da15ea65f3f84247cdb516bb4021edaa05ec0c/docs/reconsider-protocol.md) · [고정한 수정 코드](https://github.com/proofnova/nodera/tree/475f7474fc3f3eea256cde5ed809253c766b5765/nodera) · [전체 채점표](../reports/reconsider/trials.csv) · [집계](../reports/reconsider/summary.json)

# 틀린 네 문제를 다른 AI가 고쳤습니다

**첫 시도는 50/54, 한 번의 검토 후에는 54/54입니다.** 시험 그림으로 세면 69/73에서 73/73이 됐습니다. 처음 맞힌 입력은 모두 유지했습니다.

[첫 채점](remaining.md)에서 놓친 네 문제를 전부 골랐습니다. 새 대화에서 검토를 맡은 AI 세 개에게 예시와 시험 입력, 이전 예측, 입력마다 그 예측이 맞았는지를 제공했습니다. 새 작성자에게 공식 시험 정답 그림과 기존 프로그램, 사람 기록, 파일명은 제공하지 않았습니다. 작업 공간은 공유했고 정보 범위는 지시로 나눴습니다.

| 번호 | 첫 답 | 검토 후 | 다시 해석한 부분 |
| --- | ---: | ---: | --- |
| [30](../nodera/reconsider_a.py) | 0/1 | 1/1 | 색의 넓이 대신 연결된 선마다 한 표씩 셌습니다. |
| [32](../nodera/reconsider_b.py) | 1/2 | 2/2 | 대각선으로 이동할 때 벽 모서리에 닿는 경우도 검사했습니다. |
| [37](../nodera/reconsider_c.py) | 0/1 | 1/1 | 도장 규칙에 없는 색은 원래 위치에 남겼습니다. |
| [52](../nodera/reconsider_c.py) | 0/1 | 1/1 | 같은 색 무늬에서 떨어져 있는 칸도 복원했습니다. |

32번에서는 이전 두 번째 답이 맞았다는 사실을 알고 있었습니다. 수정한 한 함수로 두 입력을 모두 다시 풀었습니다. 나머지 50문제의 코드와 예측은 그대로 유지하고 처음부터 재실행했습니다. 채점표의 `author`는 원래 배정이며 새 작성자 구분은 [집계](../reports/reconsider/summary.json)의 `review_authors`에 있습니다.

세 문제 이상을 고치고, 원래 맞힌 입력을 하나도 놓치지 않으며, 기존 50개를 유지하는 조건을 충족했습니다. 이 점수에는 정오 피드백이 들어갔습니다. 사람과의 비교에는 [처음 낸 답](remaining.md)만 사용합니다. [기존 규칙만 사용한 고정 프로그램](inheritance.md)의 다른 문제 전이 성적은 달라지지 않았습니다.

## 재현하기

[원자료](unseen.md)를 준비한 뒤 아래 명령을 실행하세요. 첫 명령은 이전 예측과 정오 표시를 복원하고 두 차례의 예측을 모두 계산한 뒤 채점합니다. 마지막 명령은 공개 기록만으로 어느 입력의 성적이 바뀌었는지 확인합니다.

```bash
python3 tools/study_reconsider.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/reconsider
python3 -m nodera research audit --progress --check reports
```
