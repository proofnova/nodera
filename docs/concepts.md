[홈](../README.md) · [사전 계획](concepts-protocol.md) · [고정한 코드](https://github.com/proofnova/nodera/tree/23f2f0d84820aac896c052a8130bc48c2d3f034a/nodera) · [문제별 채점](../reports/concepts/trials.csv) · [집계](../reports/concepts/summary.json)

# 새 풀이법을 넣어도 왜 32문제에 머물렀을까?

**처음 평가한 ConceptARC 160문제 중 기존 프로그램과 확장판 모두 32개를 완전히 풀었습니다.** 한 문제에는 시험 그림이 세 개씩 있습니다. 셋 모두 첫 답으로 맞혀야 한 문제를 푼 것으로 셌습니다.

처음에는 이전에 배운 풀이를 지키기 위해 기존 프로그램이 답을 내면 그대로 채택했습니다. 답을 못 낸 그림에 한해서 [물체 구조](../nodera/structural.py), [이동과 복사](../nodera/motion.py), [공간 규칙](../nodera/synthesis.py)을 차례로 시도했습니다. 이 선택 방식은 `python3 -m nodera research induce examples/review.json --structure`로 실행할 수 있습니다.

| 집계 | 이전 | 확장 후 |
| --- | ---: | ---: |
| 답을 제안한 그림 | 405/480 | 408/480 |
| 맞힌 그림 | 184/480 | 185/480 |
| 세 그림에 모두 답을 낸 문제 | 133/160 | 134/160 |
| 세 그림을 모두 맞힌 문제 | 32/160 | 32/160 |

기존 답 405개 중 221개가 틀렸지만 두 번째 방법에는 이를 바꿀 기회가 없었습니다. 답이 없던 그림에서 새로 맞힌 한 개는 공간 규칙에서 나왔습니다. 구조와 이동을 살피는 새 규칙으로 얻은 추가 정답은 0개였습니다. 두 종류 이상의 문제에서 총 세 문제를 더 풀어야 했으므로 **사전 기준에 미달**했습니다.

다음 [여러 풀이를 함께 검토한 연구](deliberate.md)는 기존 답이 있어도 다른 방법이 참여하도록 바꿨습니다. 그 실험에서는 맞힌 답을 잃는 위험도 셉니다.

## 앞서 평가한 문제에도 적용했나요?

이전 [지식 계승 연구](inheritance.md)의 314문제에서는 79개에서 80개로 늘었습니다. 이전 정답은 모두 유지했습니다. 별도로 남겨 둔 훈련 188개에서 7개가 8개가 됐지만 평가용 54개는 여전히 0개였습니다. 양쪽에서 새 성공을 요구했던 전이 기준은 충족하지 못했습니다.

[피드백을 받은 AI들이 54개 모두 해결한 연구](reconsider.md)에서는 매 문제마다 직접 프로그램을 작성했습니다. 여기서는 그 프로그램을 전혀 사용하지 않았습니다. 문제별 개발과 이미 고정한 규칙이 보이는 차이입니다.

## 다시 계산하기

Moskvichev, Odouard, Mitchell의 [논문](https://arxiv.org/abs/2305.07141)과 [원본](https://github.com/victorvikram/ConceptARC/tree/0e67da6af879e4bad3d7cd3c196e8d551b445725/corpus)을 사용했습니다. 16개 유형을 열 문제씩 모두 포함했습니다. 공개 데이터이므로 모델 학습 중 노출 여부는 알 수 없습니다.

[이전 ARC 원본](unseen.md)을 준비한 다음 아래 명령을 실행하세요. 채점기는 이전 1,920개 파일과 새 160개의 시범 예시와 시험 입력을 순서와 무관하게 대조합니다. 같은 문제가 없고 등록한 원본과 이전 예측이 일치해야 합니다. 비슷한 개념을 사용한 문제는 남을 수 있습니다.

```bash
git clone https://github.com/victorvikram/ConceptARC.git runs/concept
git -C runs/concept switch --detach 0e67da6af879e4bad3d7cd3c196e8d551b445725
python3 tools/study_concepts.py --training runs/arc/training --evaluation runs/arc/evaluation \
  --arc2 runs/arc2 --corpus runs/concept/corpus --jobs 4 \
  --programs-commit 23f2f0d84820aac896c052a8130bc48c2d3f034a --check reports/concepts
```
