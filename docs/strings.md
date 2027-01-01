[홈](../README.md) · [평가 전 등록한 기준](strings-protocol.md) · [채점 전 고정한 코드](https://github.com/proofnova/nodera/blob/de3b7ef6db6d938a8f1e157288f0e61ef0fad1b6/nodera/text_rules.py) · [과제별 채점표](../reports/strings/trials.csv) · [집계](../reports/strings/summary.json)

# 예시 몇 줄로 표의 문자열 정리 방법을 배울 수 있을까?

**외부 문자열 과제 100개에서 49개를 완전히 해결했습니다.** 한 과제에 주어진 예시를 하나씩 가리고 그때마다 남은 예시로 규칙을 다시 찾았습니다. 가린 값을 매번 정확히 맞힌 과제만 완전 해결로 셌습니다. 추측이 맞지 않았거나 답을 내지 못한 과제도 표에 남겼습니다.

## 내 표에 적용해 보기

[예제 파일](../examples/fields.json)에는 `blue river`, `780`을 `RIVER-780`으로 바꾸는 예시 등 세 쌍이 있습니다. 다음 명령으로 처음 보는 두 칸 `gray garden`과 `137`을 정리해 보세요.

```bash
python3 -m nodera research fields examples/fields.json
```

프로그램은 첫 번째 칸의 마지막 단어를 대문자로 바꾼 뒤 하이픈과 두 번째 칸의 값을 이어 붙여 **GARDEN-137**을 제안합니다. `elementary`가 비어 있고 `proposal`에 답이 있으면 여러 연산을 조합한 결과입니다. `graded`는 정답 대조 여부입니다. 사용자가 넣은 입력은 로컬에서만 처리합니다.

- 파일의 `train`에 `input` 배열과 `output`을 가진 예시 1~20개를 넣고, `query`에 새 입력 한 행을 넣습니다. 열은 1~4개, 각 값은 문자열 또는 정수입니다. 모든 행의 열 수와 자료형을 맞추세요.
- 글자 수는 최대 128자, 정수의 절댓값은 10억 이하입니다. 출력은 문자열, 정수 또는 참·거짓입니다. 충돌하는 예시나 정답이 섞인 요청은 거절합니다.
- 실제 파일을 덮어쓰지 않습니다. 예시가 `blue lake → lake`뿐이면 마지막 단어를 고르는 규칙과 뒤 네 글자를 고르는 규칙이 모두 맞을 수 있습니다. 다른 길이의 단어를 추가하고 보류한 행에서 검토하세요.

## 가린 값의 정답률을 어떻게 확인했나요?

[SyGuS-Comp 2019의 Euphony 문제](https://github.com/SyGuS-Org/benchmarks/tree/13c8deb68a873635879c9a69bc78caebd340f646/comp/2019/PBE_SLIA_Track/euphony) 100개에 있는 예시 362개 중 같은 과제에 중복된 한 쌍을 제거했습니다. 같은 입력이 학습용과 시험용에 동시에 들어가지 않습니다. 한 문제의 다른 회차에서는 예시가 겹치므로 361회를 독립적인 시험으로 셀 수 없습니다.

| 평가 대상 | 한 가지 연산으로 완전 해결 | 조합을 허용한 뒤 | 가린 값 정답 수 |
| --- | ---: | ---: | ---: |
| 예시를 가린 뒤 두 쌍 이상 남는 79개 | 36 | **42** | 158 → 189 / 319 |
| 한 쌍만 남는 21개 | 5 | **7** | 15 → 20 / 42 |
| 전체 100개 | 41 | **49** | 173 → 209 / 361 |

주 평가에서는 과제 20개 이상 해결, 완전 해결 3개 이상 추가, 기존 입력 정답 유지라는 세 조건을 통과했습니다. 전체에서 추가된 정답 36개와 함께 **오답 46개, 기권 106개**도 기록했습니다.

프로그램은 각 열에서 단어, 숫자, 위치, 구분자, 길이, 참·거짓 조건 등을 조회합니다. 맞는 단일 연산이 없으면 문자열에 한해 공통 서식과 조각의 조합을 찾습니다. 조합 탐색은 상태 1,024개와 전이 시도 20만 회로 제한합니다. 시범 예시와 정확히 일치해야 제안합니다. 정답, 파일명, 대회 문법, 문제별 풀이를 입력으로 전달하지 않았습니다.

그림에서 쓰던 예시 기반 학습 방식을 문자열용 연산으로 확장했습니다. 이 시험으로 프로그램이 스스로 새 학문을 개척했거나 원작자의 의도를 모두 이해했다고 판단할 수 없습니다. 대회 채점 방식과도 다릅니다.

## 재현하기

```bash
git clone --filter=blob:none --no-checkout https://github.com/SyGuS-Org/benchmarks.git runs/sygus
git -C runs/sygus checkout 13c8deb68a873635879c9a69bc78caebd340f646 -- comp/2019/PBE_SLIA_Track/euphony
python3 tools/study_strings.py --data runs/sygus/comp/2019/PBE_SLIA_Track/euphony \
  --programs-commit de3b7ef6db6d938a8f1e157288f0e61ef0fad1b6 --check reports/strings
```

[채점기](../tools/study_strings.py)는 원본의 해시와 자료형을 확인한 뒤 리터럴 값만 읽습니다. 원본 프로그램을 실행하지 않습니다. 공개 파일에는 입력값과 출력값을 제외하고 과제별 판정 결과와 예측의 해시를 남겼습니다.
