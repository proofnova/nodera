# 알파벳 계산에서 사람과 고정 규칙을 비교했습니다

**28,210번의 판단에서 NODERA의 고정 규칙은 100%, 완주자 91명의 평균은 95.64%였습니다.** 전체 과제에서 가장 높은 사람의 정확도는 99.68%였습니다. 처음 본 식만 따로 비교하면 사람 3명도 만점을 받아 규칙과 동률이었습니다.

예를 들어 `A+3=D`를 보면 A에서 B, C, D로 세 칸 옮깁니다. 도착한 글자가 오른쪽 D와 같으므로 참입니다. 이 규칙은 사람이 직접 작성했습니다. 프로그램은 정리된 다섯 글자를 입력받았고, 사람은 화면을 읽고 키를 눌러야 했습니다. 여기서 확인한 것은 **이미 알려진 규칙을 정확히 적용하는 능력**입니다. 규칙을 스스로 발견했는지, 사람보다 빨리 판단하는지, 다른 문제도 더 잘 푸는지는 이 실험으로 알 수 없습니다.

## 같은 문항끼리 비교한 결과

참가자마다 같은 120개 식을 봤고, 그중 10개는 각각 20번씩 나왔습니다. 어떤 식이 반복되는지와 제시 순서는 사람마다 다를 수 있습니다. 프로그램에도 각 사람이 본 식을 같은 순서와 횟수로 제시했습니다.

| 비교 범위 | 판단 수 | 프로그램 정답률 | 사람 평균 | 사람 최고 | 프로그램 승·무·패 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 전체 | 28,210 | 100% | 95.64% | 99.68% | 91·0·0 |
| 각 식을 처음 봤을 때 | 10,920 | 100% | 94.51% | 100% | 88·3·0 |
| 같은 식을 다시 봤을 때 | 17,290 | 100% | 96.36% | 100% | 88·3·0 |
| 응답 키와 시간을 제한했을 때 | 28,189 | 100% | 95.67% | 99.68% | 91·0·0 |

[채점 전에 공개한 계획](https://github.com/proofnova/nodera/blob/746d93b5df5cdd8642ff63af9df188f146ca4338/docs/alphabet-protocol.md)은 전체 문항에서 프로그램 정확도가 참가자 평균을 넘는지를 첫 번째 기준으로 정했습니다. 사람은 전체에서 26,981건을 맞혔고 차이는 **4.36%포인트**였습니다. 각 참가자의 정확도에 같은 가중치를 주고, 승·무·패는 반올림 전에 판정했습니다. 첫 제시와 반복 제시의 문항 구성이 달라 두 행의 차이만으로 연습 효과를 추정할 수 없습니다.

전체 비교에서는 지정하지 않은 키를 누른 3건을 오답으로 처리하고, 참·거짓 키는 응답 시간과 관계없이 채점했습니다. 마지막 행에서는 잘못된 키 3건과 음수로 기록된 시간 13건, 0~199밀리초 응답 5건을 두 쪽 모두에서 제외했습니다. 원자료에 포함되지 않은 중도 이탈자나 일반 인구에 대한 결론은 내리지 않았습니다.

## 원자료로 다시 확인하기

Morey, Lu, Rouder가 공개한 [Alphabet Arithmetic v1.0](https://doi.org/10.5281/zenodo.3935999)의 [실험 절차](https://richarddmorey.github.io/alphabetArithmetic/)와 [당시 실험 프로그램](https://github.com/richarddmorey/alphabetArithmetic/blob/44e5229/task_code/AA4A.C)을 확인했습니다. 원본 저장소의 [MIT 라이선스](https://github.com/richarddmorey/alphabetArithmetic/blob/44e5229/LICENSE)는 Richard Morey의 저작권을 명시합니다. 여기에는 [집계 결과](../reports/alphabet/summary.json)만 공개합니다.

[원본 ZIP](https://zenodo.org/records/3935999/files/richarddmorey/alphabetArithmetic-v1.0.zip?download=1)을 `runs/alphabet.zip`으로 저장한 뒤 저장소 최상위 폴더에서 실행하세요. Python 3.11 이상이면 됩니다. [채점 도구](../tools/study_alphabet.py)는 원본 파일의 해시를 확인한 뒤 모든 예측을 먼저 확정합니다. 그다음 글자 위치를 정수로 더해 정답을 검산하고 기록된 응답과 채점 결과를 대조합니다. 원본 프로그램은 실행하지 않습니다.

```bash
python3 tools/study_alphabet.py runs/alphabet.zip --check reports/alphabet/summary.json
NODERA_ALPHABET_ARCHIVE=runs/alphabet.zip python3 -m unittest tests.test_study_alphabet
```
