[홈](../README.md) · [전체 경로 비교](evidence.md) · [사전 평가 계획](https://github.com/proofnova/nodera/blob/746d93b5df5cdd8642ff63af9df188f146ca4338/docs/panel-protocol.md) · [집계 결과](../reports/panel/summary.json)

# 같은 배치에서 가장 짧았던 사람의 경로와 비교하면?

**경로 도구는 6개 배치 중 2개에서 더 짧고 4개에서 더 길었습니다.** 배치별 평균 단축률은 1.44%였지만, 절반이 넘는 배치에서 더 짧아야 한다는 기준을 충족하지 못했습니다. 두 배치에서 줄인 거리의 비율이 나머지 네 배치에서 늘어난 비율을 합친 것보다 컸습니다.

| 집단 | 배치 수 | 게임 기록 수 | 도구가 더 짧음 | 같음 | 더 김 | 평균 단축률 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 전체 | 6 | 2,826 | 2 | 0 | 4 | 1.44% |
| A | 3 | 7 | 1 | 0 | 2 | 2.52% |
| B | 3 | 2,819 | 1 | 0 | 2 | 0.36% |

## 왜 6개만 비교했나요?

[Dumnić 등 연구진의 PathGame 논문](https://pmc.ncbi.nlm.nih.gov/articles/PMC6535870/)과 [공개 자료](https://github.com/dculibrk/pathgame/tree/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts)를 사용했습니다. [연구진의 처리 방식](https://github.com/dculibrk/pathgame/blob/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/user_path_length.py)에 따라 처음 64건을 건너뛰고, 출발점으로 돌아오지 않은 26건도 제외했습니다.

남은 16,013건의 목적지 배치는 13,180가지였습니다. 서로 다른 사용자 식별자가 둘 이상인 배치는 6개였고, 모두 목적지가 150개 이상이었습니다. 그중 한 배치에만 2,815건이 몰려 있어 **배치마다 같은 가중치**를 줬습니다. 식별자 수가 실제 참가자 수와 같다고 보장할 수 없습니다.

사람이 각 목적지를 처음 방문한 순서를 보존하고 우회 이동을 없앤 뒤, 같은 배치에서 가장 짧은 기록을 골랐습니다. [기존 경로 도구](../nodera/inspection.py)에는 출발점과 목적지 좌표만 전달했습니다. 양쪽 모두 가로·세로 이동 거리의 합을 계산해 출발점으로 돌아오는 거리까지 포함했습니다. 여섯 배치의 거리 합은 사람의 최단 기록이 38,640, 도구가 37,800이었습니다.

배치별 단축률은 사람의 최단 기록에서 도구의 거리를 뺀 뒤 사람의 최단 기록으로 나눈 값입니다. 좌표 목록의 SHA-256 순서로 세 배치씩 나누고, 전체와 A·B 각각에서 평균 단축률이 양수이고 과반 승리여야 통과로 정했습니다. 세 집단 모두 과반 승리에 실패했습니다.

## 어디까지 해석할 수 있나요?

이미 [전체 기록을 분석](route-protocol.md)한 뒤 같은 자료에 새 질문을 던졌습니다. 두 집단은 결과의 일관성을 살펴보기 위한 구분입니다. 독립된 새 표본은 없습니다. 게임은 시간도 평가했지만 여기서는 거리만 비교했습니다. 이 결과로 사람 전반의 능력이나 실제 소요 시간을 판단할 수 없습니다.

각 지점에서 가장 가까운 두 지점까지의 거리를 합산하고, 한 연결을 양 끝에서 두 번 세므로 합을 반으로 나누면 가능한 최단 거리의 하한을 구할 수 있습니다. 어느 쪽도 이 하한에 도달하지 않았습니다. 더 짧은 경로가 존재하는지는 이 검사만으로 알 수 없습니다.

## 다시 계산하기

저장소 루트에서 Python 3.11 이상으로 실행하세요. 첫 두 줄은 원본 압축 파일을 내려받습니다. [분석기](../tools/study_panel.py)는 원본과 기존 코드의 SHA-256을 확인한 뒤 오프라인으로 실행하며, 결과는 새 파일에만 씁니다. 공개할 때는 원본과 참가자별 기록을 제외하세요.

```bash
mkdir -p runs
python3 -c "from urllib.request import urlretrieve; urlretrieve('https://raw.githubusercontent.com/dculibrk/pathgame/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/game_data.zip', 'runs/game_data.zip')"
python3 tools/study_panel.py runs/game_data.zip --out runs/panel.json
cmp runs/panel.json reports/panel/summary.json
python3 -m unittest tests.test_study_panel tests.test_routes
```
