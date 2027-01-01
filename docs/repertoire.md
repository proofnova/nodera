[홈](../README.md) · [변경 전의 실패](unseen.md) · [고정한 코드와 시험 계획](https://github.com/proofnova/nodera/tree/fcb3cc31c59f06b1def660f4fe9b0f83ef65a153) · [과제별 결과](../reports/repertoire/trials.csv) · [요약](../reports/repertoire/summary.json)

# 347문제를 모두 놓친 뒤, 무엇을 고쳤나

**규칙을 설계할 때 참고한 33문제 중 23문제를 풀었습니다. 나머지 314문제에서는 모든 입력을 맞힌 과제가 없었습니다.** 이번 작업으로 특정 문제를 고칠 수 있었지만 개발에 참고하지 않은 문제까지 해결하는 방법은 아직 찾지 못했습니다.

| 공개 자료 | 개발에 참고한 문제 | 모든 입력에 답을 낸 문제 | 모든 첫 답이 맞은 문제 | 나머지 문제에서 성공 |
| --- | ---: | ---: | ---: | ---: |
| 훈련 | 21 | 19 | 18 | 0 / 212 |
| 평가 | 12 | 6 | 5 | 0 / 102 |

후속 규칙을 설계하기 전에 크기 변화에 따라 과제를 세 부류로 나눴습니다. 시범 입력이 작은 순으로 부류마다 훈련 7개, 평가 4개를 골랐습니다. 개발에는 이들의 시범 입력·출력과 시험 입력을 쓰고 시험 정답은 가렸습니다. 이미 공개된 문제이고, 이전 시험에서 전부 실패했다는 사실도 알려져 있었습니다. 별도로 계산한 314문제도 완전한 비공개 평가 자료라고 할 수 없습니다.

이후 [다른 AI에게 풀이를 가르친 실험](apprentice.md)은 이 314문제 중 예시가 작은 30개를 골라 진행했습니다. 별도로 [실패 다섯 개를 다시 푼 기록](revision.md)도 공개했습니다.

## 새로 시도하는 방법

- [같은 크기](../nodera/scene_rules.py)에서는 행을 밀거나 색상 범례와 도형의 연결을 읽어 빈칸을 채웁니다.
- [확장](../nodera/expansion_rules.py)에서는 입력의 일부를 뽑아 방향을 바꾸며 반복하거나, 무늬의 크기를 키워 새 그림을 만듭니다.
- [축소와 선택](../nodera/reduction_rules.py)에서는 머리표를 따라 조각을 정렬하고 여러 칸에 나뉜 정보를 한 그림으로 합칩니다.

[선택기](../nodera/repertoire.py)는 0.12 후보가 있다면 그대로 사용합니다. 기존 후보가 없을 때만 위 세 방법을 순서대로 적용하고 모든 시범 예시와 맞는 서로 다른 후보를 최대 세 개 제안합니다. 문제 번호와 시험 정답은 받지 않습니다. 두 묶음 모두 개발에 참고한 문제의 정답은 늘었지만, 나머지 문제에서의 증가를 요구한 별도 기준을 통과하지 못했습니다. 훈련 `5ecac7f7`과 평가 `dbff022c`는 모든 입력에 후보를 냈지만 정답이 하나 이상 달랐습니다. 후보를 세 개까지 허용해도 전체 해결 수는 그대로였습니다.

## 직접 실행하기

```bash
python3 -m nodera research induce examples/grid-question.json --repertoire
python3 -m nodera research audit --followups --check reports
python3 tools/study_repertoire.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/repertoire
```

마지막 명령은 [원본 두 묶음](unseen.md)이 필요합니다. [채점 도구](../tools/study_repertoire.py)는 개발 부류를 처음부터 다시 정하고 모든 입력에서 이전 풀이기의 후보 해시를 대조합니다. `criterion_met`은 개발 중 확인한 문제의 개선, `transfer_met`은 나머지 문제의 개선입니다. 두 지표는 독립적으로 읽어 주세요.
