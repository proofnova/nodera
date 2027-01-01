[홈](../README.md) · [협력과 발명 속도](research.md) · [실제 기온 기록](history.md) · [검증 환경](acceptance.md)

# 무엇을 확인했고, 어떤 질문이 남았을까?

**발전 속도와 사람에게 돌아가는 혜택을 따로 검사합니다.** 한 문제에서 좋은 점수를 내도 다음 문제에서는 달라질 수 있습니다. 연구에 앞서 어떤 조건에 성공해야 하는지 정하고, 비교에서 진 기록도 그대로 공개합니다.

| 질문 | 확인한 범위 | 아직 답할 수 없는 부분 |
| --- | --- | --- |
| 시도 기록을 함께 관리하면 빨라지나? | [공동 배정과 각자 배정](research.md)을 비교한 128쌍에서 29번 빨랐고 99번 같았습니다. 기존 정책 대비 전체 성공 기준은 미달했습니다. | 실제 연구 시간과 비용을 줄이는지, 과제 구조가 달라져도 유지되는지 |
| 과거 성적에 따라 예측법을 바꾸면 좋을까? | [NASA 관측 자료 100년 재검토](history.md)에서 두 기간 모두 30년 평균보다 오차가 작았지만, 한 기간에는 전년도 값보다 컸습니다. | 앞으로도 같은 경향이 있을지 |
| 사람의 점검 동선을 줄일 수 있나? | [공개 경로 자료](../reports/evidence/routes.json)에서 이동 거리 기준을 충족했습니다. | 실제 작업 시간과 안전, 전반적인 인간 능력과의 비교 |
| 미래 세대의 비축을 지킬 수 있나? | [정수 모형의 증명](overflow-proof.md)과 [128개 출발 조건](../reports/evidence/study.md)에서 물을 주고받지 않을 때의 비축을 지켰습니다. | 현실의 비용, 생태계, 주민별 분배와 동의 |
| 잘못된 물 장부를 거를 수 있나? | [오류 33종](../reports/evidence/audit.json)을 심은 2,472건을 모두 거부하고 대응하는 정상 기록 2,472건을 모두 통과시켰습니다. | 시험하지 않은 오류, 거짓 입력, 모든 형태의 악용 방지 |

## 사람이 고른 방문 순서와 비교하기

강가의 집수기를 하나씩 점검하고 출발지로 돌아오는 경로를 만들어 보세요. 첫 명령은 1번 마을의 6세대 배치를 재현해 가상의 출발점과 집수기 24개의 방문 순서를 출력합니다.

```bash
python3 -m nodera inspect-route reports/evidence/example --village 1 --generation 6
```

사람과의 비교는 모의 마을과 별개인 [Dumnic 등의 PathGame 연구](https://doi.org/10.1155/2019/2351591)의 [공개 자료](https://github.com/dculibrk/pathgame/tree/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts)로 진행했습니다. [사전에 공개한 방법](route-protocol.md)에 따라 목적지 집합과 출발점만 프로그램에 주었습니다. 사람은 각 지점을 처음 방문한 순서를 보존하고, 지점 사이의 우회 움직임은 모두 제거했습니다. 두 경로 모두 가로와 세로로 이동하는 최단 거리의 합으로 계산했습니다.

[경로 도구](../nodera/inspection.py)는 가까운 지점부터 방문하거나 가로와 세로로 지그재그로 이동하는 세 경로 중 짧은 것을 고른 후, 두 구간의 연결을 바꾸는 2-opt를 두 차례 적용합니다. 사람이 고른 순서를 학습하지 않았습니다. 원래 게임의 점수에는 시간도 들어갑니다. 이 비교는 이동 거리만 다룹니다.

원본 16,103행 중 [원저자의 분석 코드](https://github.com/dculibrk/pathgame/blob/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/user_path_length.py)를 따라 첫 64행을 건너뛰고 출발지로 돌아오지 않은 26행을 제외했습니다. 논문에 제시된 16,053건과 이번에 분석한 **16,013건**은 집계 기준이 다릅니다.

| 비교 | 더 짧음 | 같은 거리 | 더 김 | 경로별 평균 단축률 |
| --- | ---: | ---: | ---: | ---: |
| 전체 방문 기록 | 14,582 | 292 | 1,139 | 17.59% |
| 지점 배치별로 가장 짧았던 사람 기록만 사용 | 12,215 | 277 | 688 | 18.16% |
| 가까운 지점부터 방문하는 방법만 사용해 전체와 비교 | 12,524 | 334 | 3,155 | 11.95% |

전체에서 더 짧은 경로가 절반을 넘고 평균 단축률이 양수라는 두 조건을 충족했습니다. 식별자 164개에 같은 가중치를 주면 평균 단축률은 11.21%입니다. 한 식별자가 여러 번 참여할 수 있고 서로 다른 식별자가 서로 다른 사람이라는 보장도 없습니다. 개인 자료와 이동 경로 원본은 저장소에 포함하지 않았습니다.

### 원본으로 다시 계산하기

아래 첫 두 줄은 디렉터리를 만들고 공개 압축 파일을 내려받습니다. 분석기는 사전에 고정한 파일 해시를 확인하고 압축 파일 안의 데이터만 읽습니다.

```bash
mkdir -p runs
python3 -c "from urllib.request import urlretrieve; urlretrieve('https://raw.githubusercontent.com/dculibrk/pathgame/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/game_data.zip', 'runs/game_data.zip')"
python3 tools/study_routes.py runs/game_data.zip --jobs 4 --out runs/routes.json
cmp runs/routes.json reports/evidence/routes.json
```

## 다음 세대의 몫을 지키는 비용

[넘치는 물만 보내는 규칙](commons.md)에서는 같은 수요, 같은 집수량, 같은 출발 비축량을 가정합니다. 주민이 쓸 물과 저장고 전체 24단위를 채운 다음에만 이웃을 돕습니다. 받는 쪽도 당장의 부족분까지만 받습니다. 그래서 물이 오가도 두 조건의 마감 비축량은 같고, 우리 마을의 공급량은 물을 주고받지 않을 때보다 줄지 않습니다. 그 다음 세대도 같은 비축량으로 출발합니다.

**9,216개 마을·세대 비교**에서 이전이 없는 경우보다 더 받은 관측은 1,670건, 덜 받은 관측과 비축량 차이는 각각 0건입니다. 다만 비축을 8단위만 지키는 일반 나눔보다 총공급량이 평균 47.69단위 적었습니다. 128개 출발 조건 중 127개에서 총공급량이 감소했습니다. 이 차이를 보고 사람은 어느 시점에 얼마나 나눌지 논의할 수 있습니다.

[독립 검사기](../nodera/water_audit.py)는 마을별 합계와 실제 배분 순서를 다시 계산합니다. 정상 기록과 짝지어 시험한 오류 중 1,197건은 합계가 맞아도 수신자나 배분에서 규칙을 어기는 경우였습니다. 정상 대조군에는 같은 사례가 여러 번 포함되어 서로 다른 정상 기록 수는 1,272개입니다.

```bash
python3 -m nodera verify-commons reports/evidence/example --require-protection
python3 tools/study_protected.py --first-seed 10001 --seeds 128 --jobs 4 --out runs/protected-study
cmp runs/protected-study/protected.csv reports/evidence/protected.csv
python3 tools/audit_water.py --out runs/audit.json
cmp runs/audit.json reports/evidence/audit.json
```

수식 검사는 별도 가상환경에서 `python3 -m pip install '.[proof]'`로 선택 의존성을 설치한 뒤 `python3 tools/prove_overflow.py --check reports/evidence/proof.json`을 실행합니다. [증명과 반례](overflow-proof.md)는 가정한 수식에서의 보장과 실제 구현의 검사를 구분합니다. 이 결과를 실제 물 공급의 안전 인증이나 AI의 모든 악용을 막는다는 근거로 사용할 수 없습니다.
