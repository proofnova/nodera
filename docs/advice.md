[홈](../README.md) · [계산 전 공개한 기준](https://github.com/proofnova/nodera/blob/228dd0960f031e7a3dc6fc760d05cdab7e96e0cc/docs/advice-protocol.md) · [정오 조합별 건수](../reports/advice/trials.csv) · [집계와 판정](../reports/advice/summary.json) · [노데라 참여 실험](live.md)

# 오목에서 조언을 본 뒤, 사람은 몇 번 더 좋은 수를 골랐을까?

**외부 오목 실험 참가자 40명 모두 두 시간 조건에서 각각 처음보다 최종 정답 수가 늘었습니다.** 시간 제한이 없을 때 처음 틀렸다가 맞힌 경우가 764건, 처음 맞았다가 틀린 경우가 10건이었습니다. 검토 시간이 7초일 때는 659건을 고치고 28건을 잃었습니다.

**[정답이 바뀐 과정 직접 보기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/advice/explorer.html)** · [저장소에서 파일 확인하기](../reports/advice/explorer.html)

파일을 저장해 브라우저에서 열면 설치나 인터넷 연결 없이 살펴볼 수 있습니다. **7초**를 누르고 첫 선택과 추천 수가 **같았음**을 고르세요. 정답률 변화가 0이어도 오답을 고친 경우와 정답을 잃은 경우가 각각 15건씩 보입니다. **달랐음**으로 바꾸면 고친 답 644건과 잃은 답 13건을 비교할 수 있습니다.

참가자들은 먼저 스스로 수를 골랐습니다. 이어서 처음 고른 수와 연구진이 미리 준비한 AI 추천 수를 보고 최종 결정을 내렸습니다. 아래 표는 **같은 40명**의 결정을 조건별로 60번씩 비교합니다. 추천 수를 어떤 모델이 생성했는지는 공개 자료에서 확인할 수 없습니다.

| 검토 시간 | 첫 선택 정답 | 추천 수 정답 | 최종 정답 | 정답률 변화 |
| --- | ---: | ---: | ---: | ---: |
| 제한 없음 | 1,233/2,400 (51.38%) | 1,600/2,400 (66.67%) | 1,987/2,400 (82.79%) | +31.42%p |
| 7초 | 1,286/2,400 (53.58%) | 1,600/2,400 (66.67%) | 1,917/2,400 (79.88%) | +26.29%p |

두 조건 모두 최종 정답 수가 추천 수의 정답 수보다 많았습니다. 변화량은 반올림 전 수치로 계산했습니다.

## 어떤 경우에 판단이 바뀌었나요?

| 검토 시간 | 첫 선택과 추천 수 | 결정 수 | 오답 → 정답 | 정답 → 오답 |
| --- | --- | ---: | ---: | ---: |
| 제한 없음 | 달랐음 | 1,361 | 727 | 5 |
| 제한 없음 | 같았음 | 1,039 | 37 | 5 |
| 7초 | 달랐음 | 1,340 | 644 | 13 |
| 7초 | 같았음 | 1,060 | 15 | 15 |

첫 선택과 추천 수가 같아도 정답 여부가 바뀐 기록이 있습니다. 예를 들어 시간 제한이 없을 때 두 수가 모두 틀렸는데도 37건에서 최종 선택은 정답이었습니다. 추천을 따라 바꾼 횟수와 오답을 고친 횟수는 구분해야 합니다.

**조언 없이 혼자 한 번 더 검토한 조건이 없습니다.** 두 번째로 생각할 기회만으로도 정답률이 오를 수 있습니다. 이 자료로 AI의 순수한 효과를 분리하거나 시간 제한이 손실의 원인이라고 판단할 수 없습니다. 이들은 노데라를 사용하지 않았으며 [자체 참여 실험](live-protocol.md)의 64명에 포함되지 않습니다.

## 사전에 정한 두 기준

한 사람이 한 조건에서 처음보다 몇 문제를 더 맞혔는지 계산하고 그 차이를 60으로 나눴습니다. 조건별로 40명의 평균이 5%포인트 이상 오르고, 동률을 제외한 단측 부호검정의 확률값이 0.025 이하여야 했습니다. 두 조건 모두 이 기준을 통과했습니다.

참가자별 변화 방향이 서로 독립이고, 변화가 있을 때 증가와 감소가 같은 확률로 나온다고 가정하면 40명 모두 증가할 확률은 각 조건에서 2⁻⁴⁰입니다. 두 조건에 같은 사람들이 참여했으므로 두 확률을 곱하지 않습니다. 2,400번의 결정을 2,400명으로 세지도 않았습니다.

## 다시 확인하기

저장소 최상위에서 공개 집계표의 정답 수와 참가자별 변화량 분포를 이용해 판정을 검산합니다. 원자료가 있어야 개인별 변화를 처음부터 다시 계산할 수 있습니다.

```bash
python3 -c 'from nodera.advice import verify; print(verify("reports"))'
python3 -m unittest tests.test_advice tests.test_advice_view
python3 tools/build_advice_view.py --check reports/advice/explorer.html
```

[원본 압축 파일](https://zenodo.org/records/23526490/files/AI_Assisted_Congruence_Data.zip?download=1)을 `runs/AI_Assisted_Congruence_Data.zip`으로 저장한 후 다음 명령을 실행하세요. 같은 실험을 담은 Agreement 파일을 합치면 중복됩니다.

```bash
python3 tools/study_advice.py --archive runs/AI_Assisted_Congruence_Data.zip --check reports/advice
```

[검산 프로그램](../tools/study_advice.py)은 파일의 SHA-256을 확인하고 Data 시트의 A~I열에서 40명 × 10회 × 12문항을 확인합니다. `--check reports/advice` 대신 `--out runs/advice`를 쓰면 새 폴더에 집계만 저장합니다. 원자료는 개인별 기록이 들어 있으므로 공개 저장소나 메신저에 공유하지 마세요.

`psycopg`와 신뢰하는 PostgreSQL 테스트용 연결 주소 `NODERA_TEST_DATABASE_URL`이 준비됐다면 같은 명령에 `--postgres`를 추가할 수 있습니다. 원래 참가자 번호를 임시 정수로 교체한 뒤 세션 전용 임시 테이블에서 정오 조합, 정답 수, 회복·손실, 개선·동률·하락 인원을 독립적으로 계산해 대조합니다.

**자료 출처** — Kyung Min Kim, In-Seok Heo, Young Woo Kim (2026), [Behavioral and Eye-Tracking Data on AI-Assisted Gomoku Decision-Making](https://doi.org/10.5281/zenodo.23526490), Zenodo, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 노데라에서 시간 조건별로 다시 집계하고 부호검정을 추가했습니다. 개인별 관측, 응답 내용, 시선 추적 자료는 공개 결과에 포함하지 않았습니다.
