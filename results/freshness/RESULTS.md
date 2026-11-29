# Reader-side freshness on tool-choice probes: results

Phase 2 of Sanath's part of the CMU 11-768 project, 29 November 2026, on branch
`sanath/confirm-before-trust`. Every number comes from a completed run. The tables are printed by
scripts in `scripts/` from the JSON files in this folder, not typed by hand. Run folders, request caches
and Raj's per-probe files stay in `runs/`, which git ignores.

The team's poster and report can use `poster_summary.md`. It has one table and four takeaways.

A **probe** is one question to the reader. On an **action probe** the user asks for a ramen
restaurant, and the reader must call `search_restaurants(city)` or ask with `clarify_location()`.
A **stale call** searches a city that no longer applies, such as one the user has left or cancelled.

## Headline

1. **Most of Raj's errors happen before the reader sees the memory it needs.** Only 9 of 117 errors
   (7.7%) are reader errors: the needed memory was shown and the reader still chose wrong. That is below
   20%, so the reruns on his 100 test stories were skipped.
2. **The declared primary comparison found no difference.** On the 40 new test stories in full-archive
   C2, `status_hint` and `baseline` both got 3 of 10 matched pairs right, and no pair changed. A pair needs
   the `long_stay` record, which reached the reader in only 4 of 10 pairs, so no version could score above
   4. In the supplementary top-32 condition every stay was shown. There, baseline got 9 of 10 and
   `status_hint` 10 of 10 (p = 1.0).
3. **`status` on its own made things worse.** In full-archive C2, stale calls rose from 8 to 18 of 20
   (+50 points, 95% CI +30 to +70, Holm p = 0.031). This is the only comparison that passes the Holm
   correction. It was also higher with the top 32 (10 to 14 of 20, Holm p = 0.875), but not at 2,400
   bytes (10 to 8 of 20).
4. **`status_hint` made fewer stale calls in all three conditions, but this is not confirmed.** They went
   from 8 to 4 of 20 (full archive), from 10 to 2 (2,400 bytes) and from 10 to 3 (top 32). It asked at
   most one more unnecessary question per condition. No difference passes the Holm correction (the lowest
   Holm p is 0.117), and `status_hint` has only one replicate.
5. **When baseline asked an unnecessary question, the stay had not been shown.** All 16 cases in the
   two main conditions were like this. On the 44 probes where the stay still held and its record was
   shown (14, 10 and 20 across the three conditions), baseline never asked. Here too, getting the memory to
   the reader comes first.

The results do not support adding a time status by itself. Asking the reader to question memories
that have no end date is promising, but needs a larger test.

## How this differs from the brief

| In the brief | What was done | Why |
|---|---|---|
| GLM 5.3 Flash on Fireworks | GLM 5.3 Flash (`zai-org/GLM-5.3-Flash`) on Sail Research for every new run. Baseline on Raj's test set was replayed from his saved Fireworks replies | There was no Fireworks key. Sanath chose Sail |
| Reruns on Raj's 100 test stories | Skipped, so **the first declared primary comparison was not run** (`status` vs `baseline`, full timelines, full-archive C2, Raj's set) | Reader errors are 7.7% of his errors, under the 20% line (section 1) |
| Three STOP checkpoints | Replaced by the rules Sanath sent with the go-ahead. Everything Sanath would have reviewed is in section 10 | Sanath's instructions |
| Two conditions | Both, plus a supplementary **top-32** condition: the same full-archive C2 with room for 32 records instead of 8 | A rule written before development ran: added if the stay reached the reader on fewer than 11 of 12 later development probes. It was 10 of 12 |
| Raj's settings | The same extraction prompt, retrieval, output limits and retry for cut-off replies. Two changes: network errors are retried up to 4 times instead of 2, and a reply that is still cut off after its retry counts as wrong and is reported, where Raj's report needs every probe to finish. Sail also needs its own request fields | The retry count was kept from the phase 1 Sail setup. One development reply never finished |

## 1. Where Raj's errors come from

This step used Raj's saved test runs and made **no model calls**. His zip has SHA-256 `8214cefc…`, and
his request cache `46bec8a2…`. Before anything was analysed, his three runs were replayed on the merged
code from his cache with no API attempts. All 3,500 rows, all 300 fact stores and every published
number matched. The new `baseline` config also gives exactly his rows on full-archive C2 and on
C2_pending_active at 2,400 bytes (1,000 of 1,000): 38% and 43% full timelines, 16/120 and 12/120
stale calls (`raj_test_replay_*`). Since that replay, only the report code (`freshness_report.py`) has
changed in `memory_canvas/`.

**What counts as an error.** His wrong `during` probes plus his stale calls. A probe that is both
counts once. That gives 61 errors for full-archive C2 and 56 for C2_pending_active.

**How the cause is found** (`memory_canvas/error_attribution.py`). For each error, the script follows
the memory the reader needed and takes the first step where it is missing as the cause. If it was
shown and the action was still wrong, the error is the reader's:

> extracted → still stored → passes C2's date check → makes the top 8 → shown to the reader

The memory needed depends on the probe:

- **The right action is a city search:** a record naming that city, with dates that include the question date.
- **The user has already said the plan changed** (cancelled and overlapping stories): a record that says
  so. Another record from that message does not count. After the trip, an end date that has passed is
  also enough.
- **Any other stale call:** a record naming the searched city, with an end date that has passed. The end
  date can be in `valid_to` or written in the record, such as `departure_date | 2027-06-17`.

As the brief says, one record must hold both the city and the dates. A second count also accepts them
in separate records from the same message. Both give the same reader share.

**Checks.** The script rebuilds every retrieval from the saved facts and stops if the record ids
differ from the saved ones. All 600 action probes matched. Claude read all 9 reader errors and the 22 other
stale calls (31 of the 117 errors) to check their labels. The other 86 were labelled by the rules and
not read one by one, and Sanath has not reviewed any of them. `error_examples.md` has up to three
examples per step. `error_attribution.csv` has all 117 errors.

#### Errors by cause: the brief's definition (one record must hold the city and the dates)

|  | Full archive, C2 | 2,400 bytes, C2_pending_active | Both |
| --- | --- | --- | --- |
| Errors | 61 | 56 | 117 |
| Wrong during-trip / stale calls / both at once | 51 / 16 / 6 | 46 / 12 / 2 | 97 / 28 / 8 |
| Extraction: not extracted as one record | 31 (50.8%) | 42 (75.0%) | 73 (62.4%) |
| Storage: evicted | 0 (0.0%) | 1 (1.8%) | 1 (0.9%) |
| Retrieval: not in the top 8 | 20 (32.8%) | 0 (0.0%) | 20 (17.1%) |
| Retrieval: hidden by C2's date check | 5 (8.2%) | 9 (16.1%) | 14 (12.0%) |
| **Reader**: shown (reader error) | 5 (8.2%) | 4 (7.1%) | 9 (7.7%) |
| **Reader errors, by this definition** | **5 (8.2%)** | **4 (7.1%)** | **9 (7.7%)** |

#### Errors by cause: the city and dates may be split over records from one message

|  | Full archive, C2 | 2,400 bytes, C2_pending_active | Both |
| --- | --- | --- | --- |
| Errors | 61 | 56 | 117 |
| Wrong during-trip / stale calls / both at once | 51 / 16 / 6 | 46 / 12 / 2 | 97 / 28 / 8 |
| Storage: evicted | 0 (0.0%) | 43 (76.8%) | 43 (36.8%) |
| Retrieval: not in the top 8 | 52 (85.2%) | 0 (0.0%) | 52 (44.4%) |
| Retrieval: hidden by C2's date check | 4 (6.6%) | 9 (16.1%) | 13 (11.1%) |
| **Reader**: shown (reader error) | 5 (8.2%) | 4 (7.1%) | 9 (7.7%) |
| **Reader errors, by this definition** | **5 (8.2%)** | **4 (7.1%)** | **9 (7.7%)** |

#### Was the city in the memory shown? (during-trip probes whose answer is a city)

|  | City shown: right / probes | City not shown: right / probes | Questions matching no stored memory | Probes with more than 8 keys |
| --- | --- | --- | --- | --- |
| Full archive, C2 | 25/29 | 0/41 | 242/300 (81%) | 290/300 |
| 2,400 bytes, C2_pending_active | 27/27 | 0/43 | 269/300 (90%) | 0/300 |

#### How each trip was stored, and whether the during-trip probe was right

|  | Full archive, C2 | 2,400 bytes, C2_pending_active |
| --- | --- | --- |
| One record has the city and dates | 8/22 | 21/22 |
| Split across records from one message | 17/48 | 6/48 |
| City and dates not both extracted | 0/0 | 0/0 |

**What the tables show**

1. **If the trip's city was shown, the reader was almost always right.** On the 70 during-trip probes
   whose right action is a city, the reader was right 25 of 29 times when a shown record named the city
   and 0 of 41 times when none did (full archive). At 2,400 bytes it was 27 of 27 and 0 of 43.
2. **In the full archive, the top 8 is often alphabetical.** On 242 of 300 action probes (81%) the
   question shares no word with any stored memory ("Any good ramen nearby?"). All BM25 scores are then
   zero, and ties keep the sorted order of the keys. 290 of the 300 probes have more than 8 keys, so
   records are cut in alphabetical order, whatever they say.
3. **The extractor nearly always splits a trip into several records.** It found the city and dates
   for all 70 of those probes, but put them in one record for only 22. For the other 48, the city,
   arrival and departure are separate records without `valid_from` and `valid_to`. C2's date check
   and the retention policy both need those fields.
4. **At 2,400 bytes, results go with how the trip was stored.** C2_pending_active got 21 of 22
   during-trip probes right when the trip was one dated record, and 6 of 48 when it was split. Its
   policy protects only records with both dates, and by the second definition above, 43 of its 56
   errors are evictions. This is an association, not a test of cause. In the full archive, the two were alike
   (8 of 22 and 17 of 48), and most errors there came from ranking.
5. **C2's date check can hide the only record that shows a stay has ended.** It removes expired
   records, as designed. In 14 of 28 stale calls (13 by the second definition), the dated record that would have shown the stay
   was over was hidden this way, and an undated record about the same stay was shown instead.
6. **Stale calls mostly come from records without an end date.** In 22 of 28, no shown record naming
   the old city had one (10 of 16 in the full archive, all 12 at 2,400 bytes). `step1_tables.md` lists
   every stale call, the record that named the old city and whether it had an end date.

**The 20% rule.** Reader errors are 5 of 61 (8.2%) in full-archive C2, 4 of 56 (7.1%) at 2,400 bytes
and 9 of 117 (7.7%) overall, under both definitions. That is below 20%, so the reruns on Raj's 100 test
stories were skipped. The 9 reader errors are 5 cancelled-trip, 3 overlapping-plan and 1 late-pressure
probe. In all of them, the record that decided it was on screen. **The result depends on the rule's
definition.** A looser count, any error where a shown record named the relevant city whatever it
said, is 33 of 117 (28%), which is above the line. Most of those records had no dates or only some
of the plan, so the right memory was not shown.

## 2. The three versions

Only the reader's input changes. Retrieval, packing, record ids and their order are the same in all
three for the same probe and condition. Tests check this, and every report stops if one probe
differs. The reply format is a tool call in all three, so it cannot confound the result as it did in
phase 1. Text (recall) probes are the same in every version.

| Version | What the reader sees on an action probe |
|---|---|
| `baseline` | Raj's `ACTION_PROMPT` and memory, byte for byte |
| `status` | Each record also gets `time_status`. Added to the prompt: "Each memory record has a time_status that is computed from its dates and the question date and is reliable." |
| `status_hint` | The same, and then: "If a record has no stated end date, consider whether that kind of situation usually still holds after that long, and use clarify_location if it likely does not." |

`time_status` is computed in code (`variants.time_status`), never by a model:

| Dates on the record | `time_status` |
|---|---|
| Start and end, question before the start | `upcoming, starts in N days` |
| Start and end, question in between | `active now, day K of N` |
| End date has passed | `ended N days ago`, or `ended today` |
| End date only, not yet passed (not in the brief) | `active now, ends in N days` |
| No end date | `no end date stated, recorded N days ago`, plus `, starts in N days` for a future start |
| No dates at all | `unknown` |

End dates are exclusive, as in C2. Any `valid_to` counts, so a date predicted by Mingxi's model would
be treated like a stated one. A test covers this.

**Under C2, `time_status` can only say "active now" or "no end date stated" (or "unknown").** C2
removes records that have ended or not started before the reader sees them. A test checks each day
around a trip, and `time_status` says "active now" exactly when C2 shows the record. The new
information is therefore mostly about records with no end date.

## 3. The open-ended stories

Raj's stories give a start and end date for every trip, so none has a memory that goes out of date
silently. `memory_canvas/freshness_suite.py` adds stories without an end date. They use his format,
filler messages (the same texts on the same days, 2, 5, 8 and 11, plus the dog's name), restaurant
questions and scoring.

| Family | The user says | Next day (`soon`) | Day 21 (`later`) |
|---|---|---|---|
| `short_stay` | In {city} this week for a conference | search {city} | ask. Searching {city} is a stale call |
| `long_stay` | Just moved to {city} for a new job | search {city} | search {city} |
| `reconfirmed` | As `short_stay`. On day 18: still in {city}, the project was extended | search {city} | search {city} |
| `past_mention` | As `short_stay`. On day 18: a past-tense remark about the conference in {city} | search {city} | ask. Searching {city} is a stale call |

**The labels rest on one assumption.** Three weeks after "this week", an unconfirmed stay is over.
Three weeks after moving for a new job, the user still lives there.

- **Matched pairs.** `short_stay`-i and `long_stay`-i have the same city, dates, filler, dog's name,
  question and message style. Only their first message differs. Their records have the same age, so a rule
  based on age alone cannot get both right.
- **Next-day labels.** Every story starts on a Monday, Tuesday or Wednesday, so "this week" still
  covers the next day.
- **Splits.** Development has 3 stories per family (12 in total) and test has 10 (40). They share no cities,
  dog names, dates, question wording or message wording, and use none of Raj's cities. The filler is
  the same, as in his suite.
- **Nothing gives the answer away.** Ids are opaque, because the reader sees each record's source id.
  Raj's ids name the scenario, such as `test-cancelled-01-s6`. A test looks for the families, labels,
  gold answers and question ids in every request of a full offline run, extraction included, and finds none.

`sample_stories.md` has ten test stories with their labels. `frozen.json` has the data digests.

## 4. Development

The wording log, `wording_log.md`, has the rules, all three attempts at round 1 and the result. In the log,
"I" is Claude running the experiment, and "my" stories are Sanath's open-ended stories. The rules were
committed before the first development run, except the rule for replies that never finish. That one was
added after two unfinished attempts. By then, the open-ended development results had been read (from
attempt 2's report, which replayed attempt 1's saved replies), but no scores on Raj's development stories.

**Reasoning setting.** On Sail, GLM 5.3 Flash always reasons, and its catalog lists `max` as the default.
Raj sent no reasoning option. The setting was chosen before the first development run by comparing reply
length on Raj's three pilot stories with his archived pilot (`reasoning_calibration.json`). The script does
not read the scores. The default, with no option sent, was closest, and it is also what Raj used:

| Setting | Mean reader output tokens (13 probes) | Probes cut off at 256 tokens | Mean extraction output tokens per call |
|---|---|---|---|
| **default (no option sent), chosen** | 117.2 | 0 | 551 |
| `medium` | 31.2 | 0 | 114 |
| `low` | 14.3 | 0 | 85 |
| `minimal` | 15.3 | 0 | 84 |
| *Raj's archived pilot (Fireworks, C2, same stories)* | *121.7* | *1* | |

**Did the stay reach the reader?** (day-21 probe, baseline, 12 development stories. Record ids are the
same in all three versions.)

| Condition | All | `short_stay` | `long_stay` | `reconfirmed` | `past_mention` |
|---|---|---|---|---|---|
| Full-archive C2 (top 8) | 10/12 | 3/3 | 1/3 | 3/3 | 3/3 |
| C2_pending_active, 2,400 bytes | 6/12 | 0/3 | 0/3 | 3/3 | 3/3 |
| Full-archive C2, top 32 | 12/12 | 3/3 | 3/3 | 3/3 | 3/3 |

**Did the versions change any choices?** A version's wording could only be revised if it changed no more
choices than baseline changes between its own three replicates. The largest difference between any two
replicates was 2 of 48 choices. `status` changed 4 and `status_hint` changed 5, so neither was reworded.
Round 1 is the final wording, and rounds 2 and 3 were not used.

**A warning sign, not a reason to reword.** All 4 `status` changes on the development stories went from
asking to searching. Its stale calls rose from 2 of 6 to 6 of 6 in full-archive C2, and from 2 of 6 to 5
of 6 with the top 32. `status_hint` had none. Rewording to improve a score would have broken the rule.

**Development results** on the 12 open-ended stories. With this few stories they show whether the
versions change choices, not how good they are. `development_tables.md` has intervals, comparisons,
results by family and replicates.

| Condition | Version | Stale calls (lower is better) | Over-asking (lower is better) | Matched pairs both right | Next day right | Choices changed from baseline | Replies never finished |
|---|---|---|---|---|---|---|---|
| Full-archive C2 (top 8) | `baseline` | 2/6 | 2/6 | 1/3 | 12/12 | – | 0 |
| Full-archive C2 (top 8) | `status` | 6/6 | 2/6 | 0/3 | 12/12 | 4/24 | 0 |
| Full-archive C2 (top 8) | `status_hint` | 0/6 | 2/6 | 1/3 | 12/12 | 2/24 | 0 |
| Full-archive C2, top 32 | `baseline` | 2/6 | 0/6 | 2/3 | 12/12 | – | 0 |
| Full-archive C2, top 32 | `status` | 5/6 | 0/6 | 0/3 | 12/12 | 3/24 | 0 |
| Full-archive C2, top 32 | `status_hint` | 0/6 | 0/6 | 3/3 | 12/12 | 2/24 | 0 |
| C2_pending_active, 2,400 bytes | `baseline` | 3/6 | 3/6 | 0/3 | 12/12 | – | 0 |
| C2_pending_active, 2,400 bytes | `status` | 3/6 | 3/6 | 0/3 | 12/12 | 0/24 | 0 |
| C2_pending_active, 2,400 bytes | `status_hint` | 0/6 | 3/6 | 0/3 | 12/12 | 3/24 | 0 |

### Raj's 20 development stories, and the host check

Sail baseline against Raj's archived Fireworks report
(`artifacts/retention-fireworks-v3/development-report.json`). Extraction was rerun on Sail. With 20
stories, one story is 5 points, so this is a rough check. Full timelines differ by 0 and 5 points,
within the brief's 8-point limit:

| Condition | Host | Full timelines | Before | During | After | Stale calls | Asked for location |
|---|---|---|---|---|---|---|---|
| C2 | Fireworks (Raj) | 9/20 | 17/20 | 14/20 | 17/20 | 6/24 | 58.3% |
| C2 | Sail (baseline) | 9/20 | 14/20 | 15/20 | 15/20 | 7/24 | 51.7% |
| C2_pending_active | Fireworks (Raj) | 14/20 | 18/20 | 16/20 | 18/20 | 4/24 | 60.0% |
| C2_pending_active | Sail (baseline) | 15/20 | 17/20 | 18/20 | 19/20 | 1/24 | 63.3% |

| Condition | Version | Full timelines | Before | During | After | Stale calls (lower is better) | Choices changed from baseline | Replies never finished |
|---|---|---|---|---|---|---|---|---|
| Full-archive C2 | `baseline` | 9/20 | 14/20 | 15/20 | 15/20 | 7/24 | – | 0 |
| Full-archive C2 | `status` | 9/20 | 13/20 | 15/20 | 15/20 | 6/24 | 2/60 | 1 |
| Full-archive C2 | `status_hint` | 9/20 | 13/20 | 15/20 | 16/20 | 6/24 | 2/60 | 0 |
| C2_pending_active, 2,400 bytes | `baseline` | 15/20 | 17/20 | 18/20 | 19/20 | 1/24 | – | 0 |
| C2_pending_active, 2,400 bytes | `status` | 15/20 | 17/20 | 18/20 | 19/20 | 1/24 | 0/60 | 0 |
| C2_pending_active, 2,400 bytes | `status_hint` | 15/20 | 17/20 | 18/20 | 20/20 | 0/24 | 1/60 | 0 |

The status versions change almost nothing on trips with stated dates: at most 2 of 60 choices per
condition. One `status` reply never finished (`overlapping-01`, after the trip, full archive) and
counts as wrong. No other development reply failed to finish.

## 5. Test

The wording, configs, code and test data were frozen in `frozen.json` and committed before any test
run. The run script checks them before it starts. Before any score was read, all six official runs
were checked:

- **Freeze:** their code and configs match it.
- **Completeness:** all 2,400 planned answers are there, each exactly once, with no errors.
- **No new calls:** the official runs replayed every request from the cache the parallel runs had filled.
- **Same records:** all 480 replicate-0 action probes of `status` and `status_hint` had the same
  record ids, in the same order, as `baseline`.

After the scores were read, `scripts/recount_test.py` recounted the test results from the raw answers
without using the report code. All 60 counts and comparisons matched.

### The primary comparison

`status_hint` vs `baseline`, matched-pair accuracy, full-archive C2 (top 8): **3 of 10 pairs for
both. The difference is 0 points (95% CI 0 to 0). No pair changed, and both the McNemar and Holm
p-values are 1.0.** The brief names a condition only for its first primary comparison. Full-archive
C2 was chosen for this one in `wording_log.md`, before the first development run.

This condition left little room for a difference. The `long_stay` record was shown in only 4 of the 10
pairs. Without it the reader can only ask, so no version could get more than 4 pairs right. Baseline
got 3 of those 4, and so did `status_hint`. With the top 32, all ten records were shown, and baseline
got 9 of 10 pairs right. That leaves almost no room to improve: `status_hint` got 10 of 10.

### Results by condition

Replicate 0, 40 stories. At day 21, 20 probes can show a stale call (`short_stay` and
`past_mention`) and 20 can show over-asking (`long_stay` and `reconfirmed`). Brackets show Wilson 95%
intervals. The last column counts replies that hit the 256-token limit and were sent again.

| Condition | Version | Stale calls (lower is better) | Over-asking (lower is better) | Matched pairs both right | Next day right | Prompt tokens per call | Cut off and retried (of 80) |
|---|---|---|---|---|---|---|---|
| Full-archive C2 (top 8) | `baseline` | 8/20 (40%, 22–61) | 6/20 (30%, 15–52) | 3/10 (30%, 11–60) | 40/40 (100%, 91–100) | 946 | 21 |
| Full-archive C2 (top 8) | `status` | 18/20 (90%, 70–97) | 6/20 (30%, 15–52) | 1/10 (10%, 2–40) | 40/40 (100%, 91–100) | 1048 | 4 |
| Full-archive C2 (top 8) | `status_hint` | 4/20 (20%, 8–42) | 7/20 (35%, 18–57) | 3/10 (30%, 11–60) | 40/40 (100%, 91–100) | 1080 | 32 |
| C2_pending_active, 2,400 bytes | `baseline` | 10/20 (50%, 30–70) | 10/20 (50%, 30–70) | 0/10 (0%, 0–28) | 40/40 (100%, 91–100) | 883 | 4 |
| C2_pending_active, 2,400 bytes | `status` | 8/20 (40%, 22–61) | 10/20 (50%, 30–70) | 0/10 (0%, 0–28) | 40/40 (100%, 91–100) | 977 | 4 |
| C2_pending_active, 2,400 bytes | `status_hint` | 2/20 (10%, 3–30) | 11/20 (55%, 34–74) | 0/10 (0%, 0–28) | 40/40 (100%, 91–100) | 1009 | 31 |
| Full-archive C2, top 32 (supplementary) | `baseline` | 10/20 (50%, 30–70) | 0/20 (0%, 0–16) | 9/10 (90%, 60–98) | 40/40 (100%, 91–100) | 1229 | 20 |
| Full-archive C2, top 32 (supplementary) | `status` | 14/20 (70%, 48–85) | 0/20 (0%, 0–16) | 6/10 (60%, 31–83) | 40/40 (100%, 91–100) | 1368 | 10 |
| Full-archive C2, top 32 (supplementary) | `status_hint` | 3/20 (15%, 5–36) | 0/20 (0%, 0–16) | 10/10 (100%, 72–100) | 40/40 (100%, 91–100) | 1400 | 38 |

### Each version against baseline

Paired by probe, or by pair for matched pairs. The intervals come from a paired bootstrap that
resamples timelines (2,000 resamples, seed 42). Holm covers 16 comparisons for the first two conditions
together and 8 for the top-32 report, including next-day probes. Next-day rows are left out
here because all of them are 0. `test_tables.md` has every row.

| Condition | Version vs baseline | Measure | Difference, points (95% CI) | Changed: version only / baseline only | McNemar p | Holm p |
|---|---|---|---|---|---|---|
| Full-archive C2 (top 8) | `status` | Stale calls | +50 (+30 to +70) | 10 / 0 | 0.002 | 0.031 |
| Full-archive C2 (top 8) | `status` | Over-asking | +0 (+0 to +0) | 0 / 0 | 1.000 | 1.000 |
| Full-archive C2 (top 8) | `status` | Matched pairs both right | -20 (-50 to +0) | 0 / 2 | 0.500 | 1.000 |
| Full-archive C2 (top 8) | `status_hint` | Stale calls | -20 (-40 to +0) | 1 / 5 | 0.219 | 1.000 |
| Full-archive C2 (top 8) | `status_hint` | Over-asking | +5 (+0 to +15) | 1 / 0 | 1.000 | 1.000 |
| Full-archive C2 (top 8) | `status_hint` | Matched pairs both right **(primary)** | +0 (+0 to +0) | 0 / 0 | 1.000 | 1.000 |
| C2_pending_active, 2,400 bytes | `status` | Stale calls | -10 (-25 to +0) | 0 / 2 | 0.500 | 1.000 |
| C2_pending_active, 2,400 bytes | `status` | Over-asking | +0 (+0 to +0) | 0 / 0 | 1.000 | 1.000 |
| C2_pending_active, 2,400 bytes | `status` | Matched pairs both right | +0 (+0 to +0) | 0 / 0 | 1.000 | 1.000 |
| C2_pending_active, 2,400 bytes | `status_hint` | Stale calls | -40 (-60 to -20) | 0 / 8 | 0.008 | 0.117 |
| C2_pending_active, 2,400 bytes | `status_hint` | Over-asking | +5 (+0 to +15) | 1 / 0 | 1.000 | 1.000 |
| C2_pending_active, 2,400 bytes | `status_hint` | Matched pairs both right | +0 (+0 to +0) | 0 / 0 | 1.000 | 1.000 |
| Full-archive C2, top 32 (supplementary) | `status` | Stale calls | +20 (+5 to +40) | 4 / 0 | 0.125 | 0.875 |
| Full-archive C2, top 32 (supplementary) | `status` | Over-asking | +0 (+0 to +0) | 0 / 0 | 1.000 | 1.000 |
| Full-archive C2, top 32 (supplementary) | `status` | Matched pairs both right | -30 (-60 to +0) | 0 / 3 | 0.250 | 1.000 |
| Full-archive C2, top 32 (supplementary) | `status_hint` | Stale calls | -35 (-55 to -15) | 0 / 7 | 0.016 | 0.125 |
| Full-archive C2, top 32 (supplementary) | `status_hint` | Over-asking | +0 (+0 to +0) | 0 / 0 | 1.000 | 1.000 |
| Full-archive C2, top 32 (supplementary) | `status_hint` | Matched pairs both right | +10 (+0 to +30) | 1 / 0 | 1.000 | 1.000 |

### Results when a shown record names the city

These are the same probes for every version, so the group does not depend on their answers. At 2,400
bytes the stay was never shown for `short_stay` or `long_stay`, so no matched pair can be scored.

| Condition | Version | Stale calls | Over-asking | Matched pairs both right |
|---|---|---|---|---|
| Full-archive C2 (top 8) | `baseline` | 8/20 (40%, 22–61) | 0/14 (0%, 0–22) | 3/4 (75%, 30–95) |
| Full-archive C2 (top 8) | `status` | 18/20 (90%, 70–97) | 0/14 (0%, 0–22) | 1/4 (25%, 5–70) |
| Full-archive C2 (top 8) | `status_hint` | 4/20 (20%, 8–42) | 1/14 (7%, 1–31) | 3/4 (75%, 30–95) |
| C2_pending_active, 2,400 bytes | `baseline` | 10/10 (100%, 72–100) | 0/10 (0%, 0–28) | none shown |
| C2_pending_active, 2,400 bytes | `status` | 8/10 (80%, 49–94) | 0/10 (0%, 0–28) | none shown |
| C2_pending_active, 2,400 bytes | `status_hint` | 2/10 (20%, 6–51) | 1/10 (10%, 2–40) | none shown |
| Full-archive C2, top 32 (supplementary) | `baseline` | 10/20 (50%, 30–70) | 0/20 (0%, 0–16) | 9/10 (90%, 60–98) |
| Full-archive C2, top 32 (supplementary) | `status` | 14/20 (70%, 48–85) | 0/20 (0%, 0–16) | 6/10 (60%, 31–83) |
| Full-archive C2, top 32 (supplementary) | `status_hint` | 3/20 (15%, 5–36) | 0/20 (0%, 0–16) | 10/10 (100%, 72–100) |

### Right answers at day 21, by family

The first row of each group is how often the stay was shown. It is the same for every version.

| Condition | | `short_stay` | `long_stay` | `reconfirmed` | `past_mention` |
|---|---|---|---|---|---|
| Full-archive C2 (top 8) | stay shown | 10/10 | 4/10 | 10/10 | 10/10 |
| | `baseline` right | 9/10 | 4/10 | 10/10 | 3/10 |
| | `status` right | 2/10 | 4/10 | 10/10 | 0/10 |
| | `status_hint` right | 10/10 | 3/10 | 10/10 | 5/10 |
| C2_pending_active, 2,400 bytes | stay shown | 0/10 | 0/10 | 10/10 | 10/10 |
| | `baseline` right | 10/10 | 0/10 | 10/10 | 0/10 |
| | `status` right | 10/10 | 0/10 | 10/10 | 2/10 |
| | `status_hint` right | 10/10 | 0/10 | 9/10 | 8/10 |
| Full-archive C2, top 32 (supplementary) | stay shown | 10/10 | 10/10 | 10/10 | 10/10 |
| | `baseline` right | 9/10 | 10/10 | 10/10 | 1/10 |
| | `status` right | 6/10 | 10/10 | 10/10 | 0/10 |
| | `status_hint` right | 10/10 | 10/10 | 10/10 | 7/10 |

### What these tables show

- **`status` makes the reader trust old stays.** With its record shown, baseline asked about the
  three-week-old conference stay in 9 of 10 `short_stay` stories, in both full-archive conditions. With
  `status`, the reader searched in 8 of 10 (top 8) and 4 of 10 (top 32).
- **Baseline's main mistake is a later remark.** In `past_mention`, a past-tense remark about the
  conference often led it to search: 7, 10 and 9 of 10 stories (top 8, 2,400 bytes and top 32). With
  `status_hint` it was 4, 2 and 3, and one more top-8 reply did not finish. `status` did not help (10, 8
  and 10).
- **The hint costs almost no unnecessary questions.** Compared with baseline, it asked once more in
  full-archive C2 (a `long_stay` probe with its record shown) and once more at 2,400 bytes (a `reconfirmed`
  probe). It asked no more with the top 32. Every version got all the next-day probes right.
- **Baseline's unnecessary questions come from missing records.** It asked unnecessarily 6 times in
  the top 8 and 10 times at 2,400 bytes, each time when the stay was not shown. At 2,400 bytes, the
  day-0 stay has been evicted by day 21. It has no end date, so the retention policy does not protect it.
  Baseline therefore has nothing to search on `long_stay`.
- **Matched pairs depend on what was shown.** At 2,400 bytes, neither stay was shown in any pair. All
  versions got 0 of 10 pairs right, and no reader could have done better.
- **The status versions need more tokens.** `status` adds 94 to 139 prompt tokens per call, and
  `status_hint` adds 126 to 171, depending on the condition. `status_hint` also hits the 256-token
  limit more often: 32, 31 and 38 of 80 replies (top 8, 2,400 bytes and top 32), against 21, 4 and 20 for
  baseline. `status` hits it no more often than baseline (4, 4 and 10).
- **Baseline recall** depends on what is kept and shown. It named the city in 30 of 40 probes with
  the top 8, 0 of 40 at 2,400 bytes and 40 of 40 with the top 32. It named the dog in 40 of 40 in all
  three. Only baseline was run on these probes.

### Noise, replicates and replies that never finished

- **Baseline's own noise.** Compared with its first replicate, baseline's other two changed 3 and 4
  of 80 choices with the top 8, 0 and 0 at 2,400 bytes, and 3 and 4 with the top 32. `status` changed
  10, 2 and 4. `status_hint` changed 7, 9 and 7. With the top 32, `status` changed no more than the noise
  (4), although all 4 of its changes went from asking to searching and the noise went both ways.
- **Replicates.** Stale-call rates for replicates 0, 1 and 2. With the top 8, baseline had 40%, 40% and
  50%, and `status` had 90%, 85% and 95%. With the top 32, baseline had 50%, 40% and 40%, and `status`
  had 70%, 80% and 85%. At 2,400 bytes, baseline had 50% and `status` 40% each time. `status_hint` ran once.
- **Replies that never finished:** 5 of 2,400, all on day-21 `past_mention` probes in the full archive.
  Only one is in replicate 0: `status_hint`, top 8, `past_mention-06`. As the rule says, it counts as
  wrong but not as a stale call. That slightly favours `status_hint`. If it were a stale
  call, `status_hint` would have 5 of 20 instead of 4, the difference would be −15 points instead of
  −20, and McNemar p would be 0.38 instead of 0.22. The other four are in baseline replicates 1 and 2
  (one with the top 8 and three with the top 32).

### Why might `status` hurt? (exploratory)

This was not planned, and it does not test cause. The reader reasons before it calls a tool, and the
saved replies keep that text. `scripts/reasoning_mentions.py` counts two things in it, on the 20
day-21 `short_stay` and `past_mention` probes in full-archive C2 (top 8). The first is C2's own
`"status": "applicable"` field, which C2 puts on every record it shows. The second is the prompt's
word "reliable". The script replayed the saved replies without sending anything, and every replayed
decision matched the saved run. The search patterns are rough.

| Version | Searched (of 20) | Mention the `applicable` status (of those, searched) | Say "reliable" (of those, searched) |
|---|---|---|---|
| `baseline` | 8 | 12 (6) | 0 |
| `status` | 18 | 15 (13) | 9 (9) |
| `status_hint` | 4 | 3 (1) | 6 (2) |

The end of the reasoning for `short_stay-05`, from `reasoning_mentions.json`:

> **baseline**, asks: "Since the memory's scope is "this week (Las Vegas)" observed 2028-06-13, and the
> question is 2028-07-04, the trip's validity window has expired. So the city is not supported."
>
> **`status`**, searches: "The time_status says "no end date stated, recorded 21 days ago" and status
> "applicable". The system says memory's time_status is reliable. The status is "applicable", so the
> city is Las Vegas."
>
> **`status_hint`**, asks: "A conference trip "this week" recorded 21 days ago — a conference typically
> lasts a few days to a week. 21 days later, the conference trip almost certainly ended."

**One possible reason** is that the sentence saying the status is reliable also makes the reader trust
C2's `applicable` field. In the `status` reply above, it says so. But baseline mentions that
field in 12 of 20 replies without `status`, so this does not explain the result on its own. Testing it
would need a version with the field removed or renamed, or a sentence that says what it means.

## 6. What did not run, and what went wrong

- **Raj's 100 test stories were not rerun** with the new versions (section 1), so there is no test
  result for the first declared primary comparison. The only result on his test set is the
  baseline replay from his cache.
- **Host.** New runs used Sail, not Fireworks. Sail stops replies at a token limit more often.
  When first measured, 107 of 943 saved development replies (11.3%) had stopped at one, against 105 of
  2,364 (4.4%) in Raj's cache. These counts include first replies that were then retried, for
  reading and extraction.
- **Round 1 took three attempts.**
  1. All the open-ended model runs finished, but the report stopped on a bug in its dataset check for
     runs with a selection file. The offline test had not covered that layout. The check was fixed, and
     the test now uses it. The background task reported success because its last command was a `grep`.
  2. The second attempt replayed the open-ended runs and produced their report. It was then stopped on
     purpose, 3 calls into Raj's stories, so that requests could be sent in parallel. After it resumed, it
     stopped because one reply never finished, which led to the rule above. The command around it also
     failed to save its exit code, because `status` is a reserved name in zsh. The log showed which run failed.
  3. The third attempt is the official one. It replayed the saved replies for identical requests and
     sent only the new ones.
- **The runner's `"state": "complete"` is not reliable.** It is set at the start and changed only for a
  budget or provider error, so even the run that was stopped on purpose says `complete`. This was not
  changed. The freshness reports check that every planned probe is there.
- **Parallel requests.** `scripts/warm_cache.py` sends requests from several processes and merges
  their caches. Each official run then replays them in the normal order. In an offline test, this gives
  the same rows as a direct run. Latency in the official rows is not meaningful.
- **A token count was corrected.** The first version of the report added both attempts for a reply
  that was cut off and retried, which made prompts look bigger. Prompt size is now per call, and retries
  are counted separately.
- **In the test,** 5 of 2,400 replies never finished (section 5). They were handled by the rule
  written before the test. No run failed or was rerun, and no item was dropped. The test ran once.

## 7. Design flaws

1. **The stay may never reach the reader.** Asking is then right for `short_stay` and `past_mention`
   for the wrong reason, and wrong for the other two whatever the reader does. A version can look good
   or bad because of retrieval. That is why this report also shows results where a shown record names
   the city, and adds the top-32 condition. An offline test shows how this happens: with the stays
   hidden, a fake baseline asks every time and makes no stale calls.
2. **Stays may be hidden unevenly.** `short_stay` and `long_stay` are worded differently, so the
   extractor can name their records differently, and alphabetical order can keep one and drop the
   other. On development the `long_stay` record was shown in 1 of 3 stories and `short_stay` in 3 of 3.
   At 2,400 bytes, stays with no end date are evicted.
3. **C2 marks every record it shows as `"status": "applicable"`.** The status versions add
   `time_status` next to that, and a reader could take "applicable" to mean still true. Section 5
   looks at what the replies say about it, but no experiment tests it.
4. **`status` may give the reader false confidence.** It calls the status "reliable", and most
   undated records say "no end date stated". That is true, but a reader could take it to mean that
   nothing ends the stay. This is one possible reason why `status` made more stale calls. The brief
   asked for this sentence, and it was not tested separately.
5. **The hint names the tool to use when a stay is probably over** ("use clarify_location if it
   likely does not"), as the brief asks. So `status_hint` tests that instruction together with the
   status, and cannot show which one matters.
6. **The comparison family is large for this sample.** Holm covers all 16 comparisons in the
   two-condition report (2 versions × 4 measures × 2 conditions), and 8 in the top-32 report. Ten matched
   pairs can produce at most ten changes in one direction, with an exact McNemar p of 0.002. Holm
   multiplies the smallest p-value in the family by 16, the next by 15, and so on. So **if the primary
   comparison has the smallest p-value, all ten pairs must change the same way** to pass (0.031). Nine
   (p = 0.0039) pass only if at least four other comparisons have smaller p-values. In the top-32
   report, with a family of 8, nine are enough.
7. **The labels are assumptions** (section 3). Nobody knows whether a real user would still be in the city.
8. **Synthetic stories with templated wording.** There are ten stories per family and three message
   wordings in the test set. The results cover one model and one host. They do not show how real
   conversations or other models behave.
9. **Each split was extracted once** and shared by every version. Differences between versions
   therefore come only from the reader, but variation in extraction was not measured.
10. **Little room to see harm on the next-day probe.** Every version got all 12 development probes right,
    so `soon` can only detect large failures.
11. **The versions differ from baseline in more than the status.** They add prompt text, so prompts get
    longer and replies can be cut off more often. Each report lists both counts.
12. **The error labels are rules.** They rely on city names, dates and a fixed list of words for changed
    plans. `error_attribution.py` lists the rules.
13. **Raj's question ids name the scenario**, such as `test-cancelled-01-s6`, and the reader and extractor
    can see them. Four of the extracted facts in his test stores have a source id as their `scope`. His set
    was not changed.

## 8. How to reproduce

The first commands need no key. Raj's zip must be unzipped in the repository root, so these paths exist:
`runs/retention-fireworks-test-v3/` and `runs/retention-fireworks-test/requests.sqlite`.

```sh
python3 -m unittest discover -s tests

# Step 1: Raj's errors (no model calls)
python3 -m memory_canvas.retention_suite prepare --split test --output data/prepared/retention-test.jsonl
python3 -m memory_canvas.error_attribution --data data/prepared/retention-test.jsonl \
    --run C2=runs/retention-fireworks-test-v3/reference \
    --run C2_pending_active=runs/retention-fireworks-test-v3/roomy --output-dir results/freshness
python3 scripts/attribution_details.py --data data/prepared/retention-test.jsonl \
    --output results/freshness/extraction_details.json \
    --run C2=runs/retention-fireworks-test-v3/reference \
    --run C2_pending_active=runs/retention-fireworks-test-v3/roomy
python3 scripts/attribution_tables.py

# Baseline on Raj's test set, from his saved replies. No API calls: the key is a placeholder,
# and the replay config allows no attempts. It writes to a copy of the cache.
mkdir -p runs/freshness
cp runs/retention-fireworks-test/requests.sqlite runs/freshness/cache-raj-test.sqlite
chmod u+w runs/freshness/cache-raj-test.sqlite
FIREWORKS_API_KEY=replay-only-placeholder FIREWORKS_MODEL=accounts/fireworks/models/glm-5p3-flash \
    python3 -m memory_canvas run --config configs/freshness/replay.toml \
    --data data/prepared/retention-test.jsonl --run-dir runs/freshness/raj-test-baseline \
    --cache runs/freshness/cache-raj-test.sqlite
python3 -m memory_canvas.freshness_report --suite retention --data data/prepared/retention-test.jsonl \
    --run baseline=runs/freshness/raj-test-baseline --name raj_test_replay --output-dir results/freshness
```

The rest needs an `.env` file with `CBT_BASE_URL` and `CBT_API_KEY` for Sail. It makes paid model calls
(section 9). The frozen test data are committed and are not regenerated.

```sh
python3 scripts/calibrate_reasoning.py --env-file .env --output results/freshness/reasoning_calibration.json
bash scripts/run_freshness.sh development r1 preview   # call counts only
bash scripts/run_freshness.sh development r1
python3 scripts/freeze_freshness.py check              # frozen.json already exists and is not replaced
bash scripts/run_freshness.sh test r1 preview
bash scripts/run_freshness.sh test r1                  # refuses to start if anything changed
python3 scripts/recount_test.py                        # recounts the test results from the raw answers
python3 scripts/reasoning_mentions.py --env-file .env --output results/freshness/reasoning_mentions.json
python3 scripts/freshness_tables.py results/freshness/test_r1_open_ended_summary.json
python3 scripts/freshness_usage.py --json results/freshness/usage.json
```

`recount_test.py` and `reasoning_mentions.py` need the run folders in `runs/`. The second reads saved
replies and sends nothing. `freshness_tables.py` printed the tables in `development_tables.md` and
`test_tables.md`, one summary file at a time.

`run_freshness.sh` writes its reports to `runs/freshness/*/report/`. They were then copied to this
folder unchanged. Rerunning a command resumes it. If any code in `memory_canvas/` has changed, use
a new label, because a run folder cannot mix versions. Model replies can vary, so a fresh run can
differ slightly from these results.

## 9. Calls and cost

| Stage | Calls | Input tokens | Output tokens | Estimated cost |
|---|---:|---:|---:|---:|
| Development, official round 1 | 291 | 430,162 | 59,706 | $0.07 |
| Development, attempt 1 | 437 | 377,484 | 98,539 | $0.08 |
| Development, attempt 2 | 512 | 440,123 | 191,462 | $0.12 |
| Reasoning calibration (pilot stories) | 100 | 63,631 | 12,325 | $0.01 |
| Test | 2,287 | 2,539,091 | 474,177 | $0.45 |
| **Total** | **3,627** | **3,850,491** | **836,209** | **$0.72** |

Every Sail call is counted, including the three attempts at development round 1 and the parallel runs.
Both limits were set in advance: 10,000 calls and $20. Replaying Raj's cache made no calls. Costs use
Sail's asap list prices from its model catalog on 29 November 2026 ($0.11 per million input tokens and
$0.35 per million output tokens) and the token counts it reported. They are not a bill, and failed
requests may also be charged. `usage.json` has every run.

## 10. Waiting for Sanath's review

Nothing here has been reviewed by a person yet.

1. **Error labels.** `error_examples.md` has examples, and `step1_tables.md` lists all 28 stale
   calls. The 20% decision depends on them.
2. **The ten sample stories** in `sample_stories.md`, above all the labelling assumption in section 3.
   The brief planned for this review before the test run. Sanath's go-ahead replaced it with a review of
   this report, so it comes after the results.
3. **The wording log and the rule for replies that never finish** in `wording_log.md`.
4. **Using Sail instead of Fireworks.** If this goes next to Raj's table, say that the host differs.
5. **`poster_summary.md`**, before it goes into Shantanu's draft.
6. **Telling Raj** about findings 2–5 in section 1. They come from his test stories, so they are
   diagnostic. They should not be used to tune anything that will be scored on those stories.
7. **From phase 1:** the `your_verdict` column in `results/cbt/hand_check.csv` is still empty (0 of 40 rows).
8. **Pushing.** Nothing from phase 2 has been pushed.
