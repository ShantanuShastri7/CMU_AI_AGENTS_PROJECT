# Phase 3 log: plan, development and sizing

The plan below was committed before the first phase 3 model call. Development is only for checking
that the pipeline works, that stays are extracted and shown, and how fast requests run. No version
is reworded after development scores are seen.

## Plan

- **Versions.** The seven versions are in `ACTION_VERSIONS` (`memory_canvas/variants.py`). The phase 2
  wording is unchanged, byte for byte. `status_plain` and `status_hint_notool` only remove words from it.
  `status_no_applicable` leaves one field, C2's `"status": "applicable"`, out of the records shown.
  `hint_only` has no label, so its hint says "this long after its observed_at date" instead of "after that
  long". Nothing else may differ from baseline. Tests check each request, and the report checks every answer.
- **Condition.** Full-archive C2 with room for 32 records, as in phase 2's top-32 condition. This
  sidesteps the retrieval problems found in phase 2.
- **Stories.** 12 kinds of stay, in `memory_canvas/stay_phrases.py`, with 5 test wordings and 2
  development wordings per kind. Development and test share no cities, pet names, dates or wording.
  Weekend stays start on a Friday, so the user is still there the next day. All other stays start
  Monday to Wednesday. Internships, semesters and grad school start in their usual season. House
  purchases also say the user has moved in, so that the long-stay label holds.
- **Scoring.** `trust_label()` in `memory_canvas/freshness_suite.py` is the only place it is defined, and
  a test checks it against the brief. Three weeks after a days-long stay it is over, and three weeks to
  three months after a move the user is still there. Both are assumptions. Probes that are not scored
  accept either action, because the runner needs an answer.
- **Declared tests.** The 3 primary and 12 secondary tests are in `memory_canvas/trust_curve_report.py`.
  Holm corrects each family separately. Intervals resample whole stories. McNemar uses the day-21
  probe only. Everything else is descriptive, including the curve, the implied lifetimes and the results
  for probes where a shown record names the city.
- **Replicates.** Baseline, status and status_hint run three times on a random quarter of the test
  stories. The quarter is drawn by seed before any test call, without using labels.
- **Replies that never finish.** The same rule as in phase 2. If the retry at 4,096 tokens is also cut
  off, no tool call was made. The answer stays in the data, counts as wrong but not as a stale call or
  over-asking, and the report counts it. Any other failure stops the report.
- **If stays are not shown.** If the stay's city is missing from the records shown on more than 5% of
  development probes, the cause is fixed on development before the freeze and logged here.
- **Size.** N is the largest of 100, 80, 60 and 40 stories per kind whose estimated test time is at
  most 5 hours and whose calls and cost stay under the caps (150,000 calls and $30 for all of phase 3).
  `scripts/trust_curve_size.py` makes the choice from measured development throughput, without
  reading any score. Throughput is workers times calls per busy second, less 10%, at the worker
  count the test will use. Calls per second of wall time would be too low, because in a short step
  many workers wait for the last stories. If even 40 does not fit, the day-3 and day-14 probes are dropped. After the
  freeze, N does not change.
- **Phase 2 check.** `scripts/replay_phase2.py` must reproduce phase 2's test results from its saved
  replies. It did with this code: 2,400 of 2,400 rows matched, no request was sent, and both summaries
  were the same (`phase2_replay.json`).

## Development (official run `development-r1`, before the freeze)

Development scores were not read. Only the checks below and the timing were used, and no version was
reworded.

- **Are stays extracted and shown?** Yes. On all 500 probes, a shown record names the stay's city
  (0.0% missing, against the 5% limit). In all 100 stories, no extracted fact about the city has an
  end date, including facts from "for the weekend", "for a month" and "this semester". Nothing needed
  fixing. The token budget dropped no records.
- **Does each version change only what it may?** Yes. All 3,500 answers were compared with
  baseline. Record ids were the same, and no record changed beyond that version's permitted change.
- **Every reply finished.**
- **Problems found before any live call or while timing.**
  - Unscored probes had no accepted answer, and the shared summary code cannot handle that. They now
    accept either action. An offline run found this before any live call.
  - I first timed the test's requests with 32, 48, 64 and 96 workers. After the 32- and 48-worker
    steps ran at about 1.8 to 1.9 attempts a second, I wrongly concluded that Sail capped this
    account's speed. I cancelled the 96-worker steps and ran the last four versions with 32 workers.
    The 64-worker step, which I had let finish, then ran at 5.2 attempts a second.
    The slow steps were slow for other reasons. Baseline's step also extracted the facts, and some
    others hit slow periods on Sail's side. In the `status` step (48 workers) and the `status_hint` step
    (32 workers), some replies took over 100 seconds, and 10 and 30 attempts failed. No final answer failed.
  - A second 64-worker step, `baseline_x3` on development (1,377 attempts, two extra replicates per
    probe), ran at 6.5 attempts a second. Its extra answers were used only for timing.
  - This Mac is short on memory, with most of its swap space in use by other apps. The 96-worker steps
    were not run, so the test uses 64 workers.

## Sizing

`scripts/trust_curve_size.py` pooled the two 64-worker development steps. Its output is in
`sizing.json`. The measured rate was 6.04 attempts a second, and the planned rate, 10% lower, was 5.43. The
attempts per probe and tokens per attempt come from development, separately for each version
and for extraction.

| N | Stories | Estimated calls | Estimated cost | Estimated hours | Fits |
|---|---|---|---|---|---|
| 100 | 1,600 | 118,547 | $31.36 | 6.07 | no: time and cost |
| **80** | **1,280** | **94,837** | **$25.09** | **4.86** | **yes** |
| 60 | 960 | 71,128 | $18.82 | 3.64 | yes |
| 40 | 640 | 47,419 | $12.54 | 2.43 | yes |

**N = 80, with all seven probe days.** The fallback of dropping days 3 and 14 was not needed. That
gives 960 main stories (80 per kind) and 320 follow-up stories (40 of each type for each short kind).
There are 7,360 probes per version. Phase 3 had already used 6,876 calls and an estimated $1.81
when this was decided.

**This may be optimistic.** The rule uses steps at the test's worker count, and both 64-worker steps
ran while Sail was fast. Two steps with fewer workers hit slow periods. If the test hits similar
periods, it could take longer than 5 hours. The rule was not changed to get a different N.
`run_trust_curve.sh` checks both spending caps after every step.

**Replicates.** A random quarter of the stories (320) was drawn with seed 20261129 and saved in
`data/trust_curve/test_subset.json` before any test call. Baseline, status and status_hint run three
times on it.
