# 지식 지도에서 다음 연구 질문 찾기

수위가 같은데도 하천에 흐르는 물의 양이 달라진다면, 예전에 만든 환산표를 계속 써도 될까? 이 질문에는 하천을 관측하는 방법과 계측 오차를 평가하는 방법이 모두 필요하다. 노데라의 지식 지도는 **한 분야의 질문을 다른 분야의 방법으로 다시 살펴볼 수 있도록** 원자료와 검증 질문을 연결한다.

[기본 목록](../nodera/research_seeds.json)에는 공개적으로 찾아 읽을 수 있는 논문, 지침, 기관의 사업 기록, 문화유산 자료와 작품 정보 36건이 있다. [경제협력개발기구의 프라스카티 매뉴얼 한국어판 표 2.2](https://www.oecd.org/content/dam/oecd/ko/publications/reports/2015/10/frascati-manual-2015_g1g57dcb/9789264268111-ko.pdf#page=62)에 제시된 연구개발 분야 분류의 여섯 대분류에서 여섯 건씩 골랐다. 여러 분야가 겹치는 자료는 여기서 다룰 질문에 따라 한 곳에 배치했다. 세부 학문 전체를 조사하거나 각 분야의 대표성·중요도를 평가한 목록은 아니다.

## 먼저 검색하고, 연결 근거를 확인하기

저장소 루트에서 다음 명령을 실행한다. 기본 목록의 검색과 연결은 인터넷 없이도 가능하다. 지도 파일을 저장할 때는 아직 사용하지 않은 출력 경로를 고른다.

```sh
python3 -m nodera research search water
python3 -m nodera research connect usgs-streamflow
python3 -m nodera research atlas --out runs/atlas.html
```

- **검색**은 원제와 한국어 설명, 질문, 태그 등에서 입력한 낱말을 찾는다. 기본 목록에서 `water`를 찾으면 [미국 지질조사국의 하천 유량 설명](https://www.usgs.gov/water-science-school/science/how-streamflow-measured)과 원제에 같은 단어가 있는 [모네의 〈수련〉](https://www.metmuseum.org/art/collection/search/438008)이 함께 나온다. `하천`이나 `유량`도 검색할 수 있다.
- **연결**은 지정한 자료와 태그가 하나 이상 겹치는 다른 분야의 자료를 찾는다. 공통 태그가 많은 순서로 보이며 개수가 같으면 식별자순이다. 하천 유량 항목과 [미국 국립표준기술연구소의 측정 불확도 지침](https://www.nist.gov/publications/guidelines-evaluating-and-expressing-uncertainty-nist-measurement-results-1994-edition)은 측정과 교정이라는 두 태그를 공유한다. 그림은 제목에 같은 낱말이 있어도 이 연결에 포함되지 않는다.
- **지도**는 생성된 `runs/atlas.html`을 브라우저에서 열어 살펴본다. 화면에서 원자료 링크를 열면 해당 기관의 외부 사이트로 이동한다.

태그는 사람이 편집한 연결 단서다. 같은 태그가 붙어 있어도 한쪽 연구가 다른 쪽의 결론을 뒷받침하는지, 같은 단위와 대상을 다루는지는 원문에서 따로 확인한다.

## 두 자료를 검증 가능한 제안으로 바꾸기

하천의 수위와 유량 관계는 하천 단면의 영향을 받는다. 측정 불확도 지침은 관측값의 불확실성을 어떻게 설명하고 기록할지 다룬다. 두 자료를 함께 읽고 아래와 같은 가상 비교를 설계할 수 있다. 이 예시는 **아직 실행하지 않은 제안**이다.

다음 내용을 새 파일 `notebook.json`으로 저장한다.

```json
{
  "schema_version": 1,
  "sources": ["usgs-streamflow", "nist-uncertainty"],
  "question": "하천 단면이 달라진 뒤 환산표를 갱신하면 유량의 평균 절대 오차가 줄어드는가?",
  "method": "가상의 하천 30개를 정한다. 단면 변화 이후의 첫 20회 관측으로 하천별 환산표를 갱신하고 이후 10회 관측은 평가용으로 남긴다. 같은 수위 관측값에 이전 표와 갱신한 표를 각각 적용한다. 모형의 실제 유량과 비교해 하천별 평균 절대 오차를 초당 세제곱미터로 구한다. 교정 오차의 크기별로도 결과를 기록한다.",
  "falsifier": "30개 하천에 같은 가중치를 주었을 때 갱신한 표의 평균 절대 오차가 이전 표보다 작지 않으면 개선 가설을 지지하지 않는다."
}
```

```sh
python3 -m nodera research review notebook.json
```

검토 명령은 서로 다른 분야의 두 출처가 목록에 있는지, 질문·방법·반증 조건을 적었는지 확인하고 출처와 공통 태그를 붙여 준다. 결과의 `proposal`은 제안 단계라는 뜻이다. 이 명령은 원문을 읽어 주장의 옳고 그름을 판정하거나 위의 가상 하천을 생성해 실험하지 않는다. 실제 비교 전에 모형과 관측 오차의 분포, 난수 시드, 누락 자료 처리 기준도 정해야 한다.

## 다음 사람이 이어받을 때

| 정보 | 확인할 내용 |
| --- | --- |
| 식별자·분야·주제 | `id`로 항목을 다시 찾는다. `field`는 대분류, `topic`은 한국어 주제다. |
| 원제와 링크 | `title`과 `url`로 해당 판본, 작성 주체, 연구 대상과 방법을 확인한다. |
| 읽고 얻은 해석 | `lesson`은 노데라에서 정리한 한국어 해석이다. 원문에 있는 주장과 적용 범위를 대조한다. |
| 후속 질문과 연결 | `question`은 새로 제안한 질문이고 `tags`는 주제를 연결하는 검색어다. |
| 실제 검증 기록 | 사용한 자료의 버전과 권한, 비교 조건, 관측값, 실패한 사례를 연구 기록으로 별도 보존한다. |

**서지정보만으로 연구 결과를 알 수 없다.** 예를 들어 크로스레프에서 가져온 제목과 디지털 객체 식별자는 자료를 찾는 데 쓰인다. 이때 해석과 질문은 비어 있을 수 있다. 제목, 인용 수, 검색 순서나 형식 검사를 연구의 신뢰도 점수로 사용하지 않는다.

공개된 원문도 복제·번역·배포·학습 허가는 자료마다 다르다. 개인 기록과 공동체 지식을 다룰 때는 [미국 의회도서관의 음성 자료 이용 안내](https://www.loc.gov/collections/ancestral-voices/about-this-collection/rights-and-access/)처럼 권리 보유자와 목적별 이용 범위를 확인한다. 허가가 없는 원자료는 연구 노트에 옮기지 않는다. 보건 자료의 질문은 합성 사례와 연구 보고 절차를 다루며 개인에 대한 진료 지침으로 사용할 수 없다.

## 분야별 원자료 찾아보기

아래 링크는 각 기관의 자료로 연결된다. 서로 다른 근거를 비교할 때에는 기술 지침이 정한 기준, 연구가 실제로 관측한 결과, 개별 사례에 남은 기록을 구분한다.

### 자연과학 · `natural`

- [국제단위계](https://www.bipm.org/en/publications/si-brochure) · [하천 유량 측정](https://www.usgs.gov/water-science-school/science/how-streamflow-measured) · [기후 기준 기간](https://data.giss.nasa.gov/gistemp/data_v4.html)
- [항성의 움직임](https://www.esa.int/missions/about-us/directorates/science/gaia) · [생물다양성 기록](https://www.gbif.org/document/80509/principles-of-data-quality) · [통계와 재표집](https://www.itl.nist.gov/div898/handbook/eda/section3/bootplot.htm)

### 공학 및 기술 · `engineering`

- [시스템 타당성 확인](https://www.nasa.gov/reference/5-4-product-validation/) · [측정 불확도](https://www.nist.gov/publications/guidelines-evaluating-and-expressing-uncertainty-nist-measurement-results-1994-edition) · [웹 접근성](https://www.w3.org/TR/WCAG22/)
- [공개 데이터 설계](https://www.w3.org/TR/dwbp/) · [협업 지도 제작](https://www.hotosm.org/en/tools-resources/tech-product-suite/tasking-manager/) · [기술 표준 합의](https://www.rfc-editor.org/rfc/rfc7282.html)

### 의학 및 보건학 · `health`

- [사람 대상 연구 윤리](https://www.hhs.gov/ohrp/regulations-and-policy/belmont-report/read-the-belmont-report/index.html) · [무작위 시험 보고](https://www.bmj.com/content/389/bmj-2024-081123) · [체계적 문헌고찰](https://www.bmj.com/content/372/bmj.n71)
- [기능과 환경](https://www.who.int/standards/classifications/international-classification-of-functioning-disability-and-health) · [환자 안전과 참여](https://www.who.int/publications/i/item/9789240032705) · [지역사회 돌봄](https://keralacalling.kerala.gov.in/collective-compassion/)

### 농학 및 수의학 · `agriculture`

- [연쇄 저수지와 농촌](https://www.fao.org/giahs/around-the-world/detail/sri-lanka-dry-zone/en) · [농업용수 통계](https://www.fao.org/aquastat/en/overview/methodology/water-use/index.html) · [산림 원격탐사](https://www.fao.org/forest-resources-assessment/remote-sensing-survey/methodology/en)
- [농업생태 평가](https://www.fao.org/agroecology/tape-performance-evaluation/en) · [도시 농업과 습지](https://www.fao.org/giahs/around-the-world/detail/mexico-chinampas/en) · [보존 자료의 복구](https://www.seedvault.no/2017/10/27/icarda-seeds-safe-back-in-lebanon-and-morocco/)

### 사회과학 · `social`

- [공동자원 관리](https://www.nobelprize.org/uploads/2018/06/ostrom_lecture.pdf) · [비교 교육평가](https://www.oecd.org/en/publications/pisa-2022-technical-report_01820d6d-en.html) · [연구 결과 재검증](https://www.nationalacademies.org/read/25303/chapter/4)
- [열린 과학 정책](https://www.unesco.org/en/legal-affairs/recommendation-open-science) · [돌봄 노동과 분배](https://www.ilo.org/publications/major-publications/care-work-and-care-jobs-future-decent-work) · [면담 자료 이용 동의](https://oralhistory.org/oha-core-principles/)

### 인문학 및 예술 · `humanities`

- [고고학과 공간 해석](https://whc.unesco.org/en/list/1269/) · [중세 구호 기록](https://geniza.princeton.edu/en/documents/4643/) · [언어와 방언의 식별](https://glottolog.org/glottolog/glottologinformation)
- [미술사와 작품 해석](https://www.metmuseum.org/art/collection/search/438008) · [전통지식과 기록 권한](https://www.loc.gov/collections/ancestral-voices/about-this-collection/rights-and-access/) · [장인의 순회 수련](https://ich.unesco.org/en/RL/compagnonnage-network-for-on-the-job-transmission-of-knowledge-and-identities-00441)

## 다른 질문으로 이어가기

- **재현과 재검증**을 구분하려면 `national-academies-replication`과 `w3c-data`를 함께 살핀다. 같은 자료와 판본으로 결과를 다시 얻은 뒤, 새 자료에서도 같은 경향이 나타나는지 따로 묻는다.
- **지식 전승**을 평가하려면 `compagnonnage-training`과 `oecd-pisa`를 연결한다. 훈련 뒤 낯선 과제로 실력을 비교할 때 두 집단의 과제 난이도와 평가 조건을 어떻게 맞출지 정한다.
- **공동자원 배분**을 다룰 때에는 `ostrom-commons`와 `fao-tank-villages`를 함께 읽고, 전체 공급량과 하류의 부족 기간이 서로 다르게 움직일 조건을 찾는다. [지역과 시대를 가로지르는 25개 사례](civilizations-world.md)에서도 후속 질문을 고를 수 있다.
