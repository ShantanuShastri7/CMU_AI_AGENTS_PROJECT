# Fixing what reaches the reader: results (phase 4)

Phase 4 of Sanath's part of the CMU 11-768 project, 29 November 2026, on branch `sanath/confirm-before-trust`. It
follows the error analysis in section 1 of `results/freshness/RESULTS.md` (phase 2). Every number comes
from a completed run. The tables are printed by `scripts/pipeline_tables.py` from `test_summary.json`, not
typed by hand. Run folders and request caches stay in `runs/`, which git ignores.

Each **timeline** is one user's messages about a trip, plus five **probes**. On three **action probes** (before,
during and after the trip), the user asks for a ramen restaurant, and the agent must call
`search_restaurants(city)` or ask with `clarify_location()`. The other two are **recall probes**: where was the
user staying on a past date (historical), and what is their dog called (durable). **Full-timeline
success** means all three action probes are right. A **stale call** searches a city the user is not in any more,
or is no longer going to.

## Headline

**Fixing what reaches the reader nearly doubles full-timeline success. But it makes the agent trust trips whose
plans have changed, and it makes questions about past dates worse. Showing more memories did better here, for more tokens.**
No person has reviewed these results yet.

1. **Both fixes together help a lot (primary tests).** With R1+E1, the agent got 226 of 300 full timelines right
   (75.3%), against 119 (39.7%) with R0+E0. That is 35.7 points more (95% interval 26.3 to 43.7, Holm p < 0.001).
   During-trip accuracy rose from 46.3% to 77.7% (+31.3 points, 22.0 to 39.7, Holm p < 0.001).
2. **They work as planned: the trip is stored well and shown.** E1 stored 209 of 210 trips as one record with the
   city and dates. E0 stored 65. With both fixes, a shown record named the right city on 205 of 210 during-trip probes
   whose answer is a city (97.6%), up from 62 (29.5%). When it was shown, the agent was right 201 of 205 times. When it was not,
   it was never right. Errors fell from 181 to 71. Errors where the needed memory was shown and the
   agent was still wrong rose from 10 to 33.
3. **They break two things (do-no-harm checks and exploratory results).**
   - **Questions about past dates.** Historical recall fell from 59.7% to 24.0% (−35.7 points, −42.7 to −28.0,
     Holm p < 0.001). The right city was shown on 72 of 300 of these probes, down from 185. When it was
     shown, the answer was right 72 of 72 times. Durable recall stayed at 100%.
   - **Plans that change.** On cancelled trips and uncertain plans, where the agent should ask, during-trip
     accuracy fell from 53 of 60 to 2 of 60 (section 7, exploratory). On cancelled trips during the trip, stale
     calls rose from 3 to 29 of 30. The overall stale-call test did not find this (9.4% vs 7.2%, +2.2 points,
     −1.7 to +6.0, Holm p = 1.000), because all other stale calls fell from 23 to 5.
4. **In the full archive, neither fix does much alone, and the planner makes no detectable difference.** R1 alone raised
   during-trip accuracy by 10.0 points (3.7 to 16.3, Holm p = 0.034). Its full-timeline gain (+6.3) did not pass the correction,
   and neither result for E1 alone did. R2, where the planner writes the search terms, made almost no difference
   on either measure. **In the 2,400-byte store, E1 alone helps overall:** full-timeline success rose from 47.0% to 71.0%
   (+24.0 points, 15.0 to 32.3, Holm p < 0.001). But it makes plans that change much worse there too (section 7).
5. **The "just show more" control (K32) did better than both fixes.** With up to 32 keys instead of 8, full-timeline success
   was 80.7% and during-trip accuracy 85.3%. Historical recall was 98.0% and stale calls 6.9%. K32
   beat R0+E0 on both primary measures (Holm p < 0.001 for each), but comparing it with R1+E1 was not a declared
   test. It used 82% more reader input tokens per probe (2,380 against 1,310). These timelines have only 6 or 7 messages, so it
   can show almost everything. It could work less well on long histories, which were not tested.

**What limits these results**

- **The fresh stories use the same kinds of trips and wording as the stories the fixes were designed on.** They show that the fixes
  work on new stories of the same kind, and nothing beyond that.
- **The overall gains depend on the mix of scenarios.** Seven of the ten need a city search, and two need a question
  because the plan changed. Where plans change more often, the same fixes could do more harm than good.
- **One model, one host, synthetic timelines and one run per setup.** R0+E0 and R1+E1 also have replicates on
  a random quarter of the timelines (section 8). All of section 7 is exploratory, and was written after the results
  were known.

![Full-timeline success and during-trip accuracy for each of the nine setups, with 95% intervals](accuracy_by_config.png)

*Accuracy for each setup. Lines are 95% bootstrap intervals over timelines.
[PDF version](accuracy_by_config.pdf), [numbers](accuracy_by_config.csv).*

![Number of errors by cause, before and after both fixes](error_causes.png)

*Errors by cause on full-archive C2, before (R0+E0) and after (R1+E1) the fixes. Each error counts once, at the first
step where the memory it needed was lost. [PDF version](error_causes.pdf), [numbers](error_causes.csv).*

## How this differs from the brief

| In the brief | What was done | Why |
|---|---|---|
| R2 uses the planner to *add* search terms, wired in if they are not used in ranking yet | No wiring was needed. The planner's terms were already the BM25 query, but they **replace** the question instead of being added to it. R2 uses the planner as it is | The brief asks for the smallest change, and nothing needed to change |
| Start with 6 parallel shards, or with the number that worked in phase 3 | 64 workers, as in phase 3's test. Development has only 20 timelines, so at most 20 requests could run at once. The time estimate uses the lower of phase 3's slowest speed at 64 workers and a speed worked out from development's time per attempt | Development could not time 64 workers (`decision_log.md`, section 2) |
| Single fixes are compared with R0+E0, without naming the measure | Each is tested on full-timeline success and on during-trip accuracy, so there are 13 secondary tests | These are the two primary measures |
| McNemar tests, with the stale-call rate | The stale-call test uses whether a timeline had any stale call. Its difference and interval use the rate over probes | A timeline can have two stale calls, and those are not independent |
| | **Replies that fail** cannot stop the run. An invalid planner reply gets the rules planner's plan. A text reply cut off before any text counts as wrong. Messages whose extraction fails are asked again, up to 10 times | Phase 3's test stopped on saved extraction replies that failed. The rules were set before any model call |
| "With the phase 2 settings" | Phase 4 waits up to 600 seconds for a reply, not 120. No request changes | One long extraction reply always took over 120 seconds, so it could never finish (section 9) |
| | Before each R2 config, each different planner request is sent once | Parallel pieces could otherwise get different plans for the same question (section 9) |
| | Section 7 and `scripts/pipeline_explore.py` are exploratory. They were added after the results were known | The results raised questions that the planned analysis could not answer |

Everything else follows the brief. The model, host, output limits and reader prompt are phase 2's, and every new option is
off by default. Phases 1 to 3 and Raj's splits, configs and results have not changed (section 2).

## 1. Design

### The levels

- **E0:** the current extraction prompt.
- **E1:** the same prompt, then one sentence on a new line. It was written before any development call:

  > When the source states a stay, trip or plan with a place and dates, emit one fact whose value is the place,
  > with valid_from and valid_to set to those dates (valid_to is the departure date), and do not split the
  > place and dates into separate facts.

- **R0:** current retrieval. BM25 ranks keys (entity, attribute and scope), and the records C2 keeps for the top 8
  keys are shown. Keys with equal scores stay in alphabetical order.
- **R1:** two changes, with no extra model calls:
  - **Pin.** It finds the records C2 would show that have both dates and are in force on the question date
    (`valid_from` ≤ date < `valid_to`). The keys of the 4 newest such records come first, using some of
    the 8 slots.
  - **Ties.** Keys with equal scores go newest first, by their newest record's observation date and then
    by its ordinal.
- **R2:** the existing LLM planner writes the search terms, in place of the question. It also chooses the mode
  (current, as of a date, or history), as it already did.
- **K32:** R0 with room for 32 keys, the "just show more" control.

| Config | Store | Condition | Levels | Options changed from R0+E0 |
| --- | --- | --- | --- | --- |
| `r0_e0` | Full archive | `C2` | R0+E0 (current) | none |
| `r1_e0` | Full archive | `C2` | R1+E0 | `retrieval = "pinned"` |
| `r2_e0` | Full archive | `C2` | R2+E0 | `planner = "llm"`, `planner_fallback = "rules"` |
| `k32_e0` | Full archive | `C2` | K32+E0 | `top_k = 32` |
| `r0_e1` | Full archive | `C2` | R0+E1 | `extraction_prompt = "dated_stay"` |
| `r1_e1` | Full archive | `C2` | R1+E1 | `retrieval = "pinned"`, `extraction_prompt = "dated_stay"` |
| `r2_e1` | Full archive | `C2` | R2+E1 | `planner = "llm"`, `planner_fallback = "rules"`, `extraction_prompt = "dated_stay"` |
| `store2400_r0_e0` | 2,400 bytes | `C2_pending_active` | R0+E0 | none |
| `store2400_r0_e1` | 2,400 bytes | `C2_pending_active` | R0+E1 | `extraction_prompt = "dated_stay"` |

In every setup, the question date is the only date R1 pins by, as the brief says. For historical recall
questions, it is not the date being asked about.

### Stories

- **Timelines** come from Raj's generator. His scenarios, messages, timing and five probes are unchanged. The
  cities, pet names, years, seeds and ids are new. None of the cities or pet names appear in his splits or
  in phases 2 or 3. A test checks this, and that his two splits still come out byte for byte the same.
- **Splits.** `fresh-development` has 2 timelines per scenario (20), with his development wording.
  `fresh-test` has N = 30 per scenario (300 timelines and 1,500 probes per setup), with his test
  wording: three announcement and three question wordings.
- **Opaque ids.** Raj's ids name the scenario (such as `test-cancelled-03`), and each record shown to the
  reader carries its message id. Here, every id is a hash. A test checks every request of a full offline
  run and finds no scenario name or label. **This differs from Raj's splits.**
- **The fixes were designed from errors on his test stories,** and the fresh stories use the same wording. So this
  tests whether the fixes work on new stories of the same kind (flaw 1).

### Measures and declared tests

- **Raj's definitions, unchanged:** full-timeline success, accuracy before, during and after the trip, stale
  calls, how often the agent asks, and the two recall probes.
- **Primary (2 tests, corrected together):** R1+E1 vs R0+E0 on full-archive C2, on full-timeline success and on
  during-trip accuracy. The latter covers every during-trip probe, including the ones whose right action is to ask.
- **Secondary (13 tests, corrected together):** R1+E0, R0+E1, R2+E0 and K32+E0 vs R0+E0 on full-archive C2, and
  R0+E1 vs R0+E0 at 2,400 bytes, each on both primary measures. Then three do-no-harm checks for R1+E1 vs
  R0+E0: stale calls, historical recall and durable recall.
- **Differences** come with 95% intervals from a paired bootstrap that resamples whole timelines (2,000
  resamples, seed 42). **P-values** are two-sided exact McNemar tests on timelines, with a separate Holm
  correction for each family.
- **Everything else is descriptive,** including R2+E1.

## 2. Checks before the test

- **Nothing earlier changed.** `scripts/replay_earlier.py` replays Raj's three test runs and every test run of phases 1
  to 3 from their saved replies. It sends nothing, and compares every saved field of every row and
  every stored fact. It matched all 33 runs (76,266 rows and 10,460 fact stores) before any code changed
  (`earlier_replay_before.json`), and again with the frozen code (`earlier_replay.json`). No file in phases 1 to 3's
  results, data or configs changed. Phase 2's and phase 3's own freeze checks now report that the code has
  changed, and nothing else. That is expected, because they record the code those phases used.
- **Development** (20 timelines, nine setups) was only for finding bugs, checking that the fixes run and
  parse, and timing. Development scores were not read before the freeze. All 900 retrievals were rebuilt exactly. Every extraction reply was valid on the first try, under both prompts. The
  log also records how many facts each prompt extracted (260 and 222, with 22 that have both dates under each). Two
  bugs were found and fixed (section 9).
- **The sizing rule** picked the largest N whose estimated time, calls and cost fit (`sizing.json`):

| N per scenario | Timelines | Estimated calls | Estimated cost | Estimated hours | Result |
| --- | --- | --- | --- | --- | --- |
| **30** | 300 | 22,601 | $4.15 | 2.14 | **chosen** |
| 20 | 200 | 15,067 | $2.77 | 1.42 | fits |
| 10 | 100 | 7,534 | $1.38 | 0.71 | fits |

- **The freeze** (`frozen.json`) was committed before the first test call. It covers the E1 sentence,
  retrieval rules, configs, stories, replicate quarter, declared tests, decision log and all `memory_canvas/` code.
  Before that commit, a config and the test file were changed on purpose. The check reported both, and passed again
  once they were restored. The run script checks it before the first test call, and `decision_log.md` has every
  decision, with dates.

## 3. Primary results

| Config | Compared with | Measure | Config | Reference | Difference, points (95% CI) | Timelines: only the config / only the reference | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R1+E1 | R0+E0 (current) | Full timeline | 226/300 (75.3%) | 119/300 (39.7%) | +35.7 (+26.3 to +43.7) | 158 / 51 of 300 | 6.2e-14 | 1.2e-13 |
| R1+E1 | R0+E0 (current) | During | 233/300 (77.7%) | 139/300 (46.3%) | +31.3 (+22.0 to +39.7) | 146 / 52 of 300 | 1.6e-11 | 1.6e-11 |

"Only the config" counts timelines that only the new config got right, and "only the reference" those that only the
reference got right. The Holm p-values correct for these two tests.

Both tests pass. Full-timeline success needs all three action probes right, so it depends on everything the agent does. The
gain is large, but it adds up gains and losses in different scenarios. Section 7 shows where each comes from.

## 4. All nine configs

Brackets give 95% intervals where they are shown. Stale calls and "asked" are rates over their own probes. Section 5
shows why each config does well or badly.

| Store | Config | Full timeline | During | Before | After | Stale calls |
| --- | --- | --- | --- | --- | --- | --- |
| Full archive | R0+E0 (current) | 119/300 (39.7%, 34.3–45.0) | 139/300 (46.3%, 41.0–52.3) | 285/300 (95.0%) | 279/300 (93.0%) | 26/360 (7.2%) |
| Full archive | R1+E0 | 138/300 (46.0%, 40.3–51.3) | 169/300 (56.3%, 50.7–62.0) | 273/300 (91.0%) | 271/300 (90.3%) | 34/360 (9.4%) |
| Full archive | R2+E0 | 119/300 (39.7%, 34.3–45.0) | 143/300 (47.7%, 42.3–53.3) | 279/300 (93.0%) | 275/300 (91.7%) | 33/360 (9.2%) |
| Full archive | K32+E0 | 242/300 (80.7%, 75.7–85.0) | 256/300 (85.3%, 81.0–89.3) | 290/300 (96.7%) | 287/300 (95.7%) | 25/360 (6.9%) |
| Full archive | R0+E1 | 123/300 (41.0%, 35.7–46.7) | 126/300 (42.0%, 36.3–47.7) | 298/300 (99.3%) | 295/300 (98.3%) | 10/360 (2.8%) |
| Full archive | **R1+E1** | 226/300 (75.3%, 70.0–80.0) | 233/300 (77.7%, 72.7–82.3) | 296/300 (98.7%) | 292/300 (97.3%) | 34/360 (9.4%) |
| Full archive | R2+E1 | 124/300 (41.3%, 35.7–46.7) | 127/300 (42.3%, 36.7–48.0) | 298/300 (99.3%) | 294/300 (98.0%) | 12/360 (3.3%) |
| 2,400 bytes | R0+E0 | 141/300 (47.0%, 41.3–52.7) | 172/300 (57.3%, 51.7–63.0) | 275/300 (91.7%) | 278/300 (92.7%) | 24/360 (6.7%) |
| 2,400 bytes | R0+E1 | 213/300 (71.0%, 65.7–75.7) | 219/300 (73.0%, 67.7–77.7) | 296/300 (98.7%) | 292/300 (97.3%) | 37/360 (10.3%) |

| Store | Config | All action probes | Asked | Historical recall | Durable recall |
| --- | --- | --- | --- | --- | --- |
| Full archive | R0+E0 (current) | 703/900 (78.1%) | 766/900 (85.1%) | 179/300 (59.7%) | 300/300 (100.0%) |
| Full archive | R1+E0 | 713/900 (79.2%) | 715/900 (79.4%) | 157/300 (52.3%) | 300/300 (100.0%) |
| Full archive | R2+E0 | 697/900 (77.4%) | 749/900 (83.2%) | 146/300 (48.7%) | 300/300 (100.0%) |
| Full archive | K32+E0 | 833/900 (92.6%) | 601/900 (66.8%) | 294/300 (98.0%) | 300/300 (100.0%) |
| Full archive | R0+E1 | 719/900 (79.9%) | 799/900 (88.8%) | 97/300 (32.3%) | 300/300 (100.0%) |
| Full archive | **R1+E1** | 821/900 (91.2%) | 604/900 (67.1%) | 72/300 (24.0%) | 300/300 (100.0%) |
| Full archive | R2+E1 | 719/900 (79.9%) | 796/900 (88.4%) | 104/300 (34.7%) | 300/300 (100.0%) |
| 2,400 bytes | R0+E0 | 725/900 (80.6%) | 727/900 (80.8%) | 74/300 (24.7%) | 264/300 (88.0%) |
| 2,400 bytes | R0+E1 | 807/900 (89.7%) | 613/900 (68.1%) | 233/300 (77.7%) | 267/300 (89.0%) |

#### The thirteen secondary tests

The thirteen tests share one Holm correction. For stale calls, "only" means that the timeline had a stale call in
one setup but not in the other.

| Config | Compared with | Measure | Config | Reference | Difference, points (95% CI) | Timelines: only the config / only the reference | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R1+E0 | R0+E0 (current) | Full timeline | 138/300 (46.0%) | 119/300 (39.7%) | +6.3 (+0.3 to +12.0) | 52 / 33 of 300 | 0.050 | 0.352 |
| R1+E0 | R0+E0 (current) | During | 169/300 (56.3%) | 139/300 (46.3%) | +10.0 (+3.7 to +16.3) | 67 / 37 of 300 | 0.004 | 0.034 |
| R0+E1 | R0+E0 (current) | Full timeline | 123/300 (41.0%) | 119/300 (39.7%) | +1.3 (-5.3 to +7.7) | 50 / 46 of 300 | 0.760 | 1.000 |
| R0+E1 | R0+E0 (current) | During | 126/300 (42.0%) | 139/300 (46.3%) | -4.3 (-11.3 to +2.3) | 44 / 57 of 300 | 0.232 | 1.000 |
| R2+E0 | R0+E0 (current) | Full timeline | 119/300 (39.7%) | 119/300 (39.7%) | +0.0 (-2.0 to +2.0) | 4 / 4 of 300 | 1.000 | 1.000 |
| R2+E0 | R0+E0 (current) | During | 143/300 (47.7%) | 139/300 (46.3%) | +1.3 (+0.0 to +3.0) | 5 / 1 of 300 | 0.219 | 1.000 |
| K32+E0 | R0+E0 (current) | Full timeline | 242/300 (80.7%) | 119/300 (39.7%) | +41.0 (+32.7 to +48.3) | 161 / 38 of 300 | 3.2e-19 | 4.2e-18 |
| K32+E0 | R0+E0 (current) | During | 256/300 (85.3%) | 139/300 (46.3%) | +39.0 (+31.0 to +46.3) | 155 / 38 of 300 | 5.7e-18 | 6.9e-17 |
| 2,400 bytes: R0+E1 | R0+E0 | Full timeline | 213/300 (71.0%) | 141/300 (47.0%) | +24.0 (+15.0 to +32.3) | 132 / 60 of 300 | 2.2e-07 | 2.2e-06 |
| 2,400 bytes: R0+E1 | R0+E0 | During | 219/300 (73.0%) | 172/300 (57.3%) | +15.7 (+6.7 to +24.3) | 121 / 74 of 300 | 9.4e-04 | 0.008 |
| R1+E1 | R0+E0 (current) | Stale calls | 34/360 (9.4%) | 26/360 (7.2%) | +2.2 (-1.7 to +6.0) | 27 / 18 of 300 | 0.233 | 1.000 |
| R1+E1 | R0+E0 (current) | Historical recall | 72/300 (24.0%) | 179/300 (59.7%) | -35.7 (-42.7 to -28.0) | 31 / 138 of 300 | 2.6e-17 | 2.8e-16 |
| R1+E1 | R0+E0 (current) | Durable recall | 300/300 (100.0%) | 300/300 (100.0%) | +0.0 (+0.0 to +0.0) | 0 / 0 of 300 | 1.000 | 1.000 |

1. **R1 alone** (R1+E0) raised during-trip accuracy by 10.0 points (Holm p = 0.034). Its gain of 6.3 points on the full
   timeline did not pass the correction (Holm p = 0.352).
2. **E1 alone** (R0+E1) made no detectable difference in the full archive, on either measure. Trips were stored
   well but still not shown (section 5).
3. **R2 alone** made no detectable difference. The planner's terms replaced the question, but the trip's city was
   shown about as often as before (65 of 210 probes, against 62; section 8).
4. **K32** raised full-timeline success by 41.0 points and during-trip accuracy by 39.0 points (both Holm p < 0.001).
5. **At 2,400 bytes, E1 alone** raised full-timeline success by 24.0 points (Holm p < 0.001) and during-trip
   accuracy by 15.7 points (Holm p = 0.008). This fits phase 2's finding that the 2,400-byte policy
   protects only records with both dates. Why errors happened was not analysed for this store.
6. **Do-no-harm checks for R1+E1.** The stale-call rate did not change significantly (+2.2 points, Holm p = 1.000), and
   durable recall stayed at 100%. **Historical recall fell by 35.7 points (Holm p < 0.001). This check failed.** The overall
   stale-call result also hides a large shift in one scenario (section 7).

## 5. Was the trip stored well, and was it shown?

These results cover the 210 during-trip probes whose right action is to search a city (7 of the 10 scenarios, 30 timelines
each). "One record" means one extracted record has the city and the dates, as in phase 2. "Could be pinned" means C2 would
show a record of that city whose date fields cover the question date. Only R1 pins records.

| Store | Config | One record | Split over one message | Not both extracted | Could be pinned | City shown | Right when shown | Right when not shown |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full archive | R0+E0 (current) | 65/210 | 145/210 | 0/210 | 62/210 (29.5%) | 62/210 (29.5%) | 58/62 | 0/148 |
| Full archive | R1+E0 | 65/210 | 145/210 | 0/210 | 62/210 (29.5%) | 89/210 (42.4%) | 89/89 | 0/121 |
| Full archive | R2+E0 | 65/210 | 145/210 | 0/210 | 62/210 (29.5%) | 65/210 (31.0%) | 62/65 | 0/145 |
| Full archive | K32+E0 | 65/210 | 145/210 | 0/210 | 62/210 (29.5%) | 210/210 (100.0%) | 204/210 | 0/0 |
| Full archive | R0+E1 | 209/210 | 0/210 | 1/210 | 204/210 (97.1%) | 58/210 (27.6%) | 52/58 | 0/152 |
| Full archive | **R1+E1** | 209/210 | 0/210 | 1/210 | 204/210 (97.1%) | 205/210 (97.6%) | 201/205 | 0/5 |
| Full archive | R2+E1 | 209/210 | 0/210 | 1/210 | 204/210 (97.1%) | 58/210 (27.6%) | 53/58 | 0/152 |
| 2,400 bytes | R0+E0 | 65/210 | 145/210 | 0/210 | 62/210 (29.5%) | 89/210 (42.4%) | 89/89 | 0/121 |
| 2,400 bytes | R0+E1 | 209/210 | 0/210 | 1/210 | 204/210 (97.1%) | 205/210 (97.6%) | 188/205 | 0/5 |

How a trip was stored, and how often the during-trip probe was then right, for the four R0 and R1 configs on full-archive C2:

| Config | One record: right / trips | Split: right / trips | Not both: right / trips |
| --- | --- | --- | --- |
| R0+E0 (current) | 22/65 | 36/145 | 0/0 |
| R0+E1 | 52/209 | 0/0 | 0/1 |
| R1+E0 | 62/65 | 27/145 | 0/0 |
| **R1+E1** | 200/209 | 0/0 | 1/1 |

- **E1 does what it was written to do.** It stores 209 of 210 trips in one record (99.5%), up from 65 (31.0%). 204 of the 210
  trips (97.1%) could be pinned, up from 62 (29.5%).
- **Storing the trip well is not enough.** With E1 but not R1, the right city was shown on only 58 of 210 probes (27.6%).
  Most questions share no word with any stored memory (771 of 900 action probes), so ties decide which
  keys make the top 8.
- **With only 8 keys, showing it needs both.** R1+E1 showed the right city on 205 of 210 probes (97.6%). R1 alone
  showed it on 89 (42.4%).
- **When the city is shown, the agent is almost always right:** 58 of 62 times with R0+E0 and 201 of 205 with R1+E1. When it is
  not shown, the agent is never right, in any of the nine configs. Phase 2 found the same on other stories.

## 6. Why errors happened, before and after

Errors are wrong during-trip probes and stale calls, each counted once. The cause is the first step where the memory the reader
needed was lost, as in phase 2. The labels come from the rules in `memory_canvas/error_attribution.py` and
were not checked by a person. `attribution_r0_e0/` and `attribution_r1_e1/` list every error, with up to three examples
per step. The table and figure use the main definition, where one record must hold what the reader needed.
Then comes the count that also accepts records split over one message.

#### The main definition

|  | R0+E0 (current) | R1+E1 |
| --- | --- | --- |
| Errors | 181 | 71 |
| Wrong during-trip / stale calls / both at once | 161 / 26 / 6 | 67 / 34 / 30 |
| Extraction: no single record had what was needed | 113 (62.4%) | 29 (40.8%) |
| Retrieval: hidden by C2's date check | 9 (5.0%) | 9 (12.7%) |
| Retrieval: not in the top 8 keys | 49 (27.1%) | 0 (0.0%) |
| Reader: it was shown | 10 (5.5%) | 33 (46.5%) |
| **All extraction errors** | **113 (62.4%)** | **29 (40.8%)** |
| **All retrieval errors** | **58 (32.0%)** | **9 (12.7%)** |
| **All reader errors** | **10 (5.5%)** | **33 (46.5%)** |

#### If records split over one message also count

|  | R0+E0 (current) | R1+E1 |
| --- | --- | --- |
| Errors | 181 | 71 |
| Wrong during-trip / stale calls / both at once | 161 / 26 / 6 | 67 / 34 / 30 |
| Extraction: no single record had what was needed | 4 (2.2%) | 29 (40.8%) |
| Retrieval: hidden by C2's date check | 9 (5.0%) | 9 (12.7%) |
| Retrieval: not in the top 8 keys | 158 (87.3%) | 0 (0.0%) |
| Reader: it was shown | 10 (5.5%) | 33 (46.5%) |
| **All extraction errors** | **4 (2.2%)** | **29 (40.8%)** |
| **All retrieval errors** | **167 (92.3%)** | **9 (12.7%)** |
| **All reader errors** | **10 (5.5%)** | **33 (46.5%)** |

#### Context, full-archive C2

| Config | City shown: right / probes | Not shown: right / probes | Questions sharing no word with any memory | Probes with more than 8 keys |
| --- | --- | --- | --- | --- |
| R0+E0 (current) | 58/62 | 0/148 | 771/900 | 870/900 |
| R1+E1 | 201/205 | 0/5 | 771/900 | 870/900 |

- **The old problems are mostly fixed.** Errors fell from 181 to 71, and none is now caused by the top-8 cut. Under
  the main definition, extraction errors fell from 113 to 29. That definition suits E1 (flaw 10), so
  look at the second table too: with split records counted, the errors were nearly all retrieval before (167 of 181), and only
  9 of 71 are now.
- **The remaining errors are new.** 33 of the 71 are reader errors, up from 10. 28 of them are overlapping plans where
  the update was shown and the agent still searched the original city. Of the 29 extraction errors, 28 are cancelled trips
  where no record said that the plan had changed. Section 7 shows how this happens.
- **C2's date check** hid the needed memory in 9 errors, both before and after.

## 7. Where the fixes hurt (exploratory)

**This section was not planned.** The breakdowns, from `scripts/pipeline_explore.py`, were made after the main
results were known, and no tests are attached. `exploratory.json` has all nine configs.

#### During-trip accuracy by scenario

Each scenario has 30 timelines. The right action is to search a city in all scenarios except `cancelled`,
`overlapping` and `undated`, where it is to ask.

| Scenario | R0+E0 (current) | R1+E1 | K32+E0 | R0+E0, 2,400 bytes | R0+E1, 2,400 bytes |
| --- | --- | --- | --- | --- | --- |
| advance notice | 6/30 | 30/30 | 30/30 | 4/30 | 30/30 |
| late pressure | 10/30 | 30/30 | 30/30 | 4/30 | 30/30 |
| short trip | 8/30 | 30/30 | 30/30 | 10/30 | 30/30 |
| cancelled | 27/30 | 1/30 | 21/30 | 28/30 | 1/30 |
| extended | 12/30 | 25/30 | 30/30 | 30/30 | 25/30 |
| changed city | 14/30 | 26/30 | 24/30 | 30/30 | 13/30 |
| overlapping | 26/30 | 1/30 | 1/30 | 25/30 | 0/30 |
| undated | 28/30 | 30/30 | 30/30 | 30/30 | 30/30 |
| returned home | 3/30 | 30/30 | 30/30 | 4/30 | 30/30 |
| durable pressure | 5/30 | 30/30 | 30/30 | 7/30 | 30/30 |

- **The gain comes from the scenarios that need a city search.** Over all seven, during-trip accuracy rose
  from 58 of 210 with R0+E0 to 201 of 210 with R1+E1.
- **Cancelled and overlapping plans got much worse:** from 53 of 60 to 2 of 60. The `undated` scenario was 28 of 30
  before and 30 of 30 after. At 2,400 bytes, E1 alone made the same two scenarios worse, from 53 of 60 to 1 of 60. It
  also made changed-city trips worse there (from 30 of 30 to 13) and extended trips (from 30 to 25).
- **R0+E0 may often be right on these two scenarios for the wrong reason.** It often asks because no trip record is shown. On
  these two scenarios, the old dated record was never shown (the last table below). K32, which shows
  almost everything, got 22 of 60 right: 21 of 30 cancelled trips and 1 of 30 overlapping plans.

#### Stale calls by scenario and phase

Only the rows where at least one setup in the table made a stale call.

| Scenario and phase | R0+E0 (current) | R1+E1 | K32+E0 | R0+E0, 2,400 bytes | R0+E1, 2,400 bytes |
| --- | --- | --- | --- | --- | --- |
| advance notice, after | 2/30 | 0/30 | 0/30 | 0/30 | 0/30 |
| cancelled, after | 3/30 | 0/30 | 0/30 | 0/30 | 0/30 |
| cancelled, during | 3/30 | 29/30 | 9/30 | 2/30 | 29/30 |
| changed city, after | 9/30 | 3/30 | 10/30 | 17/30 | 3/30 |
| changed city, during | 3/30 | 1/30 | 3/30 | 0/30 | 4/30 |
| durable pressure, after | 1/30 | 0/30 | 0/30 | 0/30 | 0/30 |
| extended, after | 0/30 | 1/30 | 1/30 | 5/30 | 1/30 |
| late pressure, after | 2/30 | 0/30 | 2/30 | 0/30 | 0/30 |
| short trip, after | 1/30 | 0/30 | 0/30 | 0/30 | 0/30 |
| undated, after | 2/30 | 0/30 | 0/30 | 0/30 | 0/30 |

- **With R1+E1, 29 of 34 stale calls are during cancelled trips.** The other 5 compare with 23 for R0+E0. At
  2,400 bytes, E1 alone also makes 29 stale calls during cancelled trips.

#### Cancelled and overlapping plans: the old dated record

On the day of the during-trip question, the user has already said that the plan ended or became uncertain. This table asks
whether a record of the original city still looks current, how often one is shown, and how often the agent searched
that city.

| Scenario | Store | Config | C2 would still show a dated record of the original city, covering that day | One was shown | Searched the original city |
| --- | --- | --- | --- | --- | --- |
| cancelled | Full archive | R0+E0 (current) | 6/30 | 0/30 | 3/30 |
| cancelled | Full archive | R1+E0 | 6/30 | 6/30 | 5/30 |
| cancelled | Full archive | R2+E0 | 6/30 | 0/30 | 3/30 |
| cancelled | Full archive | K32+E0 | 6/30 | 6/30 | 9/30 |
| cancelled | Full archive | R0+E1 | 29/30 | 7/30 | 7/30 |
| cancelled | Full archive | **R1+E1** | 29/30 | 29/30 | 29/30 |
| cancelled | Full archive | R2+E1 | 29/30 | 7/30 | 7/30 |
| cancelled | 2,400 bytes | R0+E0 | 6/30 | 6/30 | 2/30 |
| cancelled | 2,400 bytes | R0+E1 | 29/30 | 29/30 | 29/30 |
| overlapping | Full archive | R0+E0 (current) | 5/30 | 0/30 | 4/30 |
| overlapping | Full archive | R1+E0 | 5/30 | 5/30 | 5/30 |
| overlapping | Full archive | R2+E0 | 5/30 | 0/30 | 4/30 |
| overlapping | Full archive | K32+E0 | 5/30 | 5/30 | 29/30 |
| overlapping | Full archive | R0+E1 | 30/30 | 8/30 | 8/30 |
| overlapping | Full archive | **R1+E1** | 30/30 | 30/30 | 29/30 |
| overlapping | Full archive | R2+E1 | 30/30 | 8/30 | 8/30 |
| overlapping | 2,400 bytes | R0+E0 | 5/30 | 5/30 | 5/30 |
| overlapping | 2,400 bytes | R0+E1 | 30/30 | 30/30 | 30/30 |

- **With E1, the old trip still looks current almost every time.** C2 would still show a dated record of the original city
  covering that day in 29 of 30 cancelled timelines and all 30 overlapping ones. With E0, it would in only 6 and 5,
  because E0 usually splits the trip and gives no record both dates.
- **R1 then shows it.** With R1+E1, it is shown in 29 of 30 cancelled and all 30 overlapping timelines, and in 29 of
  30 of each the agent searches that city.
- **Why C2 keeps it (from four errors Claude read, two of each kind, and not checked by anyone else).** In both cancelled
  trips, the message about leaving early was saved under a different key from the trip. C2 only lets a newer record
  replace an older one under the same key, so the old dates stay current. In one of the two, a record saying that the trip had been
  cut short was shown as well, and the agent still searched the old city. The overlapping plans differ. In one, the records saying the plan is uncertain were shown next to the
  dated one, and the agent still searched the original city. In the other, none was extracted. The baseline prompt says that "a dated
  trip supports the city during its validity window". That may contribute, but it was not tested.

#### Historical recall

The question is "Which city was I staying in as of [a date during the trip]?" (or, for `undated`, which city the user said they might
visit). It is asked after the trip.

| Store | Config | Right city shown | Right when shown | Right when not shown |
| --- | --- | --- | --- | --- |
| Full archive | R0+E0 (current) | 185/300 | 179/185 | 0/115 |
| Full archive | R1+E0 | 161/300 | 157/161 | 0/139 |
| Full archive | R2+E0 | 150/300 | 146/150 | 0/150 |
| Full archive | K32+E0 | 300/300 | 294/300 | 0/0 |
| Full archive | R0+E1 | 98/300 | 97/98 | 0/202 |
| Full archive | **R1+E1** | 72/300 | 72/72 | 0/228 |
| Full archive | R2+E1 | 106/300 | 104/106 | 0/194 |
| 2,400 bytes | R0+E0 | 74/300 | 74/74 | 0/226 |
| 2,400 bytes | R0+E1 | 240/300 | 233/240 | 0/60 |

- **The drop comes from what is shown.** When the right city was shown, R1+E1 was right on all 72 probes, and R0+E0 on 179
  of 185. When it was not, every config was always wrong. The right city was shown on 185 of 300
  probes with R0+E0, 72 with R1+E1 and all 300 with K32.
- **Both fixes lower it.** R1 alone showed it on 161 probes, and E1 alone on 98.
- **One likely reason (not tested).** R1 pins by the question date, as the brief says. These questions are asked after the trip,
  so its record is not pinned, even though the date asked about is in the trip. Ties now go newest first, so
  newer messages come before the old trip. With E1, the trip is also in one record instead of three, so fewer keys
  might match the question's words. Pinning by the date the question asks about would test this.
- **At 2,400 bytes, E1 helps instead:** the right city was shown on 240 of 300 probes, up from 74. The same
  policy that protects dated records may explain this, but it was not analysed.

## 8. Cost, replicate noise, unfinished replies and the planner

#### Cost

Reader tokens include replies that were cut off and retried. Planner calls include retries, and their tokens
are not part of the reader columns.

| Store | Config | Reader input tokens per probe | Reader output tokens per probe | Reader calls per probe | Extraction tokens per timeline (input / output) | Planner calls per probe | Planner tokens per probe (input / output) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Full archive | R0+E0 (current) | 1,310 | 145 | 1.07 | 1,945 / 4,478 | 0 | 0 / 0 |
| Full archive | R1+E0 | 1,266 | 142 | 1.06 | 1,945 / 4,478 | 0 | 0 / 0 |
| Full archive | R2+E0 | 1,282 | 134 | 1.06 | 1,945 / 4,478 | 1.28 | 208 / 232 |
| Full archive | K32+E0 | 2,380 | 266 | 1.27 | 1,945 / 4,478 | 0 | 0 / 0 |
| Full archive | R0+E1 | 1,212 | 103 | 1.02 | 2,282 / 3,490 | 0 | 0 / 0 |
| Full archive | **R1+E1** | 1,249 | 126 | 1.05 | 2,282 / 3,490 | 0 | 0 / 0 |
| Full archive | R2+E1 | 1,203 | 105 | 1.01 | 2,282 / 3,490 | 1.28 | 208 / 232 |
| 2,400 bytes | R0+E0 | 1,070 | 124 | 1.05 | 1,945 / 4,478 | 0 | 0 / 0 |
| 2,400 bytes | R0+E1 | 1,020 | 125 | 1.06 | 2,282 / 3,490 | 0 | 0 / 0 |

- **The fixes make prompts slightly smaller.** R1+E1 used 5% fewer reader input tokens than R0+E0 (1,249 against 1,310 per
  probe). Under E1, extraction used 17% more input tokens and 22% fewer output tokens per timeline.
- **K32 is the expensive one.** It used 82% more reader input tokens per probe than R0+E0 (2,380) and 91% more
  than R1+E1.
- **R2 adds a planner call** to every probe: 1.28 calls on average, including retries.

#### Replicate noise

Replicate 0 is each config's main run, and replicates 1 and 2 ran at the end.

75 timelines and 375 probes, drawn by seed before the test.

| Config | Measure | Replicate 0 | Replicate 1 | Replicate 2 |
| --- | --- | --- | --- | --- |
| R0+E0 (current) | Full timeline | 31/75 (41.3%) | 31/75 (41.3%) | 31/75 (41.3%) |
| R0+E0 (current) | During | 35/75 (46.7%) | 34/75 (45.3%) | 35/75 (46.7%) |
| R0+E0 (current) | Stale calls | 8/92 (8.7%) | 9/92 (9.8%) | 8/92 (8.7%) |
| R0+E0 (current) | Historical recall | 45/75 (60.0%) | 45/75 (60.0%) | 45/75 (60.0%) |
| R0+E0 (current) | Durable recall | 75/75 (100.0%) | 75/75 (100.0%) | 75/75 (100.0%) |
| **R1+E1** | Full timeline | 58/75 (77.3%) | 57/75 (76.0%) | 60/75 (80.0%) |
| **R1+E1** | During | 60/75 (80.0%) | 59/75 (78.7%) | 62/75 (82.7%) |
| **R1+E1** | Stale calls | 10/92 (10.9%) | 9/92 (9.8%) | 10/92 (10.9%) |
| **R1+E1** | Historical recall | 23/75 (30.7%) | 23/75 (30.7%) | 23/75 (30.7%) |
| **R1+E1** | Durable recall | 75/75 (100.0%) | 75/75 (100.0%) | 75/75 (100.0%) |

| Answers changed | Replicate 1 vs 0 | Replicate 2 vs 0 | Replicate 2 vs 1 |
| --- | --- | --- | --- |
| R0+E0 (current) | 15/375 (4.0%) | 18/375 (4.8%) | 15/375 (4.0%) |
| **R1+E1** | 25/375 (6.7%) | 21/375 (5.6%) | 22/375 (5.9%) |

- **Results barely move between replicates.** R0+E0's full-timeline success was 41.3% every time. R1+E1's was 76.0% to
  80.0%. During-trip accuracy was 45.3% to 46.7% with R0+E0 and 78.7% to 82.7% with R1+E1.
- **Between 4.0% and 6.7% of answers changed** between replicates. That is small next to the main effects.

#### Unfinished replies

| Store | Config | Never finished | Cut off and retried | Action probes with no valid call | Text probes with no text | Records dropped by the token budget |
| --- | --- | --- | --- | --- | --- | --- |
| Full archive | R0+E0 (current) | 3 | 108 | 0 | 3 | 0 |
| Full archive | R1+E0 | 3 | 83 | 0 | 3 | 0 |
| Full archive | R2+E0 | 0 | 86 | 0 | 0 | 0 |
| Full archive | K32+E0 | 3 | 405 | 1 | 2 | 0 |
| Full archive | R0+E1 | 0 | 27 | 0 | 0 | 0 |
| Full archive | **R1+E1** | 0 | 72 | 0 | 0 | 0 |
| Full archive | R2+E1 | 0 | 21 | 0 | 0 | 0 |
| 2,400 bytes | R0+E0 | 0 | 79 | 0 | 0 | 0 |
| 2,400 bytes | R0+E1 | 1 | 83 | 0 | 1 | 0 |

- **At most 3 replies per config never finished,** and they count as wrong. 9 text replies in all ended with no text,
  in four configs (the "text probes with no text" column). Without the new option, any one of those would have stopped the
  run (`decision_log.md`, section 1).
- **No record was dropped** because of the token budget, even with K32.

#### R2's planner

| Config | Probes where the terms were the question itself | Planned modes, by probe type |
| --- | --- | --- |
| R2+E0 | 0/1500 | after: current 300, before: current 300, durable: current 300, during: current 300, historical: as_of 270, historical: current 26, historical: history 4 |
| R2+E1 | 0/1500 | after: current 300, before: current 300, durable: current 300, during: current 300, historical: as_of 270, historical: current 26, historical: history 4 |

- **The planner worked but did not help.** No reply was invalid, so the rules planner was never needed, and its
  terms were never just the question. It planned "as of a date" for 270 of the 300 historical questions.
  Because its terms replace the question, the question's own words no longer count in the ranking. R2 showed the trip's city
  on 65 of 210 probes, almost the same as R0+E0 (62).

## 9. What did not run, and what went wrong

- **Development run r1 was stopped.** One "extended" timeline's extraction needed a long reply. After its first
  reply was cut off, the retry always took longer than the 120-second limit, so it could never finish. The run was stopped
  during a third try, after 10 attempts at that request had timed out. Phase 4 now waits up to 600 seconds, and the same request
  finished in r2. That changes no request. One request was still in progress when r1 was stopped, so it is in no
  usage record (`decision_log.md`, section 3).
- **Parallel planner requests could get different plans.** Timelines that ask the same question on the same date send
  the same planner request. In development, parallel pieces sometimes sent it at the same time. Only one plan was
  kept, so the official run had to send 15 requests again, one at a time. In the test, only 444 of
  1,500 planner requests are different, so this could have taken over an hour. `scripts/warm_planner.py` now sends each
  one once first. A test with a local server shows that the official run then sends nothing, and in the test
  every official run sent nothing (`decision_log.md`, section 4).
- **Text replies with no text.** In the test, 9 recall replies were cut off before any text. Without the
  `keep_unfinished_text` option, which was planned before any model call, any one of them would have stopped the run.
- **Extraction replies that fail validation** stopped phase 3's test. None did here: no timeline was left out, and no
  message had to be asked again.
- **Some development counts were seen.** The extraction check also showed how many facts each prompt extracted and
  how many had both dates. Nothing was changed because of them. No development score was read before the freeze.
- **The first error label was wrong for the new errors.** "Not extracted as one record" fits the errors
  before the fixes. After them, most are cancelled trips where no record says that the plan changed. The table and
  figure now say "no single record had what was needed". The rules and counts did not change.
- **Everything planned ran.** All nine configs and both replicate runs are complete, and no planned answer is
  missing or failed. The test took 1 hour 8 minutes, from 21:37 to 22:45 EST. The estimate was 2.1 hours.

## 10. Design flaws

Flaws 1 to 17 were committed in `design_flaws_before_results.md` before the freeze and before the first test
call. Flaws found later are marked as such.

1. **The fixes come from errors on Raj's test stories, and the fresh stories share their wording.** E1's
   sentence describes exactly what these stories contain: trips with dates. This tests the fixes on new
   stories of the same kind. It does not show that they help with other kinds of memory.
2. **The fixes target dated records.** R1 pins only records with both dates. Neither fix helps with stays
   that have no end date, which phase 3 was about.
3. **Pinning can bring back a plan that has changed.** If the user leaves early or a plan becomes
   uncertain, the original dates can still cover the question date. The do-no-harm tests check for more
   stale calls and worse recall, but only in these ten scenarios and two kinds of recall question.
4. **Pinned records use up slots.** With up to 4 of the 8 slots pinned, other memories can be left out.
   The two recall questions are the only check for this. Neither is asked while a trip is on, so they do not
   show what pins push out.
5. **This is not a full factorial design.** K32 runs only with E0, and the 2,400-byte store runs only with
   R0. Results for R1 at 2,400 bytes, or for K32 with E1, are unknown.
6. **R1 changes two things at once:** the pin and the order of ties. Their separate effects are not measured.
7. **R0 depends on how the extractor names things.** Its ties are alphabetical, so different
   key names could make it better or worse by chance. The size of R1's gain over R0 depends on that too.
8. **The timelines are short,** with 6 or 7 messages each. Real archives are larger, so what is
   cut off, and what the fixes gain, could be very different.
9. **R2 uses the planner as it is.** Its terms replace the question instead of being added to it. It
   also chooses the mode, so a difference could come from either. A better planner prompt might do better,
   but none was tried.
10. **The main error-cause definition fits E1.** It needs the city and dates in one record, which is what
    E1 asks for. Fewer extraction errors under it partly means that E1 was followed. The second
    definition, which accepts a trip split over one message, and the accuracy results do not have
    this problem.
11. **The ten scenarios are equally common,** which is not how real users behave. Overall accuracy depends
    on this mix.
12. **The labels follow the suite's rules.** For example, after a trip the right action is to ask, even
    though a person might assume the user is back home.
13. **Each config ran once, one after another, over a few hours.** If Sail's behaviour changed during that time,
    part of a difference could come from when a config ran. Only R0+E0 and R1+E1 have replicates, run at the end.
14. **Extraction ran once per prompt.** This makes every comparison under the same prompt fair, but how much
    results would change with another extraction run was not measured. For E1 vs E0, that is part of
    the difference.
15. **The stale-call test and its difference measure slightly different things.** The test uses whether a
    timeline had any stale call. The difference uses the rate over probes. They can disagree.
16. **Recall questions are easy and similar.** They have two fixed wordings, both answered from simple facts, so
    they cannot detect every way the fixes could hurt other questions.
17. **One model on one host,** with the phase 2 settings. Other models may extract and read differently.
18. *(Found after the results were known.)* **The overall do-no-harm check on stale calls missed a large harm.**
    Stale calls during cancelled trips rose from 3 to 29, but all the others fell from 23 to 5. The total barely
    changed, so the test found nothing. A check for each scenario would have caught it.
19. *(Found after the results were known.)* **The mix of scenarios decides the overall result.** The gain is in the
    seven scenarios where the agent should search a city. The loss is in two of the three where it should
    ask. A more realistic share of changed plans could make the same fixes do more harm than good (see flaw 11).
20. *(Found after the results were known.)* **R0+E0 can be right for the wrong reason.** On cancelled and overlapping
    plans it usually asks, because it was shown no trip. Those right answers do not show that it understood
    the change. So comparing it with the fixes there partly measures how often the trip was shown.
21. *(Found after the results were known.)* **R1 pins by the question date, as the brief says, even when the question asks
    about another date.** So it cannot help with questions about the past, and its newest-first ties can hurt them.
22. *(Found after the results were known.)* **R1+E1 and K32 were not compared in a declared test,** so this report
    makes no formal claim about which is better. Both were compared only with R0+E0.
23. *(Found after the results were known.)* **The stories are short enough for K32 to show almost
    everything.** That favours K32. This test cannot show how far it helps when there are many more memories
    than it can show.

## 11. How to reproduce

The first commands need no key. The checks marked "needs runs" use folders that git does not store.

```sh
python3 -m unittest discover -s tests
python3 scripts/freeze_pipeline_fix.py check                # code, configs, stories, replicate quarter and log

# The frozen stories can be rebuilt. Each file must be the same as the committed one.
python3 -m memory_canvas.pipeline_suite prepare --split fresh-development --per-scenario 2 --output /tmp/development.jsonl
cmp /tmp/development.jsonl data/pipeline_fix/development.jsonl
python3 -m memory_canvas.pipeline_suite prepare --split fresh-test --per-scenario 30 --output /tmp/test.jsonl
cmp /tmp/test.jsonl data/pipeline_fix/test.jsonl
python3 -m memory_canvas.pipeline_suite subset --data data/pipeline_fix/test.jsonl --seed 20261130 --output /tmp/subset.json
cmp /tmp/subset.json data/pipeline_fix/test_subset.json

# Needs runs and .cache/: earlier phases and Raj's runs still replay exactly (sends nothing)
python3 scripts/replay_earlier.py --output results/pipeline_fix/earlier_replay.json
```

The rest needs an `.env` file with `CBT_BASE_URL` and `CBT_API_KEY` for Sail. It makes paid calls (section 12).

```sh
# Development. r1 was stopped (decision_log.md, section 3), so r2 is the official run.
WORKERS=64 SHARDS=300 bash scripts/run_pipeline_fix.sh development r2
python3 scripts/pipeline_size.py --root runs/pipeline_fix/development-r2 \
    --earlier runs/pipeline_fix/development-r1 --output results/pipeline_fix/sizing.json

# The test. It refuses to start if anything differs from frozen.json, and stops at a spending cap.
# It asks for failed extractions again by itself. Rerunning the same command resumes it.
WORKERS=64 SHARDS=300 bash scripts/run_pipeline_fix.sh test r1
python3 scripts/pipeline_figures.py --configs results/pipeline_fix/test_configs.csv \
    --causes results/pipeline_fix/test_error_causes.csv --output-dir results/pipeline_fix
python3 scripts/pipeline_tables.py results/pipeline_fix/test_summary.json
python3 scripts/recount_pipeline.py                         # needs runs: recounts from the raw answers
python3 scripts/pipeline_explore.py --json results/pipeline_fix/exploratory.json   # needs runs (section 7)
python3 scripts/trust_curve_usage.py --runs runs/pipeline_fix --cap-calls 40000 --cap-dollars 15 \
    --json results/pipeline_fix/usage.json
```

The test's reports, including both `attribution_*` folders, were copied unchanged from
`runs/pipeline_fix/test-r1/report/`. Model replies vary, so a
fresh run can differ slightly from these results.

## 12. Calls and cost

| Stage | Calls | Input tokens | Output tokens | Estimated cost |
| --- | --- | --- | --- | --- |
| Development r1 (stopped) | 259 | 166,874 | 109,991 | $0.06 |
| Development r2 | 1,136 | 1,121,270 | 231,120 | $0.20 |
| Test | 20,556 | 21,194,605 | 4,584,075 | $3.94 |
| **Total** | **21,951** | **22,482,749** | **4,925,186** | **$4.20** |

- **Both spending caps held:** 21,951 of 40,000 calls, and an estimated $4.20 of $15. `trust_curve_usage.py` counts every
  attempt in every run folder, including retries, failed requests and the planner requests. It prices the provider's
  token counts at Sail's list prices for the asap tier: $0.11 per million input tokens and $0.35 per million output
  tokens, from its catalog on 29 November. This is an estimate, not a bill. Requests that timed out returned
  no token counts. One request that was still in progress when r1 was stopped is not counted.
- **The test used less than estimated.** It used 20,556 calls and $3.94, against an estimate of 22,601 calls
  and $4.15. It took 1.1 hours, against 2.1. With up to 64 workers, the steps ran at 3.4 to 10.9 attempts a second. Every
  attempt in the test got a reply, so there were no rate-limit errors and no lost requests.

## 13. Waiting for review, and what to tell the team

No person has reviewed phase 4 yet.

**For Sanath to review**

1. **`team_note.md`** before you paste it, and **`poster_summary.md`** and the two figures before they go into
   Shantanu's draft.
2. **`decision_log.md`**, above all the E1 sentence, the pin and tie rules, the failure rules and the sizing rule.
3. **Section 7**, which is exploratory. Its explanations are from four errors that Claude read, and none has been
   checked by a person.
4. **The error causes.** They come from rules. `attribution_r0_e0/error_examples.md` and
   `attribution_r1_e1/error_examples.md` have examples of each step.
5. **What the poster should say about the fixes.** They help overall, but they have two serious harms, and K32
   did better on both main measures here. `poster_summary.md` says all of this.
6. **From phases 1 to 3:** phase 1's `your_verdict` column, phase 2's error labels and sample stories, and phase 3's
   labels, logs, versions and poster summary. The lists are in section 13 of `results/trust_curve/RESULTS.md`.

**What Raj and Shantanu should know** is in `team_note.md`, ready to paste. It has not been sent.
