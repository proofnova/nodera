[홈](../README.md) · [연구 도서관](research.md) · [평가 전에 공개한 계획](history-protocol.md) · [계산 코드](../tools/study_history.py)

# 과거의 오차를 기억하면 다음 예측이 더 정확해질까?

1921년을 예측한다고 상상해 보세요. 네 사람이 각자 직전 1년, 5년, 10년, 30년의 평균을 내놓습니다. 어느 한 사람의 방법을 계속 따를 수도 있고, 지난 10년 동안 오차가 가장 작았던 사람에게 이번 예측을 맡길 수도 있습니다. **언제 과거의 성적표를 믿어도 될까요?**

[연도별 관측소 내려받기](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/history/explorer.html) · [연구 노트](../examples/history-notebook.json) · [관측값 141개](../reports/history/annual.csv) · [예측 100년치](../reports/history/forecasts.csv) · [전체 결과](../reports/history/results.json)

[![1998년에는 직전 10년의 예측 오차가 가장 작았던 10년 평균을 골랐지만 그해에는 전년도 값이 더 가까웠다.](../assets/history.jpg)](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/history/explorer.html)

**처음 열리는 1998년부터 살펴보세요.** 1988~1997년의 성적은 10년 평균을 쓰는 방법이 가장 좋았습니다. 그러나 1998년의 기온 편차는 +0.61°C로, 선택한 예측값 +0.351°C보다 전년도 값 +0.46°C에 더 가까웠습니다. 비교선을 추가하거나 연도 조절 막대에서 방향키로 한 해씩 이동해 보세요.

**이 규칙을 다른 자료에도 적용하면 어떻게 될까요?** [남북 반구의 기온과 대서양 허리케인 수](transfer.md)로 같은 규칙을 시험했습니다. 세 자료를 각각 두 기간으로 나눠 확인한 결과, 여섯 구간 모두 전년도 값과 30년 평균을 동시에 이기지 못했습니다.

## 실제 관측으로 한 해씩 되돌아보기

[NASA GISS가 공개한 GISTEMP v4](https://data.giss.nasa.gov/gistemp/data_v4.html)의 전 지구 육지·해양 기온 자료에서 1880~2020년 연간 열인 `J-D`를 사용했습니다. 수치는 1951~1980년 평균에서 몇 °C 떨어져 있는지를 나타냅니다. 예를 들어 −0.19°C라면 그 기준 평균보다 0.19°C 낮았다는 뜻입니다. [공학에서의 사용 목적 검증](https://www.nasa.gov/reference/5-4-product-validation/)을 참고해 같은 관측에 여러 방법을 적용했습니다.

1. **1921년의 답을 가립니다.** 네 방법은 각각 1920년까지의 자료로 예측합니다. 1911~1920년에도 매번 그해 이전 자료만 사용해 네 방법의 오차를 구해 둡니다.
2. **누구에게 맡길지 고릅니다.** 직전 10년의 오차 절댓값을 평균해 가장 작은 방법을 고릅니다. 정확히 같으면 더 짧은 기간을 씁니다. 1921년에는 전년도 값인 −0.27°C가 선택됐습니다.
3. **답을 열고 모두의 오차를 기록합니다.** 관측값은 −0.19°C였습니다. 선택된 방법의 절대 오차는 0.08°C입니다. 채택되지 않은 방법의 오차도 다음 판단에 들어갑니다. 1922년에는 30년 평균이 선택됐습니다.
4. **같은 규칙을 2020년까지 유지합니다.** 1971년에 이전 기록을 지우지 않습니다. 선택과 비교에는 분수를 사용하고 표에서만 반올림합니다.

## 기록을 보고 고른 방법이 항상 앞서지는 않았습니다

아래는 예측과 관측의 차이를 절댓값으로 바꿔 50년 동안 평균한 값입니다. 단위는 °C이며 작을수록 관측과 가깝습니다.

| 평가 기간 | 과거 성적으로 선택 | 전년도 값 | 5년 평균 | 10년 평균 | 30년 평균 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1921~1970 | 0.08649 | **0.08200** | 0.08728 | 0.09964 | 0.11859 |
| 1971~2020 | 0.10332 | 0.10540 | **0.10020** | 0.11658 | 0.24024 |

[미리 정한 판정 기준](https://github.com/proofnova/nodera/blob/8413123f822b1e104c82d8d4abd8e19c3b1493d5/docs/history-protocol.md)은 두 기간 각각에서 전년도 값과 30년 평균을 모두 이기는 것이었습니다. **첫 기간에 전년도 값에 뒤져 전체 기준을 충족하지 못했습니다.** 두 번째 기간에도 5년 평균을 계속 쓴 쪽이 선택 방식보다 오차가 작았습니다.

관측값은 사후 수정된 자료의 한 판본입니다. 매년 그 당시 실제로 발표된 자료를 복원하지 않았습니다. 인접 연도와 두 기간이 서로 연관되어 있어 독립 표본의 부호 검정을 적용하지 않았습니다. 이 연습으로 미래 기후나 변화의 원인을 추론할 수 없습니다.

## 내 컴퓨터에서 재현하기

저장소 루트에서 새 출력 경로를 사용합니다. 아래 명령은 인터넷에 접속하지 않습니다.

```bash
python3 -m nodera research review examples/history-notebook.json
python3 tools/study_history.py --out runs/history
cmp runs/history/annual.csv reports/history/annual.csv
cmp runs/history/forecasts.csv reports/history/forecasts.csv
cmp runs/history/results.json reports/history/results.json
python3 tools/history_view.py --out runs/explorer.html
```

원자료를 별도로 보관했다면 `python3 tools/study_history.py --source nasa.csv --out runs/from-source`로 같은 연간 값이 추출되는지 확인할 수 있습니다. [NASA의 원본 CSV](https://data.giss.nasa.gov/gistemp/tabledata_v4/GLB.Ts%2BdSST.csv)는 정기적으로 바뀝니다. 내려받은 파일의 SHA-256이 계획에 고정한 값과 다르면 재현을 중단합니다. 새 판본으로 시험할 때는 이전 결과를 남기고 판본과 평가 계획을 새로 기록하세요.

**다음 연구 질문**으로, 최근의 오차뿐 아니라 방법을 바꿀 때의 비용까지 반영하면 어떤 조건에서 선택이 더 좋아지는지 살펴볼 수 있습니다. 이미 본 100년을 다시 최적화에 쓴 경우 새로운 관측으로 별도 평가해야 합니다.
