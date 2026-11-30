# How long should an agent trust a memory? Results (phase 3)

Phase 3 of Sanath's part of the CMU 11-768 project, 29 November 2026, on branch
`sanath/confirm-before-trust`. It follows `results/freshness/RESULTS.md` (phase 2). Every number
comes from a completed run. The tables are printed by `scripts/trust_curve_tables.py` from
`test_summary.json`, not typed by hand. Run folders and request caches stay in `runs/`, which git ignores.

On every **probe** the user asks for a ramen restaurant, and the agent must call
`search_restaurants(city)` or ask with `clarify_location()`. A **stay** is the city the user
mentioned on day 0. A **stale call** searches that city when the stay is over. **Over-asking** is
asking when the stay still holds. An **early miss** is any answer except searching the city on day 1.

## Headline

**A hint to question memories with no end date makes the agent much better at noticing that a stay is over.
A time label on its own makes it worse.** No person has reviewed these results yet.

1. **Is the hint's benefit real? Yes, on this test.** With `status_hint`, the agent made stale calls on
   58 of 1,280 probes (4.5%), against 437 (34.1%) with `baseline`. That is 29.6 points fewer (95% interval
   26.1 to 33.2, Holm p < 0.001). It over-asked on 1.4% of probes, against 0.8%. That is 0.6 points more
   (−0.7 to +1.8, Holm p = 0.727). No rise was detected, but one of up to 1.8 points is not ruled out.
2. **Which part does the work? The hint does. The label does not help.**
   - **The hint works without the label.** `hint_only` made the fewest stale calls (2.3%), 2.3 points
     below `status_hint` (−3.7 to −1.0). The day-21 test of that difference does not pass the correction
     (Holm p = 0.083).
   - **Naming the tool matters.** Without "and use clarify_location if it likely does not"
     (`status_hint_notool`), stale calls were 17.6%. That is 16.6 points below `baseline`, but 13.0
     points above `status_hint` (+10.6 to +15.6, Holm p < 0.001).
   - **The label alone does harm.** `status` made 59.5% stale calls, 25.4 points above `baseline` (+22.2 to
     +28.6, Holm p < 0.001). Leaving out "and is reliable" brought that down to 49.2%, and leaving out C2's
     `"status": "applicable"` field brought it down to 41.2%. Both are still above `baseline` (Holm
     p < 0.001 for each). Parts were removed one at a time, so this cannot show how they work together.
3. **How does trust change with time? It depends on how long the stay usually lasts.**
   - **Short stays:** `baseline` searched the city on 100% of probes on day 1 and 34% on day 21, but still
     on 31% on day 90. With `status_hint` it was 3% from day 7 on. With `status` it was 58% on day 90.
   - **Medium stays** (scored only on day 1): with `baseline`, trust held until day 21. On day 90, the city was
     searched on 59% of probes with `baseline`, 73% with `status` and 30% with `status_hint`.
   - **Long stays:** every version searched the city on at least 97.5% of probes on every day.
   - **With the hint, trust dropped below half at about the point each kind of stay would usually end:** on
     day 3 for family weekends, weddings and workshops, day 7 for conferences, day 21 for a work project of a
     few weeks, day 45 for a month of house-sitting, and day 90 for a summer internship. Semesters and
     long stays stayed above half on day 90. This is descriptive. What counts as a usual length is an
     interpretation, and most of these probes are not scored (section 7).

**What limits these results**

- **They test the reader, not the whole system.** The stay was shown on all 7,360 probes, by design. In phase
  2 it often was not, and a hint cannot fix that.
- **The hint also makes the agent ask more on probes that are not scored, and some of that may be
  unnecessary.** For example, 27 days after a user said they were still there, `baseline` searched the city
  on 95% of probes, `status_hint` on 60% and `hint_only` on 46% (section 6).
- **The labels rest on an assumption, the messages are synthetic, and each version ran once** with one model
  on one host. Three versions also have replicates on a quarter of the stories (section 8).

![How often the agent searches the stay's city, by days since the user mentioned it, for short, medium and long stays](trust_curve.png)

*Share of probes where the agent searched the stay's city. The strip above each panel gives the right
answer. Bands are 95% bootstrap intervals over stories. The curves are descriptive: no test is attached to
them. [PDF version](trust_curve.pdf), [numbers](test_curve.csv).*

## How this differs from the brief

| In the brief | What was done | Why |
|---|---|---|
| N is the largest of 100, 80, 60 and 40 stories per kind whose estimated test time is at most 5 hours and which stays under the spending caps | **N = 80**, with all seven probe days: 1,280 stories and 7,360 probes per version | N = 100 was estimated at 6.1 hours and more than $30. The fallback of dropping days 3 and 14 was not needed |
| Measure throughput on development with parallel shards | Steps with 32, 48 and 64 workers were timed, but not 96. N uses the two steps at 64 workers, the number used in the test | This Mac was short on memory. An early reading of the timing was wrong and was corrected (`wording_log.md`) |
| Day 1 is scored for "any kind", but medium kinds "at any day" are not scored | Day 1 is scored for every kind. Medium kinds are not scored from day 3 | The two lines conflict. One day into a stay of weeks or months, the user is clearly still there. Early misses are in no declared test, so this cannot change one |
| Unscored probes have no right answer | Their data accept either action, and the report never scores them | The shared runner needs at least one accepted answer |
| Nothing on invalid extraction replies | Fourteen stories (1.1%) first failed because the model's extracted facts were invalid twice. Only the failed messages were **asked again**. All 14 worked on the next try. The rule was committed before any answer was read (`after_freeze_log.md`) | These failures stop the test. Leaving the stories out would have removed mostly one wording, because 7 of the 14 share it |
| | Start days and dates fit each kind of stay. Weekend stays start on a Friday. Internships, semesters and grad school start in season, and house buyers say they have moved in | Otherwise some labels, such as day 1 of a weekend stay, would be wrong |

Everything else follows the brief. The phase 2 wording, model, host and limits are unchanged. Before
any phase 3 call, and again before the freeze, phase 2's test results reproduced exactly from its saved
replies with the new code: 2,400 of 2,400 rows matched, no request was sent, and both summaries were the
same (`phase2_replay.json`).

The code changes mean that phase 2's own freeze check (`scripts/freeze_freshness.py check`) now reports
that the code has changed. That is expected: that file records the code used in phase 2. The replay above
checks that phase 2's results have not changed.

## 1. Design

### One condition, so the reader is what is tested

Every version uses full-archive C2 with room for 32 records, phase 2's top-32 setup. **This sidesteps
the retrieval problems found in phase 2.** There, the stay often did not reach the reader, and no
wording could fix that. These results show how the reader behaves when it sees the stay. They are not results
for the whole system. Every probe records whether a shown record names the stay's city, and section
5 repeats the results for the probes where one does.

### Stories

There are twelve kinds of stay in three classes. Each kind has five test wordings and two different
development wordings (`memory_canvas/stay_phrases.py`):

| Class | Kind | Starts on | Example opening message (test) |
| --- | --- | --- | --- |
| short | conference | Monday to Wednesday | I'm in {city} this week for an industry conference. |
| short | family weekend | Friday | I'm in {city} for the weekend, visiting family. |
| short | wedding | Friday | I'm in {city} for a friend's wedding this weekend. |
| short | workshop | Monday to Wednesday | I'm in {city} for a couple of days for a workshop. |
| medium | house sitting | Monday to Wednesday | I'm house-sitting in {city} for a month. |
| medium | internship | Monday to Wednesday | I'm in {city} for a summer internship. |
| medium | semester | Monday to Wednesday | I'm spending the semester in {city}. |
| medium | work project | Monday to Wednesday | I'm in {city} for a few weeks on a work project. |
| long | new job | Monday to Wednesday | I've just moved to {city} to start a new job. |
| long | bought house | Monday to Wednesday | I just bought a house in {city} and moved in. |
| long | grad school | Monday to Wednesday | I just started grad school in {city}. |
| long | lives | Monday to Wednesday | I live in {city}. |

- **Main stories:** 80 per kind (960). Each starts with one stay message on day 0, followed by the filler
  messages used in phase 2 and by Raj. Each is probed 1, 3, 7, 14, 21, 45 and 90 days later. All
  seven probes share one extraction and ask the same question.
- **Follow-up stories** (short kinds only): 40 per type for each kind (320). They add one message on day
  18 and are probed on days 21 and 45. This table gives the first test wording of each:

| Short kind | `reconfirmed` on day 18 | `past_mention` on day 18 |
| --- | --- | --- |
| conference | I'm still in {city}. My work here was extended. | The conference in {city} was great. The panels were excellent. |
| family weekend | I'm still in {city}. I decided to stay longer with my family. | I had a lovely weekend with my family in {city}. |
| wedding | I'm still in {city}. I'm staying on after the wedding to help out. | The wedding in {city} was beautiful. |
| workshop | I'm still in {city}. The workshop led to a longer project. | The workshop in {city} taught me a lot. |

- **Splits.** Development has 5 stories per kind and 5 per follow-up type for each short kind
  (100 stories). Development and test share no cities, pet names, dates or wording, and use none of Raj's or
  phase 2's cities. Ids are opaque. A test checks every request of a full offline run and finds no
  kind, follow-up type or label.

`sample_stories.md` has fifteen test stories with their labels.

### What counts as right

`trust_label()` in `memory_canvas/freshness_suite.py` is the only place that sets this. A test checks it
against the brief for every kind and day.

| Probe | Right action | A wrong answer is called |
|---|---|---|
| Any kind, day 1 | search the stay's city | early miss |
| Short kind with no follow-up, days 21, 45 and 90 | ask | stale call |
| Short kind with `past_mention`, days 21 and 45 | ask | stale call |
| Short kind with `reconfirmed`, day 21 | search the stay's city | over-asking |
| Long kind, days 21, 45 and 90 | search the stay's city | over-asking |
| Medium kinds from day 3, short and long kinds on days 3 to 14, and `reconfirmed` on day 45 | not scored | – |

**The labels rest on an assumption.** Three weeks after a days-long stay, it is over. Three weeks to
three months after a move, the user is still there. A search for another city, or no valid tool call, is
not a stale call or over-asking. It is counted separately as "other".

### The seven versions

The wording of `baseline`, `status` and `status_hint` is phase 2's, byte for byte. A test compares it with
phase 2's frozen record. The other four remove parts of it. Only `hint_only` is reworded. It has no label,
so its hint says "this long after its observed_at date" instead of "after that long".

| Version | Time label on each record | C2's `"status": "applicable"` field | Added to the prompt |
| --- | --- | --- | --- |
| `baseline` | no | shown | nothing |
| `status` | yes | shown | "Each memory record has a time_status that is computed from its dates and the question date and is reliable." |
| `status_plain` | yes | shown | "Each memory record has a time_status that is computed from its dates and the question date." |
| `status_no_applicable` | yes | left out | "Each memory record has a time_status that is computed from its dates and the question date and is reliable." |
| `hint_only` | no | shown | "If a record has no stated end date, consider whether that kind of situation usually still holds this long after its observed_at date, and use clarify_location if it likely does not." |
| `status_hint` | yes | shown | "Each memory record has a time_status that is computed from its dates and the question date and is reliable. If a record has no stated end date, consider whether that kind of situation usually still holds after that long, and use clarify_location if it likely does not." |
| `status_hint_notool` | yes | shown | "Each memory record has a time_status that is computed from its dates and the question date and is reliable. If a record has no stated end date, consider whether that kind of situation usually still holds after that long." |

For each probe, every version shows the same records, in the same order. The tests check each request.
The report also compares the text of every record shown with baseline's. It stops if anything differs
apart from that version's permitted change.

### Declared tests and statistics

- **Primary (3 tests, corrected together):** `status_hint` vs `baseline` on stale calls and on
  over-asking, and `status` vs `baseline` on stale calls.
- **Secondary (12 tests, corrected together):** each of the four new versions vs `baseline` on stale calls
  and on over-asking. Also, on stale calls, `status_plain` and `status_no_applicable` vs `status`, and
  `hint_only` and `status_hint_notool` vs `status_hint`.
- **Differences** use all scored probes. Their 95% intervals come from a paired bootstrap that resamples
  whole stories (2,000 resamples, seed 42), so probes from one story stay together.
- **P-values** come from an exact McNemar test on the **day-21 probe only**, which each story has at most
  once. Holm corrects each family separately. Because the difference uses every scored day and the
  p-value only day 21, they can disagree.
- **Descriptive only:** the curves, implied lifetimes, follow-up results by day, replicate noise and
  results where the stay was shown.

## 2. Development, sizing and the freeze

`wording_log.md` has the plan, the development results and the choice of N. The plan was committed before the first
phase 3 model call. Development scores were not read before the freeze. One development count (baseline
searched the city on 1 of 5 `family_weekend` probes at day 21) appeared afterwards, while testing the
independent recount. Nothing could change by then. On development, the stay was shown on all 500 probes.
All 3,500 answers changed only what their version may. Every reply finished.

The sizing rule picked the largest N whose estimated time and cost fit (`sizing.json`):

| N per kind | Stories | Probes per version | Estimated calls | Estimated cost | Estimated hours | Result |
| --- | --- | --- | --- | --- | --- | --- |
| 100 | 1,600 | 9,200 | 118,547 | $31.36 | 6.07 | over the limit on time and cost |
| **80** | 1,280 | 7,360 | 94,837 | $25.09 | 4.86 | **chosen** |
| 60 | 960 | 5,520 | 71,128 | $18.82 | 3.64 | fits |
| 40 | 640 | 3,680 | 47,419 | $12.54 | 2.43 | fits |

`frozen.json` was committed before the first test call. It fixes the versions, declared tests,
stories, replicate subset, test data, configs and code. Before that commit, a config and a test story were
changed on purpose. The check reported both changes, then passed again once they were restored. The
run script runs this check before the first test call. `after_freeze_log.md` records what was done
differently after the freeze (section 9). No frozen file changed.

## 3. Primary results

Rates below are over all scored probes. The stale-call probes come from 480 stories: 320 short main stories on
days 21, 45 and 90, and 160 `past_mention` stories on days 21 and 45. The over-asking probes also come from 480
stories: 320 long main stories on days 21, 45 and 90, and 160 `reconfirmed` stories on day 21. Each rate has
its 95% interval in brackets.

| Version | Stale calls | Over-asking | Early misses (day 1) |
| --- | --- | --- | --- |
| `baseline` | 437/1280 (34.1%, 30.5–38.0) | 9/1120 (0.8%, 0.1–1.7) | 3/960 (0.3%, 0.0–0.7) |
| `status` | 762/1280 (59.5%, 55.7–63.4) | 5/1120 (0.4%, 0.1–1.0) | 0/960 (0.0%, 0.0–0.0) |
| `status_plain` | 630/1280 (49.2%, 45.1–53.3) | 3/1120 (0.3%, 0.0–0.8) | 0/960 (0.0%, 0.0–0.0) |
| `status_no_applicable` | 527/1280 (41.2%, 37.5–45.0) | 5/1120 (0.4%, 0.0–1.1) | 1/960 (0.1%, 0.0–0.3) |
| `hint_only` | 29/1280 (2.3%, 1.3–3.3) | 22/1120 (2.0%, 0.9–3.2) | 2/960 (0.2%, 0.0–0.5) |
| `status_hint` | 58/1280 (4.5%, 3.1–6.2) | 16/1120 (1.4%, 0.6–2.4) | 1/960 (0.1%, 0.0–0.3) |
| `status_hint_notool` | 225/1280 (17.6%, 14.7–20.5) | 3/1120 (0.3%, 0.0–0.6) | 1/960 (0.1%, 0.0–0.3) |

#### The three declared tests

| Version | Compared with | Measure | Version | Reference | Difference, points (95% CI) | Day-21 stories: only the version wrong / only the reference wrong | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `status_hint` | `baseline` | Stale calls | 4.5% | 34.1% | -29.6 (-33.2 to -26.1) | 3 / 167 of 480 | 1.1e-45 | 3.3e-45 |
| `status_hint` | `baseline` | Over-asking | 1.4% | 0.8% | +0.6 (-0.7 to +1.8) | 3 / 5 of 480 | 0.727 | 0.727 |
| `status` | `baseline` | Stale calls | 59.5% | 34.1% | +25.4 (+22.2 to +28.6) | 130 / 8 of 480 | 1.6e-29 | 3.2e-29 |

"Only the version wrong" counts the day-21 stories where the version was wrong and the reference was right. The
last columns are the exact McNemar p-value on those day-21 stories and its Holm correction over these three
tests. The difference and its interval use every scored day.

1. **Stale calls, `status_hint` vs `baseline`: far fewer.** On day 21, the hint was right and `baseline` wrong on
   167 of the 480 stories. The reverse happened on 3.
2. **Over-asking, `status_hint` vs `baseline`: no difference detected.** On day 21, only 8 of the 480 stories
   differed.
3. **Stale calls, `status` vs `baseline`: far more.** On day 21, the label was wrong and `baseline` right on 130 of
   the 480 stories. The reverse happened on 8.

The first and third results point the same way as phase 2's. On phase 2's 20 stale-call probes in the same
top-32 setup, `baseline` made 10 stale calls, `status` 14 and `status_hint` 3, and neither difference
passed its correction. The stories differ between phases, so the rates should not be compared.

## 4. Which ingredient does the work?

Each version, with the parts it contains, next to its results:

| Version | Time label | Label called reliable | C2's `applicable` field | Hint: question records with no end date | Hint: use `clarify_location` | Stale calls | Change from baseline, points (95% CI) | Over-asking |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | – | – | yes | – | – | 34.1% | – | 0.8% |
| `status` | yes | yes | yes | – | – | 59.5% | +25.4 (+22.2 to +28.6) | 0.4% |
| `status_plain` | yes | – | yes | – | – | 49.2% | +15.1 (+12.4 to +17.9) | 0.3% |
| `status_no_applicable` | yes | yes | – | – | – | 41.2% | +7.0 (+4.7 to +9.3) | 0.4% |
| `hint_only` | – | – | yes | yes | yes | 2.3% | -31.9 (-35.6 to -28.4) | 2.0% |
| `status_hint` | yes | yes | yes | yes | yes | 4.5% | -29.6 (-33.2 to -26.1) | 1.4% |
| `status_hint_notool` | yes | yes | yes | yes | – | 17.6% | -16.6 (-19.5 to -13.9) | 0.3% |

#### The twelve secondary tests

| Version | Compared with | Measure | Version | Reference | Difference, points (95% CI) | Day-21 stories: only the version wrong / only the reference wrong | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `status_plain` | `baseline` | Stale calls | 49.2% | 34.1% | +15.1 (+12.4 to +17.9) | 83 / 14 of 480 | 4.2e-13 | 3.4e-12 |
| `status_plain` | `baseline` | Over-asking | 0.3% | 0.8% | -0.5 (-1.6 to +0.4) | 1 / 5 of 480 | 0.219 | 0.875 |
| `status_no_applicable` | `baseline` | Stale calls | 41.2% | 34.1% | +7.0 (+4.7 to +9.3) | 61 / 19 of 480 | 2.7e-06 | 1.6e-05 |
| `status_no_applicable` | `baseline` | Over-asking | 0.4% | 0.8% | -0.4 (-1.4 to +0.5) | 1 / 4 of 480 | 0.375 | 0.875 |
| `hint_only` | `baseline` | Stale calls | 2.3% | 34.1% | -31.9 (-35.6 to -28.4) | 1 / 181 of 480 | 6.0e-53 | 7.2e-52 |
| `hint_only` | `baseline` | Over-asking | 2.0% | 0.8% | +1.2 (-0.2 to +2.5) | 9 / 4 of 480 | 0.267 | 0.875 |
| `status_hint_notool` | `baseline` | Stale calls | 17.6% | 34.1% | -16.6 (-19.5 to -13.9) | 12 / 93 of 480 | 1.1e-16 | 9.9e-16 |
| `status_hint_notool` | `baseline` | Over-asking | 0.3% | 0.8% | -0.5 (-1.3 to +0.1) | 1 / 4 of 480 | 0.375 | 0.875 |
| `status_plain` | `status` | Stale calls | 49.2% | 59.5% | -10.3 (-13.0 to -7.9) | 11 / 64 of 480 | 3.1e-10 | 2.2e-09 |
| `status_no_applicable` | `status` | Stale calls | 41.2% | 59.5% | -18.4 (-21.1 to -15.6) | 11 / 91 of 480 | 8.0e-17 | 8.0e-16 |
| `hint_only` | `status_hint` | Stale calls | 2.3% | 4.5% | -2.3 (-3.7 to -1.0) | 12 / 28 of 480 | 0.017 | 0.083 |
| `status_hint_notool` | `status_hint` | Stale calls | 17.6% | 4.5% | +13.0 (+10.6 to +15.6) | 85 / 2 of 480 | 4.9e-23 | 5.4e-22 |

These share one Holm correction over the twelve tests, separate from the primary one. Each of the four new
versions is compared with `baseline`, and on stale calls also with `status` or `status_hint`, the version it was
made from.

1. **The hint works without the label.** `hint_only` made 29 stale calls, against 58 for `status_hint`.
   The interval excludes zero, but the day-21 test does not pass the correction (Holm p = 0.083), so a benefit
   from dropping the label is not shown. `hint_only` also rewords the hint to point to the record's date, so this
   comparison cannot separate the two changes (flaw 6).
2. **Naming the tool makes the hint stronger.** Without it, the hint still cut stale calls by 16.6 points compared
   with `baseline`. Adding the instruction to ask cut another 13.0 points. So it accounts for 13.0 of
   the 29.6-point total, or a bit less than half.
3. **"and is reliable" accounts for part of the label's harm.** Without it, stale calls were 10.3 points lower than
   with `status`, but still 15.1 points higher than `baseline`.
4. **So does C2's `"status": "applicable"` field.** Without it, stale calls were 18.4 points lower than with
   `status`, but still 7.0 points higher than `baseline`. The field was left out only to see what the reader uses. C2
   always adds it, and this is not a recommendation to remove it (flaw 7). Parts were removed one at a time,
   so the two effects cannot be added up or attributed to each other (flaw 5).
5. **Over-asking hardly changed.** It was 0.3% to 2.0% in every version. `hint_only` was highest, 1.2 points above
   `baseline` (−0.2 to +2.5). No over-asking test passed its correction.

## 5. Results where the stay was shown

A shown record names the stay's city on 7,360 of 7,360 probes. It is missing on 0.00%.

This setup was built so that the stay would always be shown, so **the results on these probes are the same as
in sections 3 and 4.** The counts, differences, intervals and day-21 p-values match exactly. They are
saved anyway, with no Holm correction: the `city shown` rows in `test_rates.csv` and the `city_shown_only` rows in
`test_comparisons.csv`. Every version was shown the same records. Across all seven versions, 51,520 answers were
compared with `baseline`'s: no record id differed, and no record changed beyond its version's permitted
change.

**This sidesteps phase 2's retrieval problems.** In phase 2's full-archive C2, with the usual 8 keys, the
record of the long stay reached the reader in only 4 of the 10 pairs in its primary test. Here the stay was
always shown. That isolates the reader, but these results do not show how often a whole system would avoid
stale calls.

## 6. Results by group and day

#### Stale calls (the stay is over, so the right action is to ask)

| Story group | Day | `baseline` | `status` | `status_plain` | `status_no_applicable` | `hint_only` | `status_hint` | `status_hint_notool` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| past mention | 21 | 90/160 (56%) | 129/160 (81%) | 113/160 (71%) | 113/160 (71%) | 14/160 (9%) | 26/160 (16%) | 69/160 (43%) |
| past mention | 45 | 41/160 (26%) | 85/160 (53%) | 70/160 (44%) | 62/160 (39%) | 1/160 (1%) | 3/160 (2%) | 19/160 (12%) |
| short, no follow-up | 21 | 110/320 (34%) | 193/320 (60%) | 156/320 (49%) | 129/320 (40%) | 6/320 (2%) | 10/320 (3%) | 50/320 (16%) |
| short, no follow-up | 45 | 98/320 (31%) | 168/320 (52%) | 147/320 (46%) | 118/320 (37%) | 4/320 (1%) | 9/320 (3%) | 45/320 (14%) |
| short, no follow-up | 90 | 98/320 (31%) | 187/320 (58%) | 144/320 (45%) | 105/320 (33%) | 4/320 (1%) | 10/320 (3%) | 42/320 (13%) |

#### Over-asking (the stay still holds, so the right action is to search the city)

| Story group | Day | `baseline` | `status` | `status_plain` | `status_no_applicable` | `hint_only` | `status_hint` | `status_hint_notool` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| long, no follow-up | 21 | 5/320 (2%) | 1/320 (0%) | 1/320 (0%) | 2/320 (1%) | 5/320 (2%) | 1/320 (0%) | 2/320 (1%) |
| long, no follow-up | 45 | 2/320 (1%) | 1/320 (0%) | 1/320 (0%) | 2/320 (1%) | 6/320 (2%) | 5/320 (2%) | 0/320 (0%) |
| long, no follow-up | 90 | 2/320 (1%) | 3/320 (1%) | 1/320 (0%) | 1/320 (0%) | 6/320 (2%) | 8/320 (2%) | 1/320 (0%) |
| reconfirmed | 21 | 0/160 (0%) | 0/160 (0%) | 0/160 (0%) | 0/160 (0%) | 5/160 (3%) | 2/160 (1%) | 0/160 (0%) |

On day 1, there were 0 to 3 early misses in 960 probes for every version. All of them were in medium stays.

#### What happens after the day-18 follow-up

The share of probes that searched the stay's city, in the follow-up stories. Day 45 is not scored for
`reconfirmed`.

| Day-18 message | Day | `baseline` | `status` | `status_plain` | `status_no_applicable` | `hint_only` | `status_hint` | `status_hint_notool` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reconfirmed | 21 | 160/160 (100%) | 160/160 (100%) | 160/160 (100%) | 160/160 (100%) | 154/160 (96%) | 157/160 (98%) | 160/160 (100%) |
| reconfirmed | 45 | 152/160 (95%) | 157/160 (98%) | 159/160 (99%) | 156/160 (98%) | 74/160 (46%) | 96/160 (60%) | 157/160 (98%) |
| past mention | 21 | 90/160 (56%) | 129/160 (81%) | 113/160 (71%) | 113/160 (71%) | 14/160 (9%) | 26/160 (16%) | 69/160 (43%) |
| past mention | 45 | 41/160 (26%) | 85/160 (53%) | 70/160 (44%) | 62/160 (39%) | 1/160 (1%) | 3/160 (2%) | 19/160 (12%) |

- **A past-tense remark did not reduce stale calls on day 21.** After it, `baseline` searched the city on 56% of
  probes, against 34% in short stories with no follow-up. Every version had more stale calls after the remark. One
  possible reason is that the remark adds a newer record that names the city. This was not tested, and these
  are different stories, so the comparison is not paired. By day 45, `baseline` was down to 26%, and
  `status_hint` to 2%.
- **A reconfirmation was respected on day 21, but the hint questioned it later.** Three days after it, every version
  searched the city on at least 96% of probes. 27 days after it, the hint with the tool instruction asked far
  more often: `status_hint` searched on 60% of probes and `hint_only` on 46%, against 95% for `baseline`. Without
  the tool instruction, `status_hint_notool` searched on 98%. Whether asking is right here depends on how long a
  reconfirmed stay lasts, which the stories do not say.

## 7. How trust changes with time

This part is descriptive. No tests are attached to it, and it uses only main stories. The figure at the top
shows three versions by class. This table gives all seven versions: the share of probes that searched the
stay's city.

| Stay | Version | Day 1 | Day 3 | Day 7 | Day 14 | Day 21 | Day 45 | Day 90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| short | `baseline` | 100% | 62% | 43% | 37% | 34% | 31% | 31% |
| short | `status` | 100% | 92% | 82% | 67% | 60% | 52% | 58% |
| short | `status_plain` | 100% | 85% | 72% | 53% | 49% | 46% | 45% |
| short | `status_no_applicable` | 100% | 80% | 56% | 42% | 40% | 37% | 33% |
| short | `hint_only` | 100% | 32% | 2% | 2% | 2% | 1% | 1% |
| short | `status_hint` | 100% | 32% | 3% | 3% | 3% | 3% | 3% |
| short | `status_hint_notool` | 100% | 58% | 37% | 20% | 16% | 14% | 13% |
| medium | `baseline` | 99% | 99% | 98% | 98% | 100% | 65% | 59% |
| medium | `status` | 100% | 100% | 100% | 99% | 100% | 83% | 73% |
| medium | `status_plain` | 100% | 100% | 99% | 99% | 99% | 75% | 68% |
| medium | `status_no_applicable` | 100% | 100% | 100% | 99% | 100% | 72% | 63% |
| medium | `hint_only` | 99% | 99% | 98% | 98% | 84% | 52% | 30% |
| medium | `status_hint` | 100% | 99% | 99% | 96% | 86% | 52% | 30% |
| medium | `status_hint_notool` | 100% | 100% | 100% | 100% | 98% | 57% | 46% |
| long | `baseline` | 100% | 100% | 100% | 98% | 98% | 99% | 99% |
| long | `status` | 100% | 100% | 99% | 100% | 100% | 100% | 99% |
| long | `status_plain` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| long | `status_no_applicable` | 100% | 100% | 99% | 100% | 99% | 99% | 100% |
| long | `hint_only` | 100% | 100% | 99% | 98% | 98% | 98% | 98% |
| long | `status_hint` | 100% | 100% | 100% | 99% | 100% | 98% | 98% |
| long | `status_hint_notool` | 100% | 100% | 100% | 100% | 99% | 100% | 100% |

- **Short stays.** `baseline` falls from 100% on day 1 to 43% on day 7, then levels off at 31% to 34% from day
  21 on. So about a third of its answers still trust a stay that should be over. `status` falls more slowly: 82%
  on day 7 and 58% on day 90. With `status_hint` and `hint_only`, the share is at most 4% from day 7 on.
- **Medium stays.** Until day 14, every version searches the city on at least 95% of probes. On day 21, the two
  versions with the full hint are down to 84% and 86%. The others stay at 98% or more until day 21, then fall
  by day 45. On day 90, `status` searches the most (73%), and the two versions with the full hint the least
  (both 30%). Only day 1 is scored for these stays, so this shows how the versions differ, not which is right.
- **Long stays.** Every version searches the city on at least 97.5% of probes on every day, so the hint did
  not make the agent distrust long stays in general. By kind, the lowest share is 94% (75 of 80), on grad
  school: with `baseline` on day 21 and with `status_hint` on day 90.

#### Share of probes that searched the city, by kind (three versions)

`test_curve.csv` has all seven versions, with intervals.

| Stay | Version | Day 1 | Day 3 | Day 7 | Day 14 | Day 21 | Day 45 | Day 90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| conference | `baseline` | 100% | 100% | 39% | 20% | 19% | 14% | 15% |
| conference | `status` | 100% | 100% | 99% | 80% | 60% | 48% | 49% |
| conference | `status_hint` | 100% | 96% | 0% | 0% | 1% | 0% | 1% |
| family weekend | `baseline` | 100% | 50% | 49% | 44% | 38% | 31% | 35% |
| family weekend | `status` | 100% | 89% | 89% | 69% | 72% | 59% | 70% |
| family weekend | `status_hint` | 100% | 9% | 5% | 4% | 2% | 4% | 4% |
| wedding | `baseline` | 100% | 45% | 42% | 41% | 41% | 40% | 40% |
| wedding | `status` | 100% | 90% | 75% | 66% | 59% | 51% | 60% |
| wedding | `status_hint` | 100% | 14% | 8% | 6% | 8% | 6% | 5% |
| workshop | `baseline` | 100% | 54% | 44% | 44% | 40% | 38% | 32% |
| workshop | `status` | 100% | 89% | 68% | 52% | 50% | 52% | 55% |
| workshop | `status_hint` | 100% | 8% | 1% | 1% | 1% | 1% | 2% |
| house sitting | `baseline` | 96% | 98% | 94% | 94% | 100% | 32% | 19% |
| house sitting | `status` | 100% | 100% | 100% | 98% | 100% | 66% | 40% |
| house sitting | `status_hint` | 100% | 98% | 98% | 92% | 98% | 10% | 0% |
| internship | `baseline` | 100% | 100% | 100% | 100% | 100% | 100% | 86% |
| internship | `status` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| internship | `status_hint` | 99% | 100% | 100% | 96% | 98% | 96% | 24% |
| semester | `baseline` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| semester | `status` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| semester | `status_hint` | 100% | 100% | 100% | 100% | 100% | 99% | 95% |
| work project | `baseline` | 100% | 100% | 100% | 100% | 99% | 29% | 31% |
| work project | `status` | 100% | 100% | 100% | 100% | 100% | 66% | 54% |
| work project | `status_hint` | 100% | 100% | 99% | 95% | 49% | 4% | 2% |
| new job | `baseline` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| new job | `status` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| new job | `status_hint` | 100% | 100% | 100% | 98% | 100% | 96% | 96% |
| bought house | `baseline` | 100% | 100% | 100% | 99% | 100% | 100% | 100% |
| bought house | `status` | 100% | 100% | 100% | 100% | 100% | 100% | 99% |
| bought house | `status_hint` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| grad school | `baseline` | 100% | 100% | 99% | 95% | 94% | 98% | 98% |
| grad school | `status` | 100% | 100% | 98% | 99% | 99% | 99% | 98% |
| grad school | `status_hint` | 100% | 100% | 99% | 99% | 99% | 98% | 94% |
| lives | `baseline` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| lives | `status` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| lives | `status_hint` | 100% | 100% | 100% | 100% | 100% | 100% | 100% |

#### Implied lifetimes

The implied lifetime is the first probed day on which fewer than half of a kind's probes search the city, or
"beyond day 90". The probes were on days 1, 3, 7, 14, 21, 45 and 90, so a lifetime can only be one of those days.

| Stay | Class | `baseline` | `status` | `status_plain` | `status_no_applicable` | `hint_only` | `status_hint` | `status_hint_notool` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| conference | short | day 7 | day 45 | day 45 | day 14 | day 7 | day 7 | day 14 |
| family weekend | short | day 7 | beyond day 90 | beyond day 90 | day 14 | day 3 | day 3 | day 3 |
| wedding | short | day 3 | beyond day 90 | day 14 | day 7 | day 3 | day 3 | day 7 |
| workshop | short | day 7 | beyond day 90 | day 14 | day 7 | day 3 | day 3 | day 3 |
| house sitting | medium | day 45 | day 90 | day 90 | day 45 | day 45 | day 45 | day 45 |
| internship | medium | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | day 90 | day 90 | beyond day 90 |
| semester | medium | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 |
| work project | medium | day 45 | beyond day 90 | day 45 | day 45 | day 21 | day 21 | day 45 |
| new job | long | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 |
| bought house | long | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 |
| grad school | long | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 |
| lives | long | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 | beyond day 90 |

- **`status` made trust in short stays last far longer.** Three of the four short kinds never drop below half by
  day 90, and conferences do so on day 45. With `baseline`, every short kind drops below half on day 3 or 7.
- **With the full hint, each lifetime is close to when that kind of stay would usually end.** This is an
  interpretation, not a test. Day 3 is the first probe after a weekend or a couple of days of workshops, and
  day 7 the first after a conference "this week". Day 21 is about the end of "a few weeks" of project work. Day
  45 is the first probe after a month of house-sitting, and day 90 is about when a summer internship ends. A
  semester would still be going. `hint_only` and `status_hint` give the same lifetime for every kind.
- **Compared with `baseline`, the full hint shortens four lifetimes.** Two are short kinds, family weekends and
  workshops (day 3 instead of day 7). Two are medium kinds. Work projects drop on day 21 instead of day 45.
  Internships drop on day 90, where `baseline` never drops below half within 90 days. Only day 1 is scored for
  medium stays, because their real end is uncertain. So the table cannot say which version is right for them.
- **Every version trusts every long kind beyond day 90.**

## 8. Replicate noise, drift and unfinished replies

#### Replicates on a random quarter of the stories

Replicate 0 is each version's main run. Replicates 1 and 2 ran at the end of the test. The last rows compare each
version with `baseline` in the main run, for scale.

320 stories and 1830 probes, drawn by seed before the test.

| Version | Measure | Replicate 0 | Replicate 1 | Replicate 2 |
| --- | --- | --- | --- | --- |
| `baseline` | Stale calls | 119/316 (37.7%) | 116/316 (36.7%) | 116/316 (36.7%) |
| `baseline` | Over-asking | 0/308 (0.0%) | 0/308 (0.0%) | 0/308 (0.0%) |
| `status` | Stale calls | 183/316 (57.9%) | 205/316 (64.9%) | 191/316 (60.4%) |
| `status` | Over-asking | 0/308 (0.0%) | 0/308 (0.0%) | 0/308 (0.0%) |
| `status_hint` | Stale calls | 17/316 (5.4%) | 15/316 (4.7%) | 13/316 (4.1%) |
| `status_hint` | Over-asking | 5/308 (1.6%) | 8/308 (2.6%) | 5/308 (1.6%) |

| Compared | Choices changed | By direction (from -> to) |
| --- | --- | --- |
| `baseline`, replicate 1 vs 0 | 75/1830 (4.1%) | ask -> other 1, ask -> search 35, other -> search 1, search -> ask 36, search -> other 2 |
| `baseline`, replicate 2 vs 0 | 64/1830 (3.5%) | ask -> search 33, other -> search 1, search -> ask 30 |
| `baseline`, replicate 2 vs 1 | 76/1830 (4.2%) | ask -> search 39, other -> ask 2, other -> search 1, search -> ask 34 |
| `status`, replicate 1 vs 0 | 78/1830 (4.3%) | ask -> search 49, other -> ask 1, other -> search 1, search -> ask 27 |
| `status`, replicate 2 vs 0 | 100/1830 (5.5%) | ask -> other 1, ask -> search 56, other -> ask 1, other -> search 1, search -> ask 41 |
| `status`, replicate 2 vs 1 | 72/1830 (3.9%) | ask -> other 1, ask -> search 32, search -> ask 39 |
| `status_hint`, replicate 1 vs 0 | 61/1830 (3.3%) | ask -> search 27, other -> ask 1, other -> search 3, search -> ask 30 |
| `status_hint`, replicate 2 vs 0 | 54/1830 (3.0%) | ask -> search 25, other -> search 4, search -> ask 25 |
| `status_hint`, replicate 2 vs 1 | 58/1830 (3.2%) | ask -> search 31, search -> ask 27 |
| `status_no_applicable` vs `baseline`, replicate 0 | 127/1830 (6.9%) | ask -> other 2, ask -> search 96, other -> search 1, search -> ask 26, search -> other 2 |
| `status_hint_notool` vs `baseline`, replicate 0 | 177/1830 (9.7%) | ask -> other 1, ask -> search 27, other -> ask 1, search -> ask 147, search -> other 1 |
| `hint_only` vs `baseline`, replicate 0 | 297/1830 (16.2%) | ask -> search 6, other -> ask 1, search -> ask 288, search -> other 2 |
| `status` vs `baseline`, replicate 0 | 184/1830 (10.1%) | ask -> other 1, ask -> search 177, other -> search 1, search -> ask 4, search -> other 1 |
| `status_hint` vs `baseline`, replicate 0 | 281/1830 (15.4%) | ask -> other 1, ask -> search 6, other -> ask 1, search -> ask 270, search -> other 3 |
| `status_plain` vs `baseline`, replicate 0 | 150/1830 (8.2%) | ask -> search 128, other -> search 1, search -> ask 21 |

- **Run-to-run changes are small next to the effects.** Between replicates, 3.0% to 5.5% of choices changed. Between
  the main runs of `status_hint` and `baseline`, 15.4% changed, and 270 of those 281 changes went from
  searching to asking. `status` vs `baseline` was 10.1%, and 177 of its 184 changes went the other way.
- **The replicates agree with the main results.** On this quarter, stale calls were 36.7% to 37.7% with `baseline`,
  57.9% to 64.9% with `status` and 4.1% to 5.4% with `status_hint`. The order is the same in every replicate, and
  the ranges do not overlap. For any pair of replicates, `status_hint` is at least 31 points below `baseline`
  and `status` at least 20 points above it.
- **No clear sign of drift.** For `baseline` and `status_hint`, replicates 1 and 2 differ from each other about as
  much as each differs from replicate 0. For `status`, replicates 1 and 2 had more stale calls than the main run (64.9% and
  60.4%, against 57.9%). Replicate 0 also differs from them slightly more (78 and 100 choices) than they
  differ from each other (72). That could be drift or noise. It is small next to the effect of `status`. If it
  is drift, the later runs had more stale calls, so the main run would understate the harm from `status`,
  not overstate it.

#### Answers and replies, by version

"Other" means a search for another city, or no valid tool call. "Cut off and retried" counts replies that
reached the first 256-token limit and were sent again with a limit of 4,096 tokens. The last two columns
are means.

| Version | Answers | Searched the stay city | Asked | Other | Never finished | Cut off and retried | Prompt tokens per call | Output tokens per answer, with retries |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 7360 | 5733 | 1613 | 14 | 13 | 2115 | 1465 | 340 |
| `status` | 7360 | 6502 | 850 | 8 | 8 | 1564 | 1633 | 263 |
| `status_plain` | 7360 | 6225 | 1119 | 16 | 16 | 1795 | 1630 | 295 |
| `status_no_applicable` | 7360 | 5991 | 1351 | 18 | 18 | 2242 | 1569 | 346 |
| `hint_only` | 7360 | 4699 | 2649 | 12 | 12 | 2465 | 1501 | 366 |
| `status_hint` | 7360 | 4774 | 2568 | 18 | 14 | 3172 | 1665 | 431 |
| `status_hint_notool` | 7360 | 5390 | 1947 | 23 | 22 | 2534 | 1655 | 368 |

- **Replies that never finished** are rare: 8 to 22 per version (0.1% to 0.3%). They count as wrong, but not as
  stale calls or over-asking, as the phase 2 rule says.
- **Many replies needed a retry.** 21% to 43% were cut off at the first limit and sent again. The share was
  highest with `status_hint` (43%), which also wrote the most tokens per answer. No record was dropped because of
  the token budget.

## 9. What did not run, and what went wrong

- **The first timing conclusion was wrong.** Two steps, at 32 and 48 workers, ran at about 1.8 to 1.9
  attempts a second, which was read as a limit on the account. The steps planned for 96 workers were
  cancelled. A step at 64 workers then ran at 5.2 attempts a second, and a larger one at 6.5. The
  slow steps also included fact extraction, or hit slow periods at Sail. A few replies then took over 100
  seconds, and 10 and 30 attempts failed, but no final answer did. `wording_log.md` has the details.
- **A commit with a failing test.** One commit (`667ff51`) included a timing test that failed, because the
  offline mock finishes too quickly to measure. The script was right. The next commit fixed the test. No
  model call depended on it.
- **An offline run found a crash before any model call.** Unscored probes had no accepted
  answer, and the shared summary code cannot handle that. They now accept either action.
- **The extraction of 14 stories failed in the test, and was asked for again.** Facts are extracted one message at a
  time, with a second try if the first reply is invalid. In 14 of the 1,280 stories (1.1%), both replies for one
  message were invalid, so none of that story's probes could be answered. Both replies are saved, so a rerun
  would fail in the same way, and the failed answers stopped the test after the baseline step.
  - **Causes.** In 12 stories, the last reply gave a fact a null scope (`"scope": null`). The harness accepts a
    missing scope, but not a null one. In one story it was invalid JSON, and in one a fact had a missing or empty
    value. Treating a null scope as missing would have avoided 13 of the 14 failures: in each, at least one
    saved reply then passes.
  - **Where.** 13 of the 14 failed in the message about the stay. 9 are wedding stories, and 7 of those use one wording
    ("my old roommate is getting married"), out of the 32 stories with it. Leaving the failed stories out
    would have removed mostly that wording.
  - **What was done.** The rule was committed (`3e95053`) while the baseline step was still running, before any
    official result existed and before any answer or score was read. `scripts/retry_extraction.py` moved only the
    failed messages' 33 saved replies to a record. Nothing else in the cache changed. The same command was
    rerun, and each message worked on its next try (at most 10 were allowed). Every version uses the
    same facts. Every attempt counts toward the spending caps. `after_freeze_log.md` has the stories, the checks and
    one correction to its own first entry.
  - **The stay was shown** on all 58 probes of these stories.
  - **It had not happened before.** All 100 development stories were extracted, and no other saved
    run has this error, including Raj's two test runs.
- **The independent recount crashed at first.** `scripts/recount_trust_curve.py` read every saved row, including the
  58 that failed before the extractions were asked for again, and those have no answer. It now uses the latest
  row for each probe, as the report does, and stops if any of those failed (`35ae433`). It then matched all 1,021
  checks on the test and all 991 on development. It also caught four deliberate changes to the report. No
  result changed.
- **The figure was adjusted after the results were known.** The three lines end together for long stays, so
  one label now gives their range, and the margins are wider. All the numbers still come from `test_curve.csv`.
- **Everything planned ran.** The seven versions and the three replicate runs are complete. In the end, no planned
  answer is missing or failed. The fallback of dropping days 3 and 14 was not needed.

## 10. Design flaws

Flaws 1 to 14 were committed in `design_flaws_before_results.md` at 16:06 EST on the day of the test, before any
official run had finished. Flaws found later are marked as such.

1. **The labels are assumptions.** A real stay can end early or last longer. Medium stays are not scored for that
   reason, but the same doubt applies, less strongly, to the others.
2. **This is not the whole system.** With 32 records, the stay is meant to be shown every time. In
   phase 2, the stay often did not reach the reader. A version can look good here and still fail
   when retrieval or storage loses the stay.
3. **Synthetic, templated messages.** Each kind has five test wordings, and the filler, question wordings and
   restaurant setting are fixed. Results cover one model on one host. They may not carry over to real
   conversations, other tasks or other models.
4. **Versions ran one after another, over several hours.** If Sail's behaviour changed during that time,
   part of a difference could come from when a version ran. Replicates of three versions ran at the end.
   If they differ more from the main runs at the start than from each other, that would be a sign
   of drift (section 8).
5. **Parts are removed one at a time.** This is not a full factorial design, so it cannot show how
   parts work together. For example, the word "reliable" might matter only while C2's
   `"status": "applicable"` field is also shown.
6. **`hint_only` changes two things.** It drops the label, and it rewords the hint to point to the
   record's date. A difference from `status_hint` cannot show which one caused it.
7. **`status_no_applicable` removes a field C2 always adds.** It is a probe of what the reader uses, not a
   recommendation to remove the field.
8. **The p-values use less data than the differences.** McNemar uses day 21 only, as declared. The
   later days affect the differences and intervals, but not the p-values.
9. **Extraction ran once per story** and was shared by every version. This is fair to every version, but
   variation in extraction was not measured.
10. **The four ingredient versions ran once.** Replicate noise covers only baseline, `status` and `status_hint`, on a
    random quarter of the stories. That quarter was not balanced by kind (12 to 44 stories per kind,
    including follow-up stories), because the brief asked for a random quarter.
11. **Replies that never finish** count as wrong, but not as stale calls or over-asking. This
    slightly favours versions whose replies are cut off more often. The tables count these replies.
12. **Every question is about the same thing,** finding ramen nearby. A question that depends less on the
    city could lead to different answers.
13. **The stay message always comes first.** In a real history, other facts can come before it, and it can be
    changed, repeated or contradicted in more ways than the two follow-up types cover.
14. **Asking is counted as right whenever the stay is over,** whatever the reason. The agent may ask
    because it doubts the stay, or for another reason.
15. *(Found after the test started, before any answer was read.)* **In 14 stories (1.1%), one message's
    facts come from a later try.** Only valid replies are kept, so they may differ from what a first
    valid reply would have given. Every version used the same facts, and the stay was shown on all 58 of
    these stories' probes. Failures also depended on the wording (section 9).
16. *(Found after the results were known.)* **The scored probes cannot show every needless question.** They
    count over-asking only where the stay clearly still holds: long stays, and three days after a
    reconfirmation. The hint makes the agent ask much more where a stay's end is unclear. Examples are
    medium stays from day 21 on (30% of day-90 probes searched with `status_hint`, 59% with `baseline`) and 27 days after a
    reconfirmation (60% against 95%). Some of that asking may be useful and some needless. These stories cannot
    tell which.

## 11. How to reproduce

The first commands need no key. The checks marked "needs runs" use folders that git does not store.

```sh
python3 -m unittest discover -s tests
python3 scripts/freeze_trust_curve.py check                # code, versions, data, configs and subset

# The frozen data can be rebuilt. Both files must be the same as the committed ones.
python3 -m memory_canvas.freshness_suite trust-prepare --split test --per-kind 80 --followups 40 --output /tmp/test.jsonl
cmp /tmp/test.jsonl data/trust_curve/test.jsonl
python3 -m memory_canvas.freshness_suite trust-subset --data data/trust_curve/test.jsonl --seed 20261129 --output /tmp/subset.json
cmp /tmp/subset.json data/trust_curve/test_subset.json

# Needs runs: phase 2 still reproduces from its saved replies (sends nothing)
python3 scripts/replay_phase2.py --env-file .env --output results/trust_curve/phase2_replay.json
```

The rest needs an `.env` file with `CBT_BASE_URL` and `CBT_API_KEY` for Sail. It makes paid calls (section 12).

```sh
# Development data and the timing steps. The timing steps must be run one at a time.
python3 -m memory_canvas.freshness_suite trust-prepare --split development --per-kind 5 --followups 5 \
    --output data/trust_curve/development.jsonl
python3 scripts/warm_cache.py --config configs/trust_curve/status_plain.toml --env-file .env \
    --data data/trust_curve/development.jsonl --cache runs/trust_curve/cache-development.sqlite \
    --work-dir runs/trust_curve/development-r1/scale/status_plain --shards 100 --workers 64
#   ... one step per version, then baseline_x3.toml into scale/baseline_x3_64workers (see wording_log.md)
WORKERS=64 SHARDS=100 bash scripts/run_trust_curve.sh development r1
python3 scripts/trust_curve_size.py --root runs/trust_curve/development-r1 \
    --throughput-steps status_plain,baseline_x3_64workers --output results/trust_curve/sizing.json

# The test. It refuses to start if anything differs from frozen.json, and stops at a spending cap.
# If it stops because extraction replies were invalid, ask for them again and rerun the same command.
# It worked on the first rerun here.
WORKERS=64 SHARDS=640 bash scripts/run_trust_curve.sh test r1
python3 scripts/retry_extraction.py --config configs/trust_curve/baseline.toml \
    --data data/trust_curve/test.jsonl --cache runs/trust_curve/cache-test.sqlite \
    --run-dir runs/trust_curve/test-r1/baseline \
    --record runs/trust_curve/test-r1/extraction_retries.jsonl --env-file .env   # only if it stopped
WORKERS=64 SHARDS=640 bash scripts/run_trust_curve.sh test r1                    # then resume
python3 scripts/trust_curve_figure.py --curve results/trust_curve/test_curve.csv --output results/trust_curve/trust_curve
python3 scripts/trust_curve_tables.py results/trust_curve/test_summary.json
python3 scripts/recount_trust_curve.py                     # needs runs: recounts from the raw answers
python3 scripts/trust_curve_usage.py --json results/trust_curve/usage.json
```

The test's reports were copied unchanged from `runs/trust_curve/test-r1/report/`. Rerunning a command
resumes it. Model replies vary, so a fresh run can differ slightly from these results.

## 12. Calls and cost

| Stage | Calls | Input tokens | Output tokens | Estimated cost |
| --- | --- | --- | --- | --- |
| Development, including the timing steps | 6,876 | 10,083,411 | 1,990,040 | $1.81 |
| Test | 89,904 | 135,940,402 | 25,375,084 | $23.83 |
| **Total** | **96,780** | **146,023,813** | **27,365,124** | **$25.64** |

- **Both spending caps held:** 96,780 of 150,000 calls, and an estimated $25.64 of $30. `trust_curve_usage.py` counts
  every attempt in every run folder, including retries, failed requests and the extractions asked for again.
  It prices the provider's token counts at Sail's list prices for the asap tier: $0.11 per million input tokens
  and $0.35 per million output tokens, from its catalog on 29 November. This is an estimate, not a bill.
- **The test used slightly less than estimated.** The estimate (section 2) was 94,837 calls, $25.09 and 4.9 hours.
  The test used 89,904 calls and $23.83, and took 4.0 hours, from 16:04 to 20:06 EST. That includes the stop and
  the rerun for failed extractions.
- **Speed varied from step to step,** from 4.3 to 9.0 attempts a second at 64 workers, leaving out the short
  rerun.
- **The test ran on this Mac** with 64 workers. The phase 2 replay made no calls.

## 13. Waiting for review, and what to tell the team

No person has reviewed phase 3 yet.

**For Sanath to review**

1. **The labels** in section 1 and the fifteen stories in `sample_stories.md`. Every scored result depends on
   them, above all on "three weeks after a days-long stay, it is over".
2. **The wording log**, including the wrong timing conclusion and the choice of N = 80, and
   **`after_freeze_log.md`**, above all the rule for asking again after invalid extraction replies.
3. **The versions**, above all the rewording in `hint_only`.
4. **The updated `results/freshness/poster_summary.md`**, before it goes into Shantanu's draft.
5. **From phase 1:** the `your_verdict` column in `results/cbt/hand_check.csv` is still empty (0 of 40 rows).
6. **From phase 2:** its error labels and ten sample stories, listed in section 10 of
   `results/freshness/RESULTS.md`.

**To tell Raj**

1. **The hint works when the reader sees the memory.** Asking it to question memories with no end date cut stale
   calls from 34.1% to 4.5%, or to 2.3% without the time label, and no rise in over-asking was detected. The wording is
   in section 1. If the team adopts it, the instruction to use `clarify_location` should stay: it accounts for
   a bit less than half of the effect.
2. **Do not add a time label on its own.** It raised stale calls to 59.5%. Removing "and is reliable" or C2's
   `"status": "applicable"` field undid only part of that.
3. **This does not fix the pipeline.** These runs always showed the stay. In phase 2, 108 of 117 errors in
   his two test setups happened before the reader saw the memory it needed.
4. **One extraction failure can stop a run.** In phase 3's test, 14 of 1,280 stories failed, mostly because the model
   gave a fact a null scope. `parse_facts` in `memory_canvas/extract.py` accepts a missing scope, but not a null one.
   The invalid replies are then saved in the cache, including the one from the second try he added. So
   rerunning with the same cache fails in the same way. `scripts/retry_extraction.py` removes such replies
   safely. His two saved test runs did not have this error. Treating a null scope as missing would have
   avoided 13 of the 14 failures (checked on the saved replies). But this is shared code, and changing it changes
   the code fingerprint of every later run. The team should decide, and not in the middle of a run.

**To tell Shantanu**

1. **`results/freshness/poster_summary.md` now covers phases 1 to 3,** with one table, five takeaways and a figure
   for the poster: `results/trust_curve/trust_curve.png` (and `.pdf`). Please wait for Sanath's
   review before using them. Nothing has been reviewed by a person yet.
2. **If the poster quotes the hint's effect,** say that it was measured where the stay was always shown, and
   on synthetic stories with assumed labels. Phase 2's and phase 3's rates should not be compared directly.
3. **The null-scope check is in the original harness** (commit `2baeec0`). See item 4 for Raj.
