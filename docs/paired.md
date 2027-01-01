[홈](../README.md) · [채점 전 계획](https://github.com/proofnova/nodera/blob/51cd2e85d24506cb3ab6c61ec0902e77ce3e0efe/docs/paired-protocol.md) · [채점 전 코드](https://github.com/proofnova/nodera/tree/8b774f9c493ab4de9d841b90478bba9f5fa32c66/nodera) · [문제별 결과](../reports/paired/trials.csv) · [집계](../reports/paired/summary.json)

# 같은 24문제에서 14개와 23개를 푼 두 팀

**새 AI 팀이 시험 입력까지 보고 작성한 규칙으로 24문제 중 23개를 완전히 풀었습니다.** 예시만 본 팀이 푼 14개를 모두 맞히고, 9개를 더 풀었습니다. 05번은 두 팀 모두 틀렸습니다.

[한국어 비교 탐색기 내려받기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/blindfold/explorer.html) · [HTML 원본](../reports/blindfold/explorer.html)

![두 가지 풀이 조건, 사람의 첫 답 범위와 01번의 그림을 비교하는 화면](../assets/blindfold.jpg)

1. 내려받은 파일을 브라우저에서 열고 **01번**의 두 번째 시험 입력을 보세요. 예시만 본 팀은 답을 내지 못했습니다. **시험 입력도 봄**을 누르면 새 팀이 작성한 조립 규칙이 맞힌 그림으로 바뀝니다.
2. **실패만 보기**를 누르고 **05번**을 보세요. 새 팀은 15행 11~13열을 모두 9로 두었습니다. 공식 정답은 세 칸 모두 8입니다. **숫자로 보기**에서 확인할 수 있습니다. 행과 열은 1부터 셉니다.
3. **미제출 제외**를 누르면 사람의 방문 기록이 284건에서 244건으로 줄어듭니다. 같은 24문제에 기록이 남아서 프로그램 점수는 그대로입니다. 자료는 파일 안에 있어 오프라인으로 작동합니다.

## 어떻게 비교했나

[첫 실험](blindfold.md)에서 24문제의 성적이 공개된 후, 같은 문제에서 무엇이 달라질지 미리 등록했습니다. 새 대화의 AI 세 개가 각각 여덟 문제의 예시와 시험 입력을 받았습니다. 시험 정답, 원래 파일명, 이전 코드와 성적, 사람의 시도 기록은 주지 않았습니다. 앞선 실험처럼 [A](../nodera/paired_a.py)·[B](../nodera/paired_b.py)·[C](../nodera/paired_c.py)의 풀이를 먼저 공개하고 한 입력에 답을 한 번씩만 냈습니다.

| 사전 기준 | 예시만 본 팀 | 시험 입력도 본 새 팀 |
| --- | ---: | ---: |
| 24문제 중 12개 이상 완전 해결 | 14 | **23** |
| 모든 방문 기준으로 사람의 상한 73.81% 초과 | 62.50% | **95.83%** |
| 미제출 제외 후 20문제 이상에서 상한 81.51% 초과 | 62.50% (24문제) | **95.83% (24문제)** |
| 첫 실험보다 3문제 이상 순증 | 기준점 | **+9** |

[사람의 첫 답 범위를 구한 방법](bounds.md)에 맞춰 양쪽 모두 문제마다 입력별 정답률을 먼저 평균 내고, 문제마다 같은 가중치를 주었습니다. 단순히 입력을 세면 첫 팀은 20/34, 새 팀은 33/34입니다. 첫 팀과 새 팀의 점수가 같은 문제별 평균을 사용하므로 미제출 처리에 따른 차이도 비교할 수 있습니다.

| 사람의 방문 | 사람의 첫 답 범위 | 새 팀이 상한보다 높음 | 동률 | 낮음 |
| --- | ---: | ---: | ---: | ---: |
| 전체 284건 | 47.52~73.81% | 21문제 | 2문제 | 1문제 |
| 제출한 244건 | 52.74~81.51% | 16문제 | 7문제 | 1문제 |

새 팀이 더 푼 문제는 01·04·06·07·08·14·15·18·21번입니다. 나머지 15문제는 완전 해결 여부가 같았습니다. [05번](../reports/paired/trials.csv)에서 사람은 방문 9건 중 최소 2건, 최대 7건에서 첫 답을 맞혔습니다. 두 팀 모두 틀린 사례를 그대로 공개합니다.

## 이 실험에서 알 수 없는 것

두 팀은 같은 24문제를 풀었지만 풀이를 만든 대화가 달라졌고 시간과 계산량을 통제하지 않았습니다. 시험 입력을 보여준 것만으로 9문제를 더 풀었다고 판단할 수 없습니다. 첫 실험과 새 실험의 문제 수를 합쳐 48개로 셀 수도 없습니다.

공개 문제의 학습 이력을 알 수 없고, 공유 작업 공간에서 지시로 작성자의 역할을 제한했습니다. 문제마다 AI가 새 프로그램을 만든 결과입니다. [고정 프로그램](generalization.md)의 평가 0/87은 그대로입니다. [외부 사람 기록](https://huggingface.co/datasets/arcprize/arc_agi_2_human_testing/tree/83ef59f157465abdc6f858233ec796bdc485f676)과의 제한된 비교이며, 최고의 개인 기록이나 인류 전반의 지능과 비교하지 않았습니다. 사람에게 실제로 도움이 되는지는 [별도 참여 실험](live.md)에서 확인해야 합니다.

## 공개 결과 검산하기

```bash
python3 -m nodera research audit --learning --check reports
```

[격자 원자료 준비](unseen.md) 후 프로그램과 탐색기를 재현할 수 있습니다. `runs/arc2`는 원본 프로젝트의 `data` 디렉터리입니다. `--license`에는 같은 버전의 [원본 LICENSE](https://github.com/arcprize/ARC-AGI-2/blob/f3283f727488ad98fe575ea6a5ac981e4a188e49/LICENSE)를 지정하세요.

```bash
python3 tools/study_paired.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/paired
python3 tools/build_blindfold_view.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --license runs/LICENSE --check reports/blindfold/explorer.html
```

[사람의 시도 기록](bounds.md)까지 준비한 경우 `python3 tools/check_bounds_postgres.py --attempts runs/attempts.csv --check reports --matched`로 두 팀을 포함한 12개 비교를 SQL로 다시 계산할 수 있습니다.
