[홈](../README.md) · [채점 전 기준](https://github.com/proofnova/nodera/blob/9fa096f5184b39b18f0304260f87b0050a705e8a/docs/remaining-protocol.md) · [코드 고정 시점](https://github.com/proofnova/nodera/tree/7bfc3d9362188997b26252830bc81a0e97dfa443/nodera) · [54개 기록](../reports/remaining/trials.csv) · [집계](../reports/remaining/summary.json)

# 새 풀이를 쓰면 남은 54문제를 얼마나 풀 수 있을까?

**54문제 중 50개를 완전히 해결했습니다.** 시험 그림을 개별로 세면 73개 중 69개를 맞혔습니다. 앞서 [고정 프로그램](inheritance.md)이 한 문제도 풀지 못한 평가 54개를 전부 사용했습니다.

각자 대화 이력이 없는 AI 세 개가 18문제씩 맡았습니다. [A](../nodera/remaining_a.py)·[B](../nodera/remaining_b.py)·[C](../nodera/remaining_c.py)에게 예시 165쌍과 시험 입력 73개를 나눠 줬습니다. 파일명, 정답, 이전 코드와 성적, 사람의 기록은 제공하지 않았습니다. 공유 작업 공간에서 지시로 역할을 나눴고, 공개 자료에 대한 사전 학습 여부는 알 수 없습니다.

## 사람의 기록과 대조하기

사람의 시도 기록이 있는 문제는 **50개**입니다. AI가 완전히 해결한 50개와 구성이 다릅니다. 시험 기록이 없는 4문제 중 37번은 틀렸고 나머지 3개는 맞혔습니다. 기록이 있는 50문제에서 47개를 완전히 풀었습니다.

| [기록을 세는 방법](bounds.md) | 문제 · 입력 | 방문 | 사람 첫 답의 가능한 범위 | AI 첫 답 평균 | AI가 상한을 초과·동률·미달 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 미제출 포함 | 50 · 68 | 526 | 41.58~65.65% | **95.00%** | 38 · 9 · 3 |
| 제출이 있는 방문만 | 50 · 68 | 426 | 47.84~76.52% | **95.00%** | 33 · 14 · 3 |

먼저 문제 안에서 입력별 점수를 평균 낸 뒤 각 문제에 같은 가중치를 줬습니다. 47문제는 모든 입력을 맞혔고 32번은 두 입력 중 하나를 맞혀 `(47 + 0.5) ÷ 50 = 95%`입니다. [공개 기록](https://huggingface.co/datasets/arcprize/arc_agi_2_human_testing/tree/83ef59f157465abdc6f858233ec796bdc485f676)에 제출 순서가 없어 사람의 첫 정답률을 범위로 표시합니다.

미리 정한 완전 해결 27개 이상, 전체 방문에서 사람 상한 초과, 실제 제출이 있는 문제 45개 이상에서 다시 상한 초과라는 세 조건을 모두 충족했습니다. **문제마다 새로 쓴 코드**를 평가했습니다. 사람과 시간과 도구를 맞추지 않았고 개별 최고 성적과도 비교하지 않았습니다. 고정 프로그램의 결과, NODERA 자체의 참여자 시험, 일반 지능에 대한 주장에는 이 점수를 쓸 수 없습니다.

## 어떤 문제를 놓쳤나

30·32·37·52번에서 시험 그림 하나씩을 틀렸습니다. 네 문제 모두 예시를 완벽히 재현했습니다. [틀렸다는 정보로 한 번 더 검토](reconsider.md)한 결과는 첫 시도와 분리합니다. 사람이 참여한 연구와의 비교는 첫 시도에서 끝납니다.

[격자 원자료 준비](unseen.md) 후 저장소 루트에서 실행합니다. 마지막 명령은 [사람의 시도 자료](bounds.md)와 테스트용 PostgreSQL을 준비했을 때 사용합니다.

```bash
python3 tools/study_remaining.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/remaining
python3 -m nodera research audit --progress --check reports
python3 tools/check_bounds_postgres.py --attempts runs/attempts.csv --check reports --matched --remaining
```
