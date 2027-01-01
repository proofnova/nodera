[홈](../README.md) · [채점 전에 정한 기준](https://github.com/proofnova/nodera/blob/f9a10c018f39e4ca9e991860a9c75e5bf76cb798/docs/unseen-protocol.md) · [요약](../reports/unseen/summary.json) · [347개 과제별 결과](../reports/unseen/trials.csv)

# 다른 출처의 문제에서는 어떤 결과가 나왔을까?

**0.12의 네 규칙은 이번에 처음 채점한 ARC-AGI-2의 두 묶음에서 한 문제도 추가로 풀지 못했습니다.** [같은 원리로 새로 만든 문제](novel.md)는 400개 모두 풀었지만, 외부 과제에서는 한 문제의 시험 입력 전부에 답을 내는 단계에도 이르지 못했습니다.

| 묶음 | 원래 과제 | 중복 제외 | 시험 입력 수 | 기존 풀이기 정답 | 0.12 정답 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 공개 훈련 | 1,000 | 233 | 274 | 0 | 0 |
| 공개 평가 | 120 | 114 | 161 | 0 | 0 |

[공식 데이터](https://github.com/arcprize/ARC-AGI-2/tree/f3283f727488ad98fe575ea6a5ac981e4a188e49/data)에서 예전 ARC-AGI-1과 파일명이 같거나 시범 예시와 시험 입력이 같은 문제를 제외했습니다. 예시와 시험 입력의 순서를 무시했고, 시험 정답은 중복 판단에 쓰지 않았습니다. 훈련 767개, 평가 6개를 제외했습니다. 이름이나 그림이 조금씩 다른 유사 문제는 남을 수 있습니다.

평가 전에 프로그램과 기준을 공개했습니다. 두 묶음에서 각각 네 규칙으로 하나 이상 더 풀고 기존 정답을 잃지 않아야 통과입니다. 각 과제의 모든 시험 입력에서 첫 답이 공식 목표 그림의 크기와 모든 칸에 일치해야 성공으로 셌습니다. 기권도 실패에 포함합니다. 공식 순위나 사람과의 비교에는 사용할 수 없습니다.

**실패 이후**에는 [33문제의 예시에서 새 규칙을 만든 실험](repertoire.md)을 진행했습니다. 다음 실험에서 맞힌 문제를 이 점수에 합치지 않습니다.

## 원자료로 재현하기

[ARC-AGI-1 고정판](https://github.com/fchollet/ARC-AGI/archive/399030444e0ab0cc8b4e199870fb20b863846f34.zip)과 [ARC-AGI-2 고정판](https://github.com/arcprize/ARC-AGI-2/archive/f3283f727488ad98fe575ea6a5ac981e4a188e49.zip)의 `data` 폴더 내용을 각각 `runs/arc`와 `runs/arc2` 아래에 둡니다. 두 폴더에 `training`과 `evaluation`이 있어야 합니다. 원본 해시를 검증하므로 파일을 다시 저장하거나 줄바꿈을 변경하지 마세요.

```bash
python3 tools/study_unseen.py --training runs/arc/training --evaluation runs/arc/evaluation --arc2 runs/arc2 --jobs 4 --check reports/unseen
python3 -m nodera research audit --followups --check reports
```

[첫 명령](../tools/study_unseen.py)은 435개 후보를 모두 확정한 뒤 채점합니다. `verified`와 `criterion_met: false`가 함께 나오면 공개한 실패 결과가 재현된 것입니다. 두 번째 명령은 내려받은 원자료 없이 공개 표를 검산합니다.
