[홈](../README.md) · [분석 전 고정한 기준](https://github.com/proofnova/nodera/blob/51f2d6d4e48a1ff82716ecb8801e7f80ff01c4ca/docs/teaming-protocol.md) · [집단별 표](../reports/teaming/trials.csv) · [수치와 구간](../reports/teaming/summary.json) · [NODERA 참여 실험](live.md)

# 사람이 AI의 예측을 직접 보면 판단이 나아질까?

**외부 연구의 세 과제에서 AI의 예측과 신뢰도를 본 집단의 평균 정답률이 혼자 판단한 집단과 모델 단독을 모두 앞섰습니다.** 가장 큰 차이는 논리 문제에서 나타났습니다. 혼자 판단한 집단이 58.15%, 도움을 받은 집단이 69.80%였습니다.

[Bansal 등, CHI 2021](https://arxiv.org/abs/2006.14779)의 [공개 판정 자료](https://github.com/uw-hai/Complementary-Performance/tree/6cebab4ffd2b332ebec5e27e7632e7bf1c36ba5f/experiment-data)를 다시 계산했습니다. 원 연구는 참여자를 조건별로 무작위 배정했습니다. 연구 결과가 알려진 뒤에 재분석 방법을 정했습니다. **이 연구의 참여자는 NODERA를 사용하지 않았습니다.**

| 과제 | 혼자 판단 | 모델 단독 | 예측과 신뢰도를 본 사람 | 혼자 판단한 집단과의 차이 | 모델과의 차이 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 책 리뷰 50문항 | 87.69% | 84.00% | 90.65% | +2.96%p | +6.65%p |
| 맥주 리뷰 50문항 | 81.57% | 84.00% | 89.55% | +7.99%p | +5.55%p |
| 논리 20문항 | 58.15% | 65.00% | 69.80% | +11.65%p | +4.80%p |

## 두 쪽이 서로 보완했는지 읽는 법

논리 문제에서 도움을 받은 집단의 판정 2,040건 중 **338건**은 모델이 틀렸을 때 사람이 맞혔습니다. 반대로 **240건**은 모델이 맞혔는데 사람이 틀렸습니다. 차이인 98건이 모델 대비 4.80%포인트입니다. 평균이 올라도 손실은 남습니다. 제안을 그대로 따르도록 할지 결정하려면 양쪽 숫자를 함께 봐야 합니다.

혼자 판단한 집단과 도움을 받은 집단은 서로 다른 사람들입니다. 누군가가 처음에 맞았다가 조언을 듣고 틀렸는지는 이 표로 알 수 없습니다. [자체 참여 실험](live-protocol.md)은 사람이 실제로 답을 바꾼 과정을 측정하도록 설계했습니다.

## 자료와 불확실성

- 저자들이 필터링한 판정 66,040건, 배정 번호 1,621개를 사용했습니다. 다른 설명 조건까지 모두 포함한 수입니다. 본 비교의 두 조건에서 책은 91개와 92개, 맥주는 각각 92개, 논리는 100개와 102개 배정 번호를 사용했습니다.
- 맥주 자료의 배정 번호 네 개가 문항마다 두 번씩 나타납니다. 한 번호의 한 문항에 응답이 두 개면 두 점수의 평균을 썼습니다. 이 네 번호를 제외하거나 필터링 전 68,810건을 사용해도 세 과제의 판정은 같았습니다.
- 각 집단 안에서 배정 번호 단위로 4,000회 다시 뽑았습니다. 사람 단독 대비 차이의 95% 백분위 구간은 책 **+0.06~+5.87**, 맥주 **+5.93~+10.20**, 논리 **+7.34~+15.80**%포인트였습니다. 문항과 모델을 고정한 구간입니다. 다른 문제나 사람 전체에 대한 보증은 없으며 여러 비교를 한 데 따른 보정은 하지 않았습니다.

## 원자료로 다시 계산하기

[원자료 저장소 고정판](https://github.com/uw-hai/Complementary-Performance/archive/6cebab4ffd2b332ebec5e27e7632e7bf1c36ba5f.zip)의 `experiment-data` 폴더를 `runs/teams/experiment-data`로 둡니다. 원본 줄바꿈을 유지하세요. 공개 자료에도 배정 번호가 있으므로 원자료와 설문 텍스트는 공유 저장소나 메신저에 넣지 마세요.

```bash
python3 tools/study_teaming.py --data runs/teams/experiment-data --check reports/teaming
python3 tools/check_teaming_postgres.py --data runs/teams/experiment-data --check reports/teaming
python3 -m nodera research audit --teaching --check reports
python3 -m nodera brief reports/teaming --lang ko
```

첫 명령은 [표와 구간을 재생성](../tools/study_teaming.py)해 파일을 대조합니다. 두 번째는 선택 사항입니다. `psycopg`와 신뢰할 수 있는 로컬 테스트용 PostgreSQL의 `NODERA_TEST_DATABASE_URL`이 필요합니다. [독립 집계](../tools/check_teaming_postgres.py)는 원래 번호를 임시 정수로 바꿔 세션 전용 임시 테이블에서 51개 집단의 점추정치를 검산합니다. 마지막 두 명령은 원자료 없이 실행합니다. 집계표만으로는 개별 응답이나 재표집 구간을 재구성할 수 없습니다.
