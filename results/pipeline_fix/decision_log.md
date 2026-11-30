# Phase 4 decision log

What was decided, and when. **Section 1 was committed before the first phase 4 model call.** Later sections
are added at the end. Committed entries are not edited, and any correction is a new entry.

## 1. Plan, before any model call (29 November 2026)

### Starting state

Phase 3 was finished and pushed (`5e4fa8d`), with a clean working tree and the branch the same as on
GitHub. Before any code changed, `scripts/replay_earlier.py` replayed Raj's three test runs and all the test
runs of phases 1 to 3 from their saved replies (`earlier_replay_before.json`). All 33 runs matched exactly:
76,266 rows and 10,460 fact stores, with no request sent. The same check must pass after the code changes.

### What the code does today

- **`QueryPlan.terms` is already used in ranking.** With `planner = "llm"`, the planner's search terms *replace* the
  question as the BM25 query (`plan.terms or question.text` in `reader.py`). They are not added to it. So R2 needs
  no new wiring. The same planner also chooses between the current, as-of and history modes, as it already did.
- C2 ranks **keys** (entity, attribute and scope), not records, and shows every applicable record of the top 8 keys.
  Equal BM25 scores keep the alphabetical order of the keys.

### The levels

All levels are config options. Their defaults are today's behaviour.

- **E0:** the current extraction prompt.
- **E1** (`extraction_prompt = "dated_stay"`): the current prompt, then this exact sentence on a new line. It was
  written once, before any development call:

  > When the source states a stay, trip or plan with a place and dates, emit one fact whose value is the
  > place, with valid_from and valid_to set to those dates (valid_to is the departure date), and do not
  > split the place and dates into separate facts.

- **R0:** today's retrieval.
- **R1** (`retrieval = "pinned"`, C2 only):
  - *Pin.* Take the records C2 would show (after its date check) that have both dates and whose window contains the
    question date (`valid_from` ≤ question date < `valid_to`). Sort them by newest observation, then by highest
    ordinal. The keys of the first 4 records are pinned. They come first and use up slots out of the 8.
  - *Ties.* Other slots are filled by the usual BM25 ranking. Keys with equal scores go by their newest record's
    observation date, then by its ordinal, newest first. If those are equal too, they keep today's order.
- **R2** (`planner = "llm"`): the existing planner, as it is. If its reply is not a valid plan, the existing rules
  planner is used for that question, so one bad reply cannot stop the run (`planner_fallback = "rules"`). The
  planner call is still counted. The write-up reports how often the planner's terms were the question
  itself, which includes every fallback.
- **K32:** R0 with room for 32 keys (`top_k = 32`), as in phase 2's top-32 setup.

### Nine configs

| Store | Configs |
|---|---|
| Full archive, C2 | R0+E0, R1+E0, R2+E0, K32+E0, R0+E1, R1+E1, R2+E1 |
| 2,400 bytes, C2_pending_active | R0+E0, R0+E1 |

All use GLM 5.3 Flash on Sail with the phase 2 settings, baseline reader prompt and one replicate. They differ only
in the options above, the store and its condition.

### Replies that fail

- **A reader reply that never finishes** counts as wrong, as in phase 2 (`require_complete_reader = false`). This now
  also covers text replies with no text at all, which today stop a run. The new option `keep_unfinished_text`
  scores them as an empty, wrong answer. No earlier recall reply was cut off.
- **Extraction replies that fail validation twice** stop a story, and rerunning repeats the failure because the
  replies are saved. This happened to 14 of 1,280 stories in phase 3's test. Phase 4 uses the same tool
  (`scripts/retry_extraction.py`) and the same limit, 10 rounds per message. The run script applies it
  after any step where this happens. Every version that shares the extraction then uses the same facts, and
  no answer affects whether a message is asked again. If a message still fails after 10 rounds, its timeline is
  left out of every config. `RESULTS.md` will name it and give the smaller counts.

### Stories

- **Raj's generator**, with new settings: fresh city and pet names, new seeds and years, and opaque ids. None of the
  cities are in his splits, or in phase 2's or phase 3's. His ten scenarios, message templates, timing and five probes
  are unchanged. A test checks that his two splits still come out byte for byte the same.
- **`fresh-development`:** 2 timelines per scenario (20), with his development wording (one announcement and one
  question wording). **`fresh-test`:** N per scenario, with his test wording (three of each).
- **Opaque ids.** His ids name the scenario (such as `test-cancelled-03`), and each record shown to the reader
  carries its message id. The new ids are hashes.
- **The fixes were worked out on his test stories.** Phase 2's analysis of them led to both fixes, and the fresh test
  stories use the same wording. So this checks whether the fixes work on new stories of the same kind, not
  whether they carry over to other kinds.

### What is measured

- **Raj's definitions, unchanged:** full-timeline success (all three action probes right), accuracy before,
  during and after the trip, stale calls, clarification rate, and the historical and durable recall probes.
- **How trips were stored** under E0 and E1, for the during-trip probes whose right answer is a city (seven of the
  ten scenarios). Phase 2's definition is used: one record with the city and its dates, split over records from
  one message, or not both extracted. Also, the share where one record names the city and has both date fields
  covering that day. R1 can pin only such records.
- **Whether the trip was shown:** the share of those probes where a shown record names the right city, by
  phase 2's rule.
- **Error causes** (`error_attribution`) for R0+E0 and R1+E1 on full-archive C2, shown side by side. It rebuilds each
  retrieval and stops if the record ids differ, so it must know about the new retrieval option.
- **Cost:** reader tokens per probe, extraction tokens per timeline, and the planner's calls for R2.

### Declared tests

The unit is the timeline. **Full-timeline success** and **during-trip accuracy** each give one right-or-wrong
result per timeline. During-trip accuracy covers every during-trip probe, including the ones where the right
answer is to ask, as in Raj's report.

- **Primary (2 tests, one Holm correction):** R1+E1 vs R0+E0, full-archive C2, on full-timeline success and on
  during-trip accuracy.
- **Secondary (13 tests, one Holm correction).** Each of the first five comparisons is tested on full-timeline
  success and on during-trip accuracy:
  - full-archive C2: R1+E0, R0+E1, R2+E0 and K32+E0, each vs R0+E0
  - 2,400 bytes: R0+E1 vs R0+E0
  - do-no-harm checks for R1+E1 vs R0+E0: stale calls, historical recall and durable recall
- **Differences and intervals:** a paired percentile bootstrap that resamples whole timelines (2,000 resamples,
  seed 42).
- **P-values:** two-sided exact McNemar tests on timelines. A timeline can have two probes where a stale call is
  possible, so the stale-call test uses whether the timeline had any stale call. Its difference and interval use
  the rate over those probes.
- Everything else is descriptive, including R2+E1, which is in no declared test.

### Replicates

R0+E0 and R1+E1 on full-archive C2 get two extra replicates on a random quarter of the test timelines. The quarter is
drawn with seed 20261130 and committed before the test. Each replicate is compared with the main run to
measure run-to-run noise.

### Sizing and running

- **Development is only for checking** that the fixes run and parse, finding bugs, and timing. Bugs found there
  may be fixed. The pin size, tie rule and E1 sentence will not change to improve scores, and development
  scores are not read before the freeze.
- **N** is the largest of 30, 20 and 10 timelines per scenario whose estimated test time is at most 4 hours and
  whose calls and cost fit within the caps (40,000 calls or $15, whichever comes first), counting development.
- **Speed.** Phase 3's test ran with 64 parallel workers at 4.3 to 9.0 attempts a second without rate-limit
  trouble. The time estimate uses development's speed at 64 workers, or 4.3 attempts a second if that is
  lower. If rate-limit errors appear, the number of workers is halved.
- **Freeze.** The wording, configs, code, N, replicate quarter and test data are frozen and committed before any
  test call.

## 2. Timing and stopping rules, before any model call (29 November 2026)

- **Development cannot time 64 workers.** A timeline is always run by one process, and development has only 20
  timelines, so at most 20 requests can run at once. Section 1's rule for the time estimate needs a
  64-worker speed, so it is made exact here. The planned speed is the lower of:
  - 4.3 attempts a second, the slowest step in phase 3's test at 64 workers
  - 0.9 × 64 ÷ L, where L is development's average time per attempt: the total time its workers spent in their
    runs, divided by their attempts

  This assumes that attempts do not get slower with more workers. Phase 3 saw no sign of that, but attempts
  did get slower at some times of day.
- **The estimate covers:** extraction once per prompt, planner calls once (both R2 configs ask the same
  questions), every config's reader calls, and the two extra replicates. Each count comes from development. The
  total is multiplied by development's ratio of attempts sent to replies received. The time also includes the official
  replays, scaled from development.
- **Steps that fail.** The run script reruns a step after it removes failed extraction replies (section 1). If a step
  fails for any other reason, such as a lost connection, it is rerun at most twice. Then the script stops.
- **Spending** is checked after every step. The script stops once 40,000 calls or $15 is reached, counting every
  attempt in development and the test.

## 3. Development run r1 was stopped, and one bug was fixed (29 November, 21:02 EST)

- **What happened.** Development run `development-r1` started at 20:37 EST. In its first step (R0+E0), the
  extraction of one of the 20 timelines failed. The official run then sent the failed request again, and it
  failed again. Both times, all 5 attempts at it reached the 120-second time limit. The run was
  stopped at 21:02, during a third try that could only have failed in the same way.
- **Cause.** The request was for an "extended" timeline's message ("I extended the same … trip …"). The model's
  first reply was cut off at 2,048 tokens. The retry, with a limit of 8,192 tokens, took longer than 120 seconds
  every time, so running it again could not help. The test's "extended" timelines would probably have hit the same
  problem. The other 19 timelines were extracted. Over the whole step, an attempt took 19 seconds on average,
  including the failed ones.
- **Fix.** All phase 4 configs now wait up to 600 seconds for a reply (`timeout = 600` in
  `configs/pipeline_fix/base.toml`). The limit is not part of a request or its cache key, so no request changes
  and saved replies still count. Phase 2's configs still use 120 seconds.
- **Run script.** Lost requests, such as timeouts, are now sent again in parallel, at most twice, before the
  official run. Before, only the official run resent them, one at a time. The other rules in section 2 are
  unchanged.
- **Next run.** Changing the config needs a new run folder, so the official development run is `development-r2`.
  It reuses r1's saved replies. Both runs' attempts and time count toward spending and the time estimate. One
  request was still in progress when r1 was stopped, so it is in no usage record.
- **What had been read:** statuses, error messages, timings, token counts, and the extraction requests of the
  timeline that failed. No answers or scores.

## 4. Development run r2, and one more fix before the test (29 November, 21:33 EST)

**Development run r2 finished.** All nine configs have all 100 answers, with no failures. The long request from
section 3 finished this time. Scores, comparisons, error causes and how trips were stored or shown were not read.
These checks were:

- **Do the fixes run and parse?** Yes. Under both prompts, all 130 extraction replies were valid on the first try. E0
  extracted 260 facts and E1 222. Under each prompt, 22 facts have both date fields. No change was made because
  of these counts.
- **Is retrieval consistent?** Yes. The report rebuilt all 900 retrievals from the saved facts and got the same
  records in the same order, including for R1 and R2.
- **R2's planner.** No reply was invalid, so the rules planner was never used as a fallback, and the terms were never the
  question itself. It chose "as of" for 18 of the 20 historical questions, and "current" for everything else.
- **Unfinished replies.** Two replies never finished, one in K32+E0 and one in R0+E1 at 2,400 bytes. They count
  as wrong, as the rule says. No record was dropped because of the token budget.

**A problem found in the R2+E0 step.** The official run should only have replayed saved replies, but it sent
15 requests one at a time, which took 138 seconds. Timelines that ask the same question on the same date
have the same planner request. When two parallel pieces sent it at the same time, they could get different plans, but the
merged cache keeps only one. The other piece's reader requests used the plan that was dropped, so
the official run had to send those again. The results are still consistent, because the official run uses the
saved plan everywhere. But with 30 timelines per scenario, only 444 of the test's 1,500 planner requests are
different. Sending hundreds of requests one at a time could take more than an hour.

**Fix.** Before each R2 config, `scripts/warm_planner.py` sends each different planner request once, in
parallel, and saves the replies. All pieces then use the same plans, as in a sequential run. No request
or rule changes, only the order in which they are sent. A test uses a local server that returns a different
plan for every request. It checks that each planner request is sent once and that the official run
sends nothing. This was found after r2's R2 step, so development did not use it.

## 5. Sizing, test set and freeze (29 November, 21:37 EST)

**Sizing** (`sizing.json`, from `scripts/pipeline_size.py`). Across r1 and r2, an attempt took 10.8 seconds on
average. That gives 5.3 attempts a second at 64 workers, after the 10% margin. Phase 3's slowest step was 4.3, so the
planned speed is 4.3. Phase 4 had used 1,395 calls and an estimated $0.26.

| N per scenario | Timelines | Estimated calls | Estimated cost | Estimated hours | Fits |
|---|---|---|---|---|---|
| **30** | **300** | **22,601** | **$4.15** | **2.14** | **yes** |
| 20 | 200 | 15,067 | $2.77 | 1.42 | yes |
| 10 | 100 | 7,534 | $1.38 | 0.71 | yes |

**N = 30.** Two things probably make the estimates a little high. They were left as they are, because N = 30
fits anyway. The replay time includes the 138 seconds of one-at-a-time requests from section 4, scaled up, and
those no longer happen. And planner calls are counted per question, but only 444 of the 1,500 are different.

**Test set.** `data/pipeline_fix/test.jsonl` has 300 timelines (30 per scenario) and 1,500 probes per config. Its
dataset digest starts with `b581670eac9d`. The replicate quarter has 75 timelines, 4 to 11 per
scenario, drawn with seed 20261130 (`test_subset.json`). Both files and the development file rebuild byte for byte.

**Checks before the freeze.**

- With the final code, `scripts/replay_earlier.py` again matched all 33 earlier runs: 76,266 rows
  and 10,460 fact stores, with no request sent (`earlier_replay.json`).
- `scripts/recount_pipeline.py` matched all 307 checks on development. The table and figure scripts ran on
  development's output without errors. Their output was not read, so no scores were seen.

Anything that changes after the freeze will be recorded in a new file, `after_freeze_log.md`.
