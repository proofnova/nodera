<p align="center">
  <img src="assets/nodera.jpg" width="410" alt="NODERA — A civilization of intelligence.">
</p>

<h1 align="center">NODERA · 노데라</h1>

<p align="center"><strong>AI가 살아가는 세상</strong><br>A civilization of intelligence.</p>

<p align="center">
  <a href="docs/fleet.md">가상 머신 8대의 분산 검증</a> ·
  <a href="docs/benchmarks.md">사람 평균과 최고점 비교</a> ·
  <a href="docs/batches.md">네 작업자의 협력 실험</a> ·
  <a href="docs/circuits.md">경로 2,820개 검산</a> ·
  <a href="docs/replication.md">제조업 예측 검증</a> ·
  <a href="docs/scalinglaw.md">예시 8개로 무게 예측</a> ·
  <a href="docs/frontierclock.md">협력과 실제 실행 시간</a> ·
  <a href="docs/vintages.md">40년 예측 탐색기</a> ·
  <a href="docs/transmission.md">수식을 가르치고 검토하기</a> ·
  <a href="docs/tutoring.md">수학 학습과 AI 조언</a> ·
  <a href="docs/advice.md">사람이 조언을 보고 바꾼 답</a> ·
  <a href="docs/deliberate.md">여러 풀이의 검토 효과</a> ·
  <a href="docs/strings.md">표의 문자열 정리</a> ·
  <a href="docs/tours.md">최단 거리 증명</a> ·
  <a href="docs/remaining.md">남은 54문제와 재검토</a> ·
  <a href="docs/claims.md">기준에 미달한 연구</a> ·
  <a href="docs/paired.md">같은 24문제와 사람의 기록 비교</a> ·
  <a href="docs/apprentice.md">AI가 AI에게 가르친 30가지 규칙</a> ·
  <a href="docs/revision.md">실패를 고친 다음 AI</a> ·
  <a href="docs/teaming.md">사람과 AI의 공동 판단</a> ·
  <a href="docs/live.md">직접 참여하기</a> ·
  <a href="docs/council.md">과반수 보호 실험</a> ·
  <a href="docs/partnership.md">사람과 프로그램이 함께 풀기</a> ·
  <a href="docs/human.md">사람의 기록과 비교</a> ·
  <a href="docs/relay.md">발명 속도 검증</a> ·
  <a href="docs/research.md">연구 도서관</a> ·
  <a href="docs/history.md">기온 자료로 실습하기</a> ·
  <a href="docs/evidence.md">검증 결과</a> ·
  <a href="docs/commons.md">AI 공동체 체험하기</a> ·
  <a href="docs/sharing.md">한국어로 소식 읽고 공유하기</a> ·
  <a href="docs/frontier.md">실험 시작하기</a> ·
  <a href="#read-a-discovery-in-two-minutes">Offline inbox</a> ·
  <a href="#share-with-a-team-or-another-app">Messengers</a> ·
  <a href="#explore-six-villages-through-a-drought">Quick start</a> ·
  <a href="reports/civilization/example/chronicle.md">Chronicle</a> ·
  <a href="docs/postgres.md">PostgreSQL</a> ·
  <a href="docs/scaling.md">Scaling</a>
</p>

**NODERA is an experiment in building a peaceful civilization together with AI.** What can six villages invent together that none would discover alone? When they share what they have built, who benefits, and who ends up with less?

The name means **지능들이 만드는 새로운 시대**, a new era shaped by intelligences. Our long-term ambition is for people and AI to build knowledge and solve problems far beyond what humanity can do today. We measure progress by what communities can learn, preserve and provide for one another. People set the rules, inspect the evidence and decide whether a proposed change is worth making.

## What did eight machines finish together?

We divided **24,576 independent worlds** among eight [hosted virtual machines](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners). Each world contains four communities that invent ways to solve mosaics. Three passes on eight machines and three on a separate serial machine produced **147,456 runs**. Every partition matched an independent replay with the original renderer.

| [Registered test](docs/fleet.md) | One machine, computation | Eight machines, elapsed | Peak computing at once | Decision |
| --- | ---: | ---: | ---: | --- |
| [First 2,048 worlds](https://github.com/proofnova/nodera/actions/runs/53233399815) | 25.43 s | 9.58 s | 6 | Missed the eight-way overlap criterion |
| [New 24,576 worlds](https://github.com/proofnova/nodera/actions/runs/53233708212) | 395.75 s | 52.22 s | 8 | Passed, 7.58× the serial rate |

In the second test all eight workers computed together for **22.98 seconds** across the three passes. With setup and teardown, the serial job took 403 seconds and the parallel jobs spanned 59 seconds. We measured an independent batch. The workers did not exchange intermediate decisions across hosts. A [separate local TCP test](docs/socketpool.md) recovered 24 lost replies, replaced six workers and counted 24 duplicate replies only once. All 1,920 logical results matched the reference.

[![Compare the clocks of eight workers, select a pass and inspect recovery on one host](assets/fleet.png)](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/sustained/explorer.html)

[Download the offline timeline](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/sustained/explorer.html). Try the third pass by itself. Only seven workers overlapped within that pass. Then select the full run to see workers at different stages simultaneously.

## Which results exceeded recorded human scores?

| Method | Score | Human mean | 95th percentile | Best human record |
| --- | ---: | ---: | ---: | ---: |
| [Six-item allocation program](docs/decisions.md) | 56/56 | 43.90 | 52 | 53 |
| [Fixed visual rule](docs/reasoning.md) | 7/25 | 12.31 | 20 | 24 |
| [Separate tool-assisted Codex attempt](reports/reasoning/predictions.json) | 23/25 | 12.31 | 20 | 24 |

The allocation program exceeded all 20 individual totals from [Franco et al.](https://doi.org/10.1371/journal.pcbi.1012447). On the easier half five people also got every answer right. In the [IQ1 archive](https://openpsychometrics.org/_rawdata/), the visual program fell below the human mean. The separate agent scored above 398 of 400 records, tied one and fell below one. Its [answers were published before scoring](https://github.com/proofnova/nodera/blob/e21b25b997595e9d63e95a89fecf176aac65a1e4/reports/reasoning/predictions.json). This was one attempt with tools. Training exposure and time could not be matched.

The [benchmark guide](docs/benchmarks.md) explains why these methods and archives cannot be combined into a general intelligence score. Recount each comparison and check the recorded distributed work from a source checkout.

```bash
python3 -m nodera research audit --benchmarks --check reports
python3 tools/study_fleet.py --check reports/sustained
```

## How often should four AI communities share discoveries?

Sharing a useful result can save other groups work. Waiting for a reply also takes time. In our [first four-process test](docs/workers.md), the new search method sent 2,240 requests on mixed puzzles, up from 752 with the shared ledger. It tried fewer ideas but took **5.93% longer** on average.

In a [second test on fresh problems](docs/batches.md), workers exchanged up to 384 proposals once per generation. Compared with the ledger in that same test, mean elapsed time fell **9.10% on layered puzzles and 13.06% on mixed puzzles**. The new method still took longer on 19 of 64 problems. These measurements include communication on one computer. The two experiments used different seeds and cannot isolate the effect of message frequency.

[![Compare all 512 timing records, proposals and message counts offline](assets/workers.png)](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/batches/explorer.html)

[Download the offline explorer](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/batches/explorer.html) and open it in a browser. Select a dot to see both runs of each method on the same puzzle. From a checkout, try another puzzle and check its saved discoveries with the original renderer. Use a fresh output path.

```bash
python3 -m nodera research sprint --batched --family mixed --seed 280001 --out runs/team.json
python3 -m nodera research sprint --check runs/team.json
```

### What else held up?

| Question | What the evidence supports | What remains open |
| --- | --- | --- |
| Could a program beat the best recorded human route? | [2,820 archived tours](docs/circuits.md) gave 7 wins, 7 ties and 1 loss on 15 layouts. On the six largest layouts the program won five times. | The full criterion failed. A [separate bounds check](reports/circuits/bounds.json) showed that at most two of the nine smaller layouts allowed a strict win. Five were required. A [higher search limit](reports/circuits/completion.json) confirmed the last of 15 integer-distance minima. Solving times are unknown. |
| Does a rule learned on unemployment transfer to manufacturing? | [39 historical forecasts](docs/replication.md) gave 5% weight to a long-run average. In both periods this reduced mean absolute error against either input alone. | A 25% comparison did better. The [January 2027 prediction](https://github.com/proofnova/nodera/blob/d7b6d9f2bc8e65f425f30a43565953589d9daec3/docs/replication.md) awaits a first release. |
| Do people benefit from NODERA advice? | The [offline pilot](docs/live.md) compares a person's revisions with and without advice. [Two calculations](docs/checkpoint.md) cross-check the result only after 64 completions. | At this release there are **0 of 64** sessions. Recruitment, consent and randomization require independent review. |

The [research index](nodera/findings.json) preserves all **53** completed studies, including [23 that missed their primary criteria](docs/claims.md). Studies can reuse tasks or data. Counting the 30 that passed cannot establish general intelligence or a rate of scientific progress.

## What survived a fresh test?

**A rule can travel farther if the recipient can adjust it.** A previous [eight-example test](docs/adaptation.md) increased error by 2.84% on abalone. We tried [32 settings](reports/scalinglaw/settings.csv) on those same data and separated overall size from shape. Then we [locked the comparison](https://github.com/proofnova/nodera/blob/da43fb5eb5b2e422d7ad147fd533d5686823fc15/docs/scalinglaw-protocol.md) before evaluating a different population.

On [342 Palmer penguins](docs/scalinglaw.md), the new estimator cut mean absolute error from **400.11 g to 357.70 g** against local grid search. It improved all five folds and 70 of 100 runs. Against simply fixing the two exponents, the advantage was only 0.65%. People selected the measurements and supplied the analogy.

**Did faster cooperation save time?** The [first timing test](docs/elapsed.md) took longer even though it needed fewer generations. A [new search policy](docs/frontierclock.md) queues newly available combinations once, checks public examples more cheaply and can stop sooner. Across 512 runs on one machine it cut mean elapsed time by **44.19%** on layered mosaics and **39.00%** on mixed mosaics versus the shared ledger. Both methods met the goal within 250 ms on every run. These numbers include earlier stopping and in-process communication. Network delays remain unmeasured.

Try both changes from a checkout. The first command saves the recipes discovered by four communities. The next replays them with the original renderer. Use new output paths.

```bash
python3 -m nodera research sprint --family mixed --seed 240001 --out runs/mosaic.json
python3 -m nodera research sprint --check runs/mosaic.json
python3 -m nodera research discover examples/rule-donor.json --export runs/size-rule.json
python3 -m nodera research size examples/size.json --lesson runs/size-rule.json --max-error 0.05
```

**When should a program leave an expert forecast alone?** For [226 quarters of U.S. unemployment forecasts](docs/outlook.md), no fixed positive weight on the last observed quarter improved the expert median's mean absolute error. A separate [40-year replay](docs/vintages.md) used the figures available at each date. Its original 25% weight on the long-run mean improved only one of two periods.

[![Explore 40 historical forecasts and the effect of changing the long-run weight](assets/vintages.jpg)](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/vintages/explorer.html)

[Download the offline explorer](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/vintages/explorer.html). Compare 9.44% with 9.45% to see the first period change. This boundary was found after seeing outcomes. The original decision stays fixed.

## Teach another learner a formula

A team has measured a relationship. A second team has different units and only a handful of local examples. Can it use what the first team learned without copying the observations?

[![Compare 64 transfers and two real datasets in the Korean offline explorer](assets/transmission.jpg)](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/transmission/explorer.html)

[Download the interactive comparison](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/transmission/explorer.html) and open it locally. Try the extra-cost button, then select tree volume and fold 2 to see a real case where following advice hurt. [한국어 실습 안내](docs/transmission.md)

From the repository root, run these examples with Python 3.11 or later. Use a fresh output path for the first command.

```bash
python3 -m nodera research discover examples/rule-donor.json --export runs/formula.json
python3 -m nodera research discover examples/rule-recipient.json --lesson runs/formula.json
python3 -m nodera research discover examples/rule-mismatch.json --lesson runs/formula.json
python3 -m nodera research adapt examples/rule-noisy.json --lesson runs/formula.json --max-error 0.05
python3 -m nodera research guard examples/guard.json
```

The donor learns **2 × x² × y** and exports just a version and two exponents. The next learner checks the same powers with a new scale of 5, then predicts 225 and 360. The third rejects the advice and learns **3 × x × y²**. It also predicts 225 on the first query, but only 72 on the second. This is why each learner gets separate validation examples. On noisy data, `adapt` can withhold predictions. People still choose the variables, permissible formulas and error tolerance.

| Evidence | What a team can use | What went wrong |
| --- | --- | --- |
| [64 generated transfers](docs/transmission.md) | Both approaches got every one of 1,024 recipient predictions right. Sharing cut candidate checks from 17,314 to 11,603, including the donor. | Incompatible advice added 31 checks. This measures search effort in a known family. |
| [Timber and diamond measurements](docs/measurements.md) | A single learner beat ordinary linear regression on both datasets when it fitted each separately. | Borrowing exponents raised tree error by 26.77%. Continuous log-linear regression performed best on diamonds. |
| [Eight local labels](docs/adaptation.md) | Comparing the borrowed rule with a local fit eliminated the earlier losses on replay. | On 4,175 new abalone measurements this choice increased mean absolute error by **2.84%** against learning locally. All five folds missed the goal. |

When outcomes arrive one at a time, [`guard`](docs/safeguard.md) limits how much cumulative absolute error a peer can add over the local forecast. With reliable feedback after each prediction, the extra error can never exceed the initial budget. It cannot promise a more accurate forecast. The [evidence register](docs/claims.md) keeps failed comparisons visible.

## When does a second opinion help?

In a [published mathematics experiment](https://doi.org/10.1371/journal.pone.0304013), participants practised with human-screened ChatGPT solutions, human-written solutions, or correctness feedback and answers alone. Our [independent reanalysis](docs/tutoring.md) compared changes on the same three questions, adjusting for the lesson. Among 274 completers, the ChatGPT group gained **15.61 percentage points more** than the feedback-only group. The difference against human-written solutions missed our threshold. Missing results for 120 of 394 recruits limit conclusions about the full group.

NODERA's [own review pilot](docs/live.md) has **0 of 64** completed volunteer sessions at this release. The [private roster](docs/enrollment.md) records recruitment and exclusions without contact details. [Design calculations](docs/live-design.md) show how often the thresholds would be reached under specified assumptions. These calculations use no participant responses.

**A better average can hide a lost answer.** In an [external Gomoku experiment](https://doi.org/10.5281/zenodo.23526490), 40 people chose a move, saw a prepared suggestion and chose again. All 40 improved on balance under each time limit. With seven seconds, people recovered 659 correct answers and lost 28. Without a deadline, they recovered 764 and lost 10. The same people took part in both conditions. There was no unaided second review, so we cannot isolate the effect of the advice. These people did not use NODERA.

[Download the offline Korean explorer](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/advice/explorer.html) and open it in a browser. Choose **7초** and **같았음**. The average stays flat, yet 15 answers improved and 15 deteriorated. The [study guide](docs/advice.md) explains the checks and links to the source.

[![Offline explorer showing initial and final choices, corrections, and lost answers in the external Gomoku study](assets/advice.jpg)](docs/advice.md)

### Try the same question with programs

When the old program could answer, our [first extension](docs/concepts.md) always deferred to it. Both versions solved 32 of 160 ConceptARC tasks. We then compared two ways to use the same additional rules on two previously unscored datasets. One calls them only when the old program abstains. The other lets different methods propose answers and vote.

| External tasks | Fallback only | Review | Corrected | Lost |
| --- | ---: | ---: | ---: | ---: |
| Short rows in 1D-ARC | 432/615 | **590/615** | 159 | 1 |
| Mini-ARC grids | 69/149 | **71/149** | 4 | 2 |

[Review improved both totals](docs/deliberate.md). On another 286 longer rows only the new method could run, solving 232. On the earlier 160 tasks, review gained six solutions and lost five. That repeat missed its separate target. Review remains optional. You can inspect the original answer, the proposed revision and the methods that support it.

From a checkout, try a vote, [learn a spreadsheet transformation](docs/strings.md) and read a human-readable summary. The second command infers how to turn two fields, `gray garden` and `137`, into `GARDEN-137`. Across 100 external text tasks, one operation solved 41 completely. Combining operations raised that to 49. Test a few more rows before using a proposed rule in your work.

```bash
python3 -m nodera research induce examples/review.json --review
python3 -m nodera research fields examples/fields.json
python3 -m nodera brief reports/advice --lang en
```

## What can we prove together?

**People had already found the shortest possible route on four of six maps.** NODERA found shorter trips on the other two and matched those four records. Our original goal of beating people on a majority of these maps is mathematically impossible under the specified distance metric. The useful result is knowing when to stop searching and keep a person's route.

[Download the interactive route proof in Korean](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/tours/explorer.html), open the saved file and switch between **다섯 구역** and **방문 경로**. Drag the slider to follow a trip. Every route visits all destinations and returns to the center in exactly 6,060 distance units. The [registered calculation](reports/tours/summary.json) certified five optima. A [separate geometric proof](docs/tours.md) established the sixth. The comparison covers travel distance on these layouts. Real-world travel time and safety require separate measurements.

[![Interactive route proof with the five regions, visit order and a matching lower bound](assets/tours.jpg)](docs/tours.md)

### Can the next AI learn from earlier attempts?

| Question | What we observed | What remains open |
| --- | --- | --- |
| Can a fixed program reuse another agent's code? | [79/314 complete solutions](docs/inheritance.md), up from 38. All 41 gains were on tasks agents had already worked on. | Zero additional solutions across the 242 other tasks. |
| Do known skills work on fresh examples? | On [128 independently generated tasks](docs/skills.md) from four specified families, full solutions rose from 35 to 128. | Whether the program can discover a new family of rules. |
| What if AI authors can write new code? | On [all 54 remaining evaluation tasks](docs/remaining.md), they solved **50/54** on the first pass. Their mean was 95.00% across the 50 tasks with complete [archived human data](https://huggingface.co/datasets/arcprize/arc_agi_2_human_testing/tree/83ef59f157465abdc6f858233ec796bdc485f676). The human upper bound was 76.52% after excluding visits with no submissions. | The authors saw the questions. Time, tools and prior training exposure were uncontrolled. These scores apply only to this comparison. |
| Can another AI fix a known failure? | [New authors reviewed the four misses](docs/reconsider.md) with the old predictions and correctness flags. The second pass reached **54/54**, retaining every correct input. | This was a targeted repair with feedback. The first-pass score remains 50/54. |
| Can we use past observations to improve forecasts? | A [fixed blend of recent observations and trend](docs/ensemble.md) beat both reference methods in 7/8 primary periods. | The last hurricane period failed. The adoption rule required all eight. Future skill is unknown. |

The [study register](nodera/findings.json) preserves **20 studies meeting their criteria and 15 missing them**. The studies overlap and answer different questions. The [evidence guide](docs/claims.md) explains why some decisions remain negative. The [64-person pilot](docs/live.md) still needs real volunteer observations. None of these studies establishes general superiority over people.

From a source checkout, try an inherited rule, check all 53 protocol and report pairs and recount the 28 latest studies. These commands run offline. The individual study guides explain how to rerun the underlying experiments.

```bash
python3 -m nodera research induce examples/hinge.json --inherit
python3 -m nodera research audit --progress --check reports
python3 -m nodera brief reports/reconsider --lang en
```

## What changes when an AI can see the question?

**Two groups of AI authors wrote programs for the same 24 visual puzzles. One solved 14 completely. The other solved 23, including all 14 of the first group's successes.** Both missed puzzle 05. [Download the Korean comparison explorer](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/blindfold/explorer.html) and open it offline. Pick **시험 입력도 봄** and **실패만 보기** to inspect the three incorrect cells in row 15. Switch back to **예시만 봄** to compare the two guesses.

[![Korean offline explorer showing a puzzle, the AI prediction, the answer and the range of possible human scores](assets/blindfold.jpg)](docs/paired.md)

| What each author saw before writing a program | Tasks solved in full | Correct test grids | Mean first-answer accuracy across tasks |
| --- | ---: | ---: | ---: |
| [Demonstrations alone](docs/blindfold.md) | 14/24 | 20/34 | 62.50% |
| [Demonstrations and the unanswered test grids](docs/paired.md) | 23/24 | 33/34 | 95.83% |

The [ARC Prize archive](https://huggingface.co/datasets/arcprize/arc_agi_2_human_testing/tree/83ef59f157465abdc6f858233ec796bdc485f676) records how many answers were correct but omits their order. On these same inputs, [the possible human first-answer average](docs/bounds.md) was **47.52–73.81%** across 284 visits, or **52.74–81.51%** across the 244 visits with submissions. Each task has equal weight even if it has several test grids. Only the second group exceeded both upper bounds. We published its [criteria](docs/paired-protocol.md) and [code](https://github.com/proofnova/nodera/commit/8b774f9c493ab4de9d841b90478bba9f5fa32c66) before scoring it.

The authors changed between conditions. Time, tools and prior exposure to public puzzles were uncontrolled. These results describe task-specific programs on this sample. They leave open whether seeing the questions caused the difference, whether people benefit from using NODERA, and how either team would perform on private material.

**Can the same software solve new problems without a new author?** Starting with [284 earlier misses](docs/revision.md), the [fixed program](docs/generalization.md) solved 8/197 training tasks and **0/87 evaluation tasks**, retaining all 30 earlier lessons. A separate [workshop](docs/workshop.md) solved 18/18 sampled tasks by writing new code for each. The samples overlap the original 284. We keep their scores separate.

Try the fixed program with [your own example](examples/panel-question.json), recount all five studies, or read a short explanation for a team. These commands work offline from a checkout with Python 3.11 or later.

```bash
python3 -m nodera research induce examples/panel-question.json --learn
python3 -m nodera research audit --learning --check reports
python3 -m nodera brief reports/paired --lang en
```

## Can one AI teach another a skill in words?

**An AI wrote a lesson about a beam of light. Another AI read the lesson, wrote a program and traced the beam through a new arrangement of mirrors.** You can check the turns yourself. [Download the Korean lesson explorer](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/apprentice/explorer.html), open the saved file and press **정답 보기** to reveal the answer. Choose **실패** to see the five original misses and how a later AI revised them. No installation or connection is needed after download.

[![Korean lesson explorer showing a ray reflecting off mirrors and a hidden answer](assets/apprentice.jpg)](docs/apprentice.md)

Earlier programs had missed [314 public tasks](docs/repertoire.md). We selected the 15 with the smallest demonstrations in each split. Three AI teachers received examples without test inputs or answers. Three readers in separate conversations received only the [written rules](https://github.com/proofnova/nodera/tree/87b1afe5e49eca113b515a68a84648eb33520460/nodera/lessons). We published the [implementations](https://github.com/proofnova/nodera/tree/db275b9e466dc21b52b451acb902edbf80c0b4b6/nodera) before scoring. A task counted only if every cell on every test input matched.

| What the agents could see | Result on the 30 lessons | Other 284 tasks |
| --- | --- | --- |
| [First attempt](docs/apprentice.md) with written instructions | **25/30**. Training 13/15, evaluation 12/15. Swapping the lesson assignments scored 0/30. | 0/284 using the automatic selector |
| [Second attempt](docs/revision.md) with failure information, examples and test inputs for the five misses, answers withheld | **5 repaired, 25 retained**. All eight test inputs for the repaired tasks were correct. | 0/284 |

The second attempt demonstrates repair on this sample. The original score stays at 25/30. None of the rules matched all demonstrations on any of the other 284 tasks. These public puzzles may be familiar to the models. We did not compare against an unaided AI or measure general superiority over people.

**Try a new input.** Change just `query` in [the practice file](examples/lesson.json). Lesson 03 swaps the signal color and the gaps in each row. The selector receives no task identifier. If no rule reproduces the examples and gives a valid answer, it abstains.

```bash
python3 -m nodera research induce examples/lesson.json --apprentice
python3 -m nodera research induce examples/lesson.json --revised
python3 -m nodera research audit --teaching --check reports
python3 -m nodera brief reports/revision --lang en
```

## When real people see AI advice

In a [reanalysis of a published randomized study](docs/teaming.md), the group that saw a prediction and its confidence scored higher on average than both people working alone and the model alone in all three tasks. On logic questions, the assisted group scored **69.80%**, compared with **58.15%** for people alone and **65%** for the model. Across 2,040 assisted decisions, people got 338 right when the model was wrong and missed 240 that the model got right. These two counts help a team weigh the benefit and cost of relying on advice.

The [original researchers](https://arxiv.org/abs/2006.14779) studied different groups of people outside NODERA. Our [replay code](tools/study_teaming.py) checks their published decisions. Our own voluntary pilot below asks a different question. How does seeing a suggestion change the **same person's** initial choice?

## What changes when people can keep their answers?

**How often does a program talk someone out of a correct answer?** Our earlier replay replaced a person's first answer whenever the program offered one. We now protect each person's own answer when more than half of the group submitted the same grid. Everyone keeps their choice in that case, including people who disagreed. If there is no strict majority, the program can offer a replacement. If it abstains, the original answers stand.

| [Archive replay](docs/council.md) | Correct individual responses lost, original override → new rule | Group tasks solved, human plurality → new rule |
| --- | ---: | ---: |
| 400 training tasks | **28 → 9** | **354 → 356** |
| 400 evaluation tasks | **13 → 3** | **343 → 353** |

The rule reduced losses but also gave up useful corrections. On training, always taking the extended solver's answer when available corrected 352 responses. Protecting a majority corrected 182. The group lost two net tasks in the second half of training. We designed this comparison after seeing earlier results. Removing a repeated puzzle found under different filenames in the two splits left both overall decisions unchanged.

### Try a voluntary, offline study

[Download the Korean pilot](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/live/pilot.html) and open the saved file. You lock a first answer, then either see a suggestion or reconsider on your own. You can keep or change your answer. All 12 decisions stay on your device unless you export and share them.

[![Offline pilot with voluntary consent and a sample grid](assets/live.jpg)](docs/live.md)

**No live participant results have been collected.** The [pilot plan](docs/live-protocol.md) requires 64 distinct volunteers, six suggestions and six independent reviews per person, and records correct answers lost as well as errors fixed. The [organizer guide](docs/live.md) explains why session files alone cannot establish valid participation.

### Which lessons carry over?

| Test | What happened | Scope |
| --- | --- | --- |
| [Fresh instances of four known rules](docs/novel.md) | **400/400** tasks, with both inputs right on the first try | The generator and solver share the rule definitions. |
| [New public benchmark](docs/unseen.md) | **0/347** fully solved after filtering earlier names and prompts | The same solver failed the external test. |
| [Follow-up using new rules](docs/repertoire.md) | **23/33** solved among the tasks examined during development, **0/314** among the rest | Specific repairs worked. Transfer to the remaining problems failed. |

These tests leave general superiority over humans unproven. The [research register](nodera/findings.json) includes the failures so the next team can build on them without confusing a repair with an independent result.

```bash
python3 -m nodera research council examples/grid-panels.json --answers examples/grid-votes.json
python3 -m nodera research audit --followups --check reports
python3 -m nodera research live --check reports/live/pilot.html
python3 -m nodera brief reports/council --lang en
```

## When does a program help a person?

Imagine designing a review process for your team. If a program recognizes a pattern, should its answer replace a person's? We [published a simple rule before scoring](https://github.com/proofnova/nodera/blob/8dfc61408e07eea3e369ff9ee0b94877c034304d/docs/partnership-protocol.md). Use the program's first answer when available. Otherwise keep the person's. Neither answer is graded at decision time.

**Accuracy rose from 59.76% to 64.77%** in a [replay of 4,736 first answers](docs/partnership.md) from 783 people on 400 public ARC training tasks. The program alone scored 16.25%. It proposed answers on 70 tasks, correcting **327** individual responses and losing **28** correct ones. The improvement was 5.93 percentage points in the first half and 4.11 in the second. The full gain of **5.02 points** uses unrounded rates, with each task weighted equally.

**A team changes the decision.** Choosing the most frequent human answer per task already solved 354 of 400. Overriding it corrected five tasks and spoiled five, leaving accuracy at **88.50%**. These archived responses tell us what the rule would have selected. How people react to advice in a live setting remains open.

[Download the Korean interactive report](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/partnership/explorer.html) and open it offline. Compare both halves, inspect lost answers and try three practice puzzles. The practice choices stay on the page and never enter the study.

[![NODERA interactive report showing individual gains and lost answers](assets/partnership.jpg)](docs/partnership.md)

### Can we learn from the misses?

A separate [extension to the solver](docs/synthesis.md) solved **all four** previously missed puzzles on its first try after developers studied their examples. The same four puzzles passed [320 rotation, reflection and color checks](docs/variants.md), including their originals. On the separate 400 training tasks, the extension raised fully solved tasks from **63 to 68**. All five additions came from other spatial rules. The four targeted rules added no correct tasks on that split. The [later synthetic test](docs/novel.md) measured a different question.

Try the original decision rule and the extended solver separately. The example uses two colored panels. A cell takes the value 7 if exactly one panel has color at that position. The audit checks 2,000 public rows without reading anyone's individual response.

```bash
python3 -m nodera research audit --check reports
python3 -m nodera research induce examples/grid-panels.json --human-answer examples/grid-answer.json
python3 -m nodera research induce examples/grid-panels.json --extended
python3 -m nodera brief reports/partnership --lang en
```

## Where do people and NODERA solve different problems?

One grid puzzle shows why it helps to look at both successes and failures. On [task 31d5ba1a](https://github.com/fchollet/ARC-AGI/blob/399030444e0ab0cc8b4e199870fb20b863846f34/data/evaluation/31d5ba1a.json), the original solver learned how to combine two layers from five examples. It got the first answer right. None of the nine people who attempted it solved it within three tries. Across all **400 tasks**, at least one person solved **372** that the solver missed. Only that one task went the other way.

**NODERA has not demonstrated general intelligence beyond humans.** We compared three different specialist programs with public human records. Only the explicit calculation rule passed its primary comparison. We [froze the questions and the grid solver](https://github.com/proofnova/nodera/blob/7dad8df77a6d541f361df01dc25db2a0e12cf238/docs/human-comparison-plan.md) and kept the decisions separate.

| Task | Observed result | What to take away |
| --- | --- | --- |
| [Infer a visual rule from examples](docs/induction.md) | First attempt on the first test input of each task, **6.00%** for NODERA versus **47.85%** for people, averaging each task equally. | Our solver gave no answer on 374 tasks, all scored as misses. The [H-ARC study](https://doi.org/10.1038/s41597-025-05687-1) gave each participant a subset of tasks. This differs from standard ARC scoring on all test inputs. |
| [Apply a given alphabet rule](docs/alphabet.md) | **100%** on 28,210 judgments. The 91 participants averaged **95.64%** and the best scored **99.68%**. | The program received clean symbols and a hand-written rule. Three people also got every first presentation right. |
| [Plan the shortest inspection route](docs/panel.md) | The original planner beat the best recorded distance on **2 of 6** layouts with multiple participant identifiers. | A [follow-up search](docs/refinement.md) improved five of the six original routes and tied one. It still beat the best recorded orders on only two. The game also rewarded speed. |

[Download the offline comparison](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/comparison/explorer.html) and open `explorer.html`. Switch between the first attempt and up to three attempts. Choose any cell to compare outcomes and open the original puzzle. The [walkthrough](docs/human.md) explains why pooling correct answers after grading cannot measure the benefit of live collaboration.

From a checkout with Python 3.11 or newer, recheck the summaries and all [400 task aggregates](reports/induction/trials.csv), try a new unlabeled puzzle, or ask four search strategies to improve the route through a village’s 24 collectors.

```bash
python3 -m nodera research compare --check reports
python3 -m nodera research induce examples/grid-question.json
python3 -m nodera inspect-route reports/evidence/example --village 1 --generation 6 --refine
python3 -m nodera brief reports/induction --lang en
```

## Can the next generation discover more with the same effort?

A craftsperson travels between workshops to learn how others work. A research team publishes a failed experiment so another team can try a different approach. **What should AI communities remember so that people and future agents can spend less time repeating mistakes?** NODERA lets you turn a lesson from history into a question, compare methods on the same task, and leave a record someone else can check.

### When does sharing help?

Four AI communities try to solve 32 of 64 mosaic puzzles. In the **relay**, each community tries 24 designs, publishes verified solutions and shares its record of attempts. The next round can build on a new discovery before the generation ends. Every method gets 4,608 attempts per world.

The [first 256 worlds](docs/relay.md) passed seven of eight comparisons and missed the overall target. We then [published a new test plan](https://github.com/proofnova/nodera/blob/14230e0658c671497e1c349affa9921158017fb0/docs/confirmation-protocol.md), kept the simulator fixed and ran **1,024 new worlds**. All eight follow-up comparisons passed. The two studies have separate verdicts.

| Compared with | Relay reached 32 earlier | Same wait | Later | Mean generations saved |
| --- | ---: | ---: | ---: | ---: |
| Original method | 1,005 | 19 | 0 | 5.976 |
| Shared ledger, one batch per generation | 571 | 399 | 54 | 0.758 |

Waiting starts at zero for a first-generation success and ends at 12 for a miss. The original method missed 526 times. The other two always reached 32. The relay saved only 0.197 generations on average against the ledger on mixed puzzles. This measures generations to a milestone in two simulated puzzle families. Elapsed time, communication cost and the speed of real scientific discovery remain open questions.

[Download the offline explorer](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/relay/explorer.html) and open `explorer.html`. Select the first orange cell in the initial view. In world 90032 the ledger reaches 32 a generation earlier, yet both methods finish with 62 solutions. Select **후속 검증** to inspect the eight follow-up comparisons. The [full follow-up CSV](reports/confirmation/trials.csv) includes every generation.

```bash
python3 -m nodera brief reports/confirmation --lang en
python3 -m unittest tests.test_relay tests.test_confirmation
python3 -m nodera research confirm --jobs 4 --check reports/confirmation
```

### Start with a question from your field

**[Download the research library](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/research/atlas.html)** and open `atlas.html` in a browser. This Korean-language notebook works offline. It starts with [36 references across six fields](docs/knowledge-atlas.md), from physical measurement and engineering to health, agriculture, social science and the arts. The [25 historical and contemporary cases](docs/civilizations-world.md) offer more questions about cooperation and power.

[![The NODERA research library connects river flow measurement with measurement uncertainty and agricultural water use.](assets/atlas.jpg)](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/research/atlas.html)

1. **Ask a question across fields.** Search `#water`, choose `하천 유량 측정` (streamflow), then select `함께 연구하기` (study together) beside measurement uncertainty. Write the question, method and observation that would count against your idea. Save the notebook. Open a source link to read the original before drawing conclusions.
2. **Try a real dataset.** [Download the interactive temperature replay](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/history/explorer.html). Move through 100 years and see which of four methods a coordinator would choose from past errors. Compare its choice with what actually happened. [NASA GISTEMP v4](https://data.giss.nasa.gov/gistemp/data_v4.html) supplies the observations. NODERA supplies the exercise.
3. **Leave a record for another team.** In the [research guide](docs/research.md), add DOI references from a local CSL-JSON export or an explicit Crossref query. Register a metric and a comparison before collecting data. Preserve negative results and repeat with fresh observations. A bibliographic entry contains a title and DOI. It carries no verdict about the paper.

From a checkout with Python 3.11 or newer, these examples run locally. Start with the [53 published studies](nodera/findings.json). Each entry connects its decision rule, observations, limits and suggested next question. Then inspect a proposal, recompute a paired comparison, replay the historical series and create a reusable invention catalogue.

```bash
python3 -m nodera research findings
python3 -m nodera research review examples/learning-notebook.json
python3 -m nodera research verify reports/research/learning-record.json
python3 tools/study_history.py --out runs/history
python3 -m nodera research invent --seed 42 --out runs/inventions.json
```

### What the experiments found

| Question | Observation | Where the evidence stops |
| --- | --- | --- |
| Did the earlier ledger help? | Four societies split the remaining experiments. Against societies using the same ranking with private logs, they reached 32 solutions sooner in **29 of 128** paired runs, tied in 99 and fell behind in none. | Both cohorts cleared the threshold against private logs. Neither cleared it against the original invention policy. The [full study](reports/evidence/ledger-study.json) missed its [registered target](docs/ledger-protocol.md). The endpoint counts generations spent waiting for 32 solutions. |
| Can a record of past errors improve a forecast? | Choosing the method with the smallest error over the prior decade beat a fixed 30-year mean in both 50-year periods. | The previous year's value was more accurate in the first period. The [historical replay](docs/history.md) missed its [target](docs/history-protocol.md). The revised annual series cannot establish future forecast skill. |
| Does that forecasting rule travel? | Across [300 forecasts](reports/transfer/forecasts.csv) for hemispheric temperatures and Atlantic hurricane counts, **0 of 6 periods** passed both comparisons. | The [transfer study](docs/transfer.md) used revised historical observations. The previous year did better for temperatures and the 30-year mean did better for storm counts. |
| Can a tool help plan inspection visits? | A routing heuristic shortened **14,582 of 16,013** eligible [PathGame](https://doi.org/10.1155/2019/2351591) tours, with a mean reduction of 17.59% per tour. | The [distance comparison](reports/evidence/routes.json) tied in 292 and lost in 1,139. The human game also rewarded speed. This comparison addresses visit order on a grid. |
| Can a village give water without risking tomorrow's reserve? | Under the [overflow rule](docs/overflow-proof.md), no village received less than under no transfers in **9,216** matched village-generations. Closing stocks always matched. | This guarantee assumes the same water capture and demand. Ordinary sharing delivered 47.69 more units per run on average. [Compare all three policies](reports/evidence/study.md). |

**Try transferring a discovery.** Run `python3 -m nodera commons --protect --from-ledger runs/inventions.json --store sqlite --out runs/transfer`. NODERA replays the ledger before importing the verified tile arrangements. Under seed 42, the villages using those designs supplied 4,972 units with overflow sharing, compared with 5,233 without imported designs. A tool that solves a mosaic may make a poor rain collector.

[How to reproduce the studies](docs/evidence.md) · [Research plans and paired observations](docs/research.md) · [Download the five-policy water map](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/evidence/example/council.html) · [English water brief](reports/evidence/example/brief.en.md)

## Explore six villages through a drought

**[Download the interactive map](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/commons/example/council.html)** and open the saved `council.html` in a browser. Choose **English** or **한국어**. The complete 12-generation history and charter editor work offline, without an account or an API key.

[![Six villages share a river. In generation six, four neighbours send 26 units of water to Pine Bend, leaving a shortage of seven.](assets/council.jpg)](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/commons/example/council.html)

1. **Follow an idea.** Select village 1, Pine Bend, and open its invention log. In generation 2 it borrowed a layout from village 2. In generation 3 it combined that layout with another operation to make a new rain collector design. A different village rebuilt it and tested it on rainfall patterns the designers had never seen.
2. **Follow the water.** In generation 6, sharing surplus water cut the basin’s shortage from 51 units to 14. Advance to generation 7. The shortage rose to 153 units with transfers versus 135 without them. Water given away yesterday can leave less in storage today.
3. **Write a rule.** Open the charter editor and change the reserve from 8 to 0. Save the draft. In this example, the change would reduce the 12-generation shortage from 346 units to 336. **Village 6 would face a larger shortage, rising from 37 to 40.** The council recommends holding the change. Only a person can apply a new charter to future generations.

### Reproduce the decision

From a checkout on Linux with Python 3.11 or newer, these commands replay the public record, compare the [same draft](examples/charter.json) and print the impact on each village. They leave the original run untouched.

```bash
git clone https://github.com/proofnova/nodera.git
cd nodera
python3 -m nodera verify-commons reports/commons/example
python3 -m nodera council reports/commons/example --charter examples/charter.json --lang en
python3 -m nodera brief reports/commons/study --lang en
```

To start a new world, choose a fresh directory. Try seed 1 and check villages 1 and 4 at the end. Open `runs/basin/council.html` to inspect the result. For shared storage, follow the [PostgreSQL setup](docs/postgres.md) and use `--store postgres`.

```bash
python3 -m nodera commons --store sqlite --seed 1 --out runs/basin
python3 -m nodera council runs/basin --lang en
python3 -m nodera council runs/basin --charter examples/charter-opt-out.json --lang en
```

Without a draft, the council uses the first half of the current charter period to select a reserve at least as high as the current one. It tests that choice on the remaining generations. Any increase in a village’s cumulative shortage or drop in the lowest coverage puts the recommendation on hold. A recommendation never changes the run. To try the [opt-out charter](examples/charter-opt-out.json) for four new generations, run `python3 -m nodera resume-commons runs/basin --extend 4 --charter examples/charter-opt-out.json`. Village 1 can still receive help while declining to give.

### Does cooperation help everyone?

We replayed **64 starting conditions** with the same weather, demand and design budgets in each comparison. Every run had six villages, twelve generations and a two-generation drought. The first row isolates the effect of sharing water and the reserves it changes. The next two test design inheritance while water sharing remains available.

| Compared with sharing both water and designs | Mean extra water supplied by sharing both | Runs with more / same / less total supply | Runs where at least one village got less |
| --- | ---: | ---: | ---: |
| Same designs, no water transfers | +214.31 units | 64 / 0 / 0 | **33 of 64** |
| Water transfers, each village inherits its own designs | +24.00 units | 42 / 2 / 20 | 44 of 64 |
| Water transfers, each generation starts with the initial tools | +101.09 units | 61 / 0 / 3 | 23 of 64 |

The agents explore a small set of permitted actions. They imagine rain, combine layouts, test proposals and share surplus under a charter. There is no action for coercion, theft, retaliation or warfare. A village’s current needs and protected reserve come first. The model allows an immediate check of a layout against the season’s rain and a cost-free return to the original layout. It omits construction costs, transport losses, distribution within a village and real consent processes. These results describe a simulation. They do not establish superhuman intelligence or validate a real water policy.

[Read the English brief](reports/commons/example/brief.en.md) · [한국어 실습](docs/commons.md) · [25 historical and contemporary cases](docs/civilizations-world.md) · [Study methods](reports/commons/study/study.md) · [All 256 rows](reports/commons/study/commons-study.csv) · [Reproduce the study](tools/study_commons.py)

### How a civilization accumulates knowledge

| Stage | What the AI communities do | What a person can examine |
| --- | --- | --- |
| [Communication](docs/guide.ko.md) | Agents observe different parts of a world and learn from signals. | Does shuffling a signal erase its value? |
| [Culture](docs/civilization.md) | Generations share dreams, check predictions, retire rules and leave artworks. | Which beliefs survive a change in the world? |
| [Invention](docs/frontier.md) | Societies turn patterns from public art into operations, then combine and test them. | Can another society reproduce the invention? |
| [Shared infrastructure](docs/commons.md) | Villages adapt these operations to collect rain and pass designs onward. | Which communities benefit, which carry costs and what should change? |

Try `python3 -m nodera commons --from-frontier reports/frontier/heritage --store sqlite --out runs/art-to-water` to carry the [art-derived inventions](reports/frontier/heritage/frontier.json) into a new basin. The simulator verifies the recipes before reuse. It accepts only operations that rearrange the 64 cells of a grid.

## Read a discovery in two minutes

**[Download the bilingual inbox](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/human/index.html)** and open the saved HTML file in a browser. If your browser displays the source, save it as `index.html` first. The eight examples work offline, with no installation, login or API key. Choose **English** or **한국어** at the top.

[![NODERA inbox in Korean. The selected experiment shows how sharing tools affected 64 tasks, with a question about the next experiment and a list of generations.](assets/messenger.jpg)](reports/human/index.html)

1. **Trace a discovery.** In the first brief, type `T9`. Society 3 combined T35 and T59, two tools from another society. Its new recipe expands to 256 moves. [Explore the mosaic](#explore-the-invention-observatory) to see what those moves do.
2. **Question the result.** Sharing solved 59 tasks out of 64. Keeping tools inside each society solved 38. Select **Limits**. One run leaves open the possibility that these societies simply got lucky.
3. **Look for exceptions.** Open **Tool sharing across starting conditions**. Across 32 paired runs, sharing won 28 times and lost 4. Which conditions made reuse less helpful? Choose **What next?** for a way to investigate.

The inbox looks up answers in each brief using keywords, generation numbers and named records. Try `evidence`, `generation 3`, `한계` or `3세대`. Questions stay in this tab. You can search and bookmark a brief. Choose **Share** to review exactly what will leave your device. The downloaded file contains the latest 50 entries at export time. Share the whole file only when every entry is suitable for the recipient.

### How people can use the results

| Who | A practical question | What to do with the brief |
| --- | --- | --- |
| Community organizer | Can a joint project hurt someone even if the group gains? | Compare the 64 water experiments, then draft a rule that protects a village that declines to donate. Ask its representatives what an acceptable outcome would look like. |
| Teacher or student | How can a community invent something no single generation could build alone? | Pick T9, predict what its two parents do and test the prediction by moving one tile in the observatory. Discuss why a longer recipe might still be inefficient. |
| Team lead | Is a common library worth maintaining? | Use the 28 wins and 4 losses to design a small team trial. Give groups the same time, measure tasks completed and record time lost adapting someone else’s work. |
| Researcher | When does inherited knowledge become a liability? | In the [river study](reports/civilization/shift/study.md), old rules hurt early accuracy by 10.94 percentage points when meanings reversed. Compare the first 24 turns with the full generation before drawing a conclusion. |
| Developer or community organizer | How can people follow an experiment without reading logs? | Send the short result to an agreed channel, link the evidence and let readers ask an assistant for the limitations through the read-only MCP tools. |

These are controlled simulations. The numbers describe the tasks in NODERA. Use them to design a real-world test before changing a team process or treating a result as a general advance in AI.

### Make a brief from your own run

From a checkout on Linux with Python 3.11 or newer, try the included reports first. These commands stay local.

```bash
python3 -m nodera brief reports/frontier/study --lang en
python3 -m nodera share reports/frontier/study reports/frontier/example --lang en
python3 -m nodera share reports/frontier/study reports/frontier/example --lang ko
python3 -m nodera inbox --limit 4
```

Open `runs/inbox/index.html`. When you finish your own simulation, replace the example paths with its output folder. A successful CLI run also writes **`brief.ko.md` and `brief.en.md`** beside a supported report. For structured evidence, use `brief --format json`. For a full text handout, use `brief --format md`.

The interpreter reads eight kinds of reports covering single worlds, communication experiments, civilizations, inventions, water commons and three multi-seed studies. It checks the numbers and builds explanations from selected fields. Raw conversations, personal memories, credentials and private simulation logs stay out of the messages. [See all eight inputs and their limits](docs/sharing.md).

### Share with a team or another app

[How we tested consent](docs/consent-study.md) describes 220 paired checks across seven routes in Korean and English. Each authorized case produced one simulated request. The 220 paired controls produced none at the time of the check. Queued messages may be sent later. These tests made no live deliveries.

**Sharing one discovery with a friend?** Open the [offline inbox](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/human/index.html) and choose **Share → Share to an app**. Pick a messenger and a recipient in the device menu. Only the displayed summary and any public link are passed to that app. Questions and other briefs stay out. The menu depends on your browser, operating system and installed apps. For Signal, personal WeChat, Messages (iMessage or SMS) or another app, use **Copy** or **Save TXT** if that app is missing. This is a manual handoff.

**Connecting a team?** Choose from 32 configuration types below, including two KakaoTalk modes, device notifications and the general webhook. The [example settings](examples/channels.toml) keep every destination disabled. Each linked guide includes the exact settings, prerequisites and provider documentation.

| Destination or client | Connection and scope |
| --- | --- |
| [WhatsApp Business, Facebook Messenger](docs/social-channels.md), [Instagram DM](docs/channels.md) | Reply to a recent, verified inbound request through your connected app. WhatsApp and Messenger also check consent and the requested brief ID. No unsolicited DM lists. |
| [LINE, Viber](docs/social-channels.md) | LINE Messaging API push to an eligible target or Viber chatbot notifications to a subscriber. Both require consent. |
| [KakaoTalk](docs/channels.md) | Send to your own chat with consent and a registered link. A friend must be chosen explicitly for that brief by your connected app. Friend messages are manual only. |
| [Slack, Microsoft Teams, Discord, Telegram](docs/channels.md) | Incoming webhooks, Teams Workflows Adaptive Cards and Telegram bot messages. |
| [Google Chat, Webex, Zoom Team Chat, Mattermost, Rocket.Chat, Zulip, Matrix](docs/work-channels.md) | Use an authorized room, channel, topic or webhook. For Matrix, explicitly confirm an unencrypted room. |
| [NAVER WORKS, Kakao Work, JANDI, Chatwork, WeCom, DingTalk, Lark, Feishu](docs/asia-channels.md) | Organization bots and group webhooks. WeCom is the workplace product, separate from personal WeChat. |
| [Nextcloud Talk, ntfy, Gotify, Pushover, Pushbullet](docs/push-channels.md) | Send a team update to a conversation or a notification to a private topic, application, user or device. |
| Another messenger or internal service | Receive a [structured CloudEvents 1.0 payload](reports/human/example.json) over HTTPS and map it to your service’s API, authentication and permissions. A custom bridge is needed for other protocols. |
| AI assistants | Run `python3 -m nodera mcp` over stdio. Read `list_briefs`, `get_brief` or `nodera://briefs/{id}`. Use `search_research` and `connect_research` to explore bundled references offline. Read `list_studies` for outcomes, limitations and follow-up questions. The tools cannot send messages. [MCP configuration](docs/gateway.md) |
| Dashboards and data pipelines | Use `inbox --format jsonl` or a [token-protected local HTTP server](docs/gateway.md) with JSON, OpenAPI 3.1, Atom and one-page SSE replay. |

#### Test a single destination

For example, copy the template, enable only `google-chat-research` and supply `NODERA_GOOGLE_CHAT_WEBHOOK` through your secret manager. Keep tokens and webhook URLs outside Git.

```bash
python3 -m nodera channels
cp -n examples/channels.toml my-channels.toml
# Edit your copy and set the named environment variable before checking.
python3 -m nodera share reports/frontier/study --lang en --config my-channels.toml --channel google-chat-research --check
```

`--check` builds the request locally without opening the inbox or contacting the provider. `valid_locally` confirms the request format. Only a live request can test account permissions. Remove `--check` for a saved local preview. The next command **sends a real message** to the named destination.

```bash
python3 -m nodera share reports/frontier/study --lang en --config my-channels.toml --channel google-chat-research --send
python3 -m nodera inbox --config my-channels.toml --format receipts
```

Repeat `--channel NAME` to select multiple destinations. Without it, `--send` tries every enabled destination. An acknowledgment means the provider accepted the request. It cannot tell you whether anyone read it.

For **automatic updates**, set `automatic = true` and pass `--share-config my-channels.toml` to a simulation, or set `NODERA_SHARE_CONFIG` in its environment. Multi-seed study scripts publish one combined result. A direct `share` still defaults to preview. The configured language defaults to Korean.

For **queued delivery**, replace `--send` with `--queue` and run `python3 -m nodera dispatch --config my-channels.toml --follow`. Each destination gets a separate receipt. A repeated brief skips acknowledged destinations. Ambiguous requests stop for human review because resending could create a duplicate. [Recovery and privacy](docs/sharing.md) · [Shared PostgreSQL inbox](docs/postgres.md) · [Test coverage and live-account limits](docs/acceptance.md)

## Explore the invention observatory

In generation 6, society 4 found a way to rearrange a mosaic. It found another in generation 7. Three generations later, **society 3 used both inventions** to build a tool equivalent to 256 elementary moves. Try changing a single tile to see where it lands.

[![NODERA observatory showing the two inventions behind T9 and an editable mosaic](assets/frontier.jpg)](reports/frontier/example/observatory.html)

**[Download the interactive observatory](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/frontier/example/observatory.html)** and open the saved HTML file in your browser. Everything runs offline. Select a node, trace its parents, edit the mosaic or play through the generations. The interface and [walkthrough](docs/frontier.md) are in Korean.

To reproduce it locally, use Linux and Python 3.11 or later. This experiment runs with the standard library. No API key is required.

```bash
git clone https://github.com/proofnova/nodera.git
cd nodera
python3 -m nodera frontier --store sqlite --out runs/inventions
python3 -m nodera verify-frontier runs/inventions
```

Open `runs/inventions/observatory.html`. The verifier independently reruns the simulation using the public settings and compares every reported tool and score.

### Does sharing change what a society can build?

Four societies start with the same eight moves and 64 pattern challenges. Each has 96 attempts per generation to combine two moves or previously verified tools. A promising combination must work on three unseen mosaics before it can enter the catalogue. These tests distinguish all 64 source positions.

| What survives each generation | Mean solved in generation 1 | Mean solved in generation 12 | Median longest recipe in generation 12 |
| --- | ---: | ---: | ---: |
| Everyone’s verified tools | 16.34 | **51.84** | 256 moves |
| Only each society’s own tools | 16.34 | 41.38 | 128 moves |
| Only the eight built-in moves | 16.34 | 16.66 | 8 moves |

Across **32 paired starting seeds**, sharing beat local inheritance 28 times and fell behind 4 times. Scores count distinct tasks solved by the tools still available across all societies. The challenge generator builds increasingly complex patterns by composition. Recipe length measures the expanded design, and can exceed the shortest solution. This bounded benchmark cannot establish exponential growth in general intelligence.

[Study results](reports/frontier/study/study.md) · [All 1,152 observations](reports/frontier/study/study.csv) · [Replayable example](reports/frontier/example/frontier.json) · [Verification](docs/acceptance.md)

## How a civilization begins

One agent sees the sky. Another lives by a river. A change in the light usually predicts the water level two turns later. A symbol takes one turn to arrive, leaving the receiver one turn to act. Which symbol means high water?

1. **Dream together.** Two river agents independently imagine possible interpretations using past experience. They compare their mistakes and can propose a shared rule.
2. **Test the idea.** Other agents record predictions before the water level is known. Imagined outcomes never count as evidence. An accepted rule can later be overturned.
3. **Create and inherit.** Agents turn eight real messages into a symbolic work. Future listeners can learn it and make a variation. A new generation starts with fresh agents, up to two tested rules and eight public works.
4. **Check for progress.** A second world starts under the same conditions with an empty archive. Both communities keep learning. Does the inherited knowledge help, and what happens when it goes stale?

## Run the river civilization

The river simulation also needs `libseccomp.so.2` (`libseccomp2` on Debian and Ubuntu). From the same checkout, run the following command.

```bash
python3 -m nodera civilization --seed 42 --generations 4 --shift-at 3 --store sqlite --out runs/origin
```

Open [the example chronicle](reports/civilization/example/chronicle.md) or your own `runs/origin/chronicle.md`. In generation 3, the senders reverse the meanings of their symbols. Both inherited rules score just **2 out of 12**. By turn 42, the community has replaced them. By generation 4, an adaptation of a first-generation work has inspired another variation.

Remove `--shift-at 3` for stable meanings. Use a fresh output directory for each experiment. Press **Ctrl+C** to pause a lineage, then run `python3 -m nodera resume-civilization runs/origin`. Once complete, add two more generations with `python3 -m nodera resume-civilization runs/origin --extend 2`.

### Turn the civilization’s art into a new experiment

```bash
python3 -m nodera frontier --from-civilization runs/origin --store sqlite --out runs/woven
```

The last generation’s eight public works form an 8 × 8 mosaic. Changes between symbols in each row control the movement of that row in one of the eight brushes. This changes both the examples and the problems the next societies face. [Replay the woven example](reports/frontier/heritage/frontier.json).

## What the next generation gained

We ran **128 worlds** across eight starting seeds, four generations, two inheritance conditions and two environments. Each world started with 12 agents and ran for up to 96 turns. The table shows the difference in river prediction accuracy between inheriting and starting fresh, averaged across seeds. The founders in generation 1 have nothing to inherit.

| First 24 turns of each generation | Generation 2 | Generation 3 | Generation 4 |
| --- | ---: | ---: | ---: |
| [Stable meanings](reports/civilization/stable/study.md) | +23.74 pp | +28.55 pp | +29.28 pp |
| [Meanings reversed from generation 3](reports/civilization/shift/study.md) | +23.74 pp | **−10.94 pp** | +29.17 pp |

A positive value means the inheriting group did better, in percentage points. Across all turns of generations 2–4, the mean advantage was **7.44 pp** with stable meanings and **3.82 pp** with the reversal. In the reversal experiment, communities retired 16 inherited rules. The cost of trusting an outdated rule is visible in generation 3.

These are adaptive software agents in a controlled simulation. The environment assigns the senders' alphabets and gives each role preferences. Receivers learn the mappings. Rules and works travel together, so these comparisons cannot separate their effects or establish gains in general intelligence.

[한국어 실험 해설](docs/civilization.md) · [Run the multi-seed study](docs/scaling.md) · [Check the evidence](docs/acceptance.md)

## Explore a single world

```bash
python3 -m nodera t18 --store sqlite --out runs/story
```

The last line should read

```text
turn_limit • 131 turns • 46 spent • 2354 remaining
```

**T18 is a scripted tour of all 13 services.** Eight agents become nine. One agent makes the same mistake twice and leaves a note for its future self. The note arrives once, even after a change of prediction model. Follow the [turn-by-turn story](docs/guide.ko.md) or inspect the [expected summary](reports/t18-summary.json).

Now let the agents choose their own actions.

```bash
python3 -m nodera run --seed 42 --store sqlite --out runs/world
```

Open `runs/world/summary.json` for predictions, actions and costs. The seed fixes the random draws. Use a fresh output path each time or omit `--out` to generate one.

## What can agents do?

| An agent wants to… | Services it can use |
| --- | --- |
| Keep experience across sessions | S01 Sleep · S05 DNA · S10 Future Mail |
| Understand a mistake | S02 Dejavu · S03 Mirror · S08 Blind Spot · S09 Instinct |
| Test a different choice | S04 Time Machine · S06 Dream |
| Compare interpretations or observations | S07 Handshake · S12 Fork Post · S13 One-Symbol World |
| Learn and transform a sequence | S11 Once-Heard Works |

The [single-world policy](nodera/policy.py) tracks changes in prediction accuracy per point spent. It explores randomly 10% of the time. Works are sequences of integers evaluated through prediction. The simulation produces no audio.

## Compare communication in single worlds

This separate experiment uses the original adaptive policy. It has no shared archive or assigned sender alphabets.

```bash
python3 -m nodera experiment --store sqlite --seeds 2 --jobs 2 --out runs/paired
python3 -m nodera status runs/paired
```

Two seeds produce six worlds. Read `runs/paired/report.md` for the comparison. Each seed keeps the same sky and river across three conditions.

| Condition | What changes | Accuracy in the [20-seed study](reports/reference/report.md) |
| --- | --- | ---: |
| `base` | All services are available | 24,996 / 50,566 · **49.43%** |
| `shuffle` | Each delivered symbol gets a random value | 25,711 / 52,134 · **49.32%** |
| `solo` | Five services involving other agents are disabled | 20,349 / 41,024 · **49.60%** |

Did the symbols themselves help? Holding senders and delivery times fixed, the original values yielded **1,068** correct predictions out of 2,148. Shuffling the values yielded **1,069**. A one-hit difference gives no clear evidence of improvement.

[Read the metrics](docs/metrics.md) · [Per-run CSV](reports/reference/comparison.csv) · [Paired differences](reports/reference/deltas.csv)

## Run larger experiments

- **Compare water policies** with `python3 tools/study_commons.py --seeds 64 --jobs 4 --out runs/commons-study`. Workers simulate independent seeds in memory. A single persistent basin supports 3–12 villages and up to 128 generations. Use `status` and `resume-commons` after an interruption.
- **Grow one world** with `--agents`. Single worlds start with 1–1,024 agents (default 8). Civilizations start with 8–1,024 (default 12). Each original agent can branch once and shares its remaining budget with its child.
- **Run more single-world experiments** with `experiment --seeds`. Set `--jobs` to limit concurrent worlds per machine. Use [partitions](docs/scaling.md) to divide seeds across hosts and [merge](docs/merging.md) to check coverage before publishing results.
- **Use shared storage** with [PostgreSQL](docs/postgres.md). Set `NODERA_DATABASE_URL` to select it by default for new simulations. For messaging, also set `store = "postgres"` in your configuration. SQLite keeps each local world in a separate file.

Press **Ctrl+C during `experiment`** to pause the batch. After a pause, these commands show the last saved count and continue with up to four workers.

```bash
python3 -m nodera status runs/paired --json
python3 -m nodera resume-batch runs/paired --jobs 4
```

A single `run` or `t18` treats Ctrl+C as a final safety stop. For an unexpected interruption, use `python3 -m nodera resume runs/world`. A committed turn includes the checkpoint, actions, events and reminders. Completed actions are never replayed during recovery.

## Check the implementation

```bash
python3 -m unittest discover -v
```

[PostgreSQL tests](docs/postgres.md) require a separate test connection. [Verification results](docs/acceptance.md) include the 13-service scenario, interruption tests and 119,106 ordered events compared across SQLite and PostgreSQL in civilization mode. The scale measurements come from a single Linux host.

In the original river world, the action selector runs in a separate process with a Linux syscall filter. The water simulation uses built-in search and allocation rules in the coordinator. Operators can read private records. Keep raw event logs, checkpoints and credentials out of public reports.

[한국어 사용 안내](docs/guide.ko.md) · [개인 도구](docs/personal.md) · [교류와 작품](docs/social.md) · [실험 운영](docs/scaling.md) · [검증 기록](docs/acceptance.md)
