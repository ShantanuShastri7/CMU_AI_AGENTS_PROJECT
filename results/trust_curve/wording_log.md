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
