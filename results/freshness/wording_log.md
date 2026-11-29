# Wording log (development data only)

The test stories are not run until the wording below is frozen.

## Rules written before the first development run

- **Rounds.** Round 1 is the first wording. There are at most three rounds in total.
- **When wording changes.** A variant's wording is revised only if it changes nothing: on my
  12 development timelines (24 tool-choice probes in two conditions), it changes no more
  choices from baseline than baseline's own replicates change from each other. Wording is not
  revised to improve a score. After round 3 a variant goes to test as it is.
- **If the stay is often not shown.** Step 1 found that Raj's top-8 retrieval often hides the
  city, and a reader change cannot fix that. If my development stay record is shown on fewer than
  11 of the 12 `later` probes in full-archive C2, I add a supplementary condition: the same
  C2 with `top_k = 32` (memory budget unchanged). All three variants run on it, on development and
  test. The two conditions in the brief and its primary comparison stay as declared: `status_hint`
  against `baseline` on matched-pair accuracy in full-archive C2.
- **Host.** All runs use GLM 5.3 Flash on Sail Research, because there was no Fireworks key
  (Sanath chose Sail). Reasoning is left at the provider default. That setting was chosen
  by reply length only (`reasoning_calibration.json`).

## Added after two unfinished attempts at round 1, before the official one

- **Replies that never finish.** Raj's limits are kept: 256 output tokens, then one retry at
  4,096. If the retry is also cut off, no tool call was made. The probe is scored as wrong, not
  as a stale call or as asking. It stays in the data, and each report counts these replies per variant
  (`replies_never_completed`). Raj's code records such a reply as an error, and his report
  needs every probe to finish. All 3,500 of his test probes did. Any other failure still stops
  my report.
- **Why this came up.** Attempt 1 finished the open-ended model runs, but its report stopped on
  a bug that is now fixed: the dataset check did not allow for `--selection`. Attempt 2 stopped
  because one `status` reply on Raj's `overlapping-01` story (`after` probe, full archive) was
  still cut off at 4,096 tokens. It was still reasoning, not repeating itself.
- **What had been seen.** When the rule was added, I had read attempt 1's open-ended results and
  one cut-off reply. I had not read any scores on Raj's development stories. The two rules
  above were already fixed. The official round 1 replays saved replies, so
  identical requests are not sent again.
- **Host difference.** 107 of the 943 development replies saved at that point (11.3%) stopped
  at a token limit, against 105 of 2,364 (4.4%) of Raj's saved test replies. These counts include
  first replies that were then retried, for both reading and extraction.

## Round 1

Both sentences are added after Raj's unchanged `ACTION_PROMPT`.

- `status`: "Each memory record has a time_status that is computed from its dates and the
  question date and is reliable."
- `status_hint`: the `status` sentence, then "If a record has no stated end date, consider
  whether that kind of situation usually still holds after that long, and use
  clarify_location if it likely does not."

### Result of round 1 (official run)

Reports: `development_r1_open_ended_*`, `development_r1_top32_*` and `development_r1_retention_*`.

- **Did the stay reach the reader?** At the `later` probe it was shown on 10 of 12 timelines
  in full-archive C2. That is below 11, so the top-32 condition was added. With the top 32 it was
  shown on all 12. In the 2,400-byte store it was shown on 6 of 12, because stays with no end date
  are evicted.
- **Did the variants change choices?** My rule compares them with how much baseline changes
  between its own three replicates. The largest difference was 2 of 48 choices.

  | Variant | Full-archive C2 | 2,400 bytes | Total of 48 | Directions |
  |---|---|---|---|---|
  | `status` | 4 | 0 | 4 | 4 ask to search |
  | `status_hint` | 2 | 3 | 5 | 5 search to ask |

- **Decision.** Both variants changed more choices than the noise, so neither is reworded. The round 1
  wording is final, and rounds 2 and 3 were not used.
- **Recorded, but not a reason to reword.** Every `status` change was from asking to
  searching. Its stale calls rose from 2 to 6 of 6 in full-archive C2, and from 2 to 5 of 6
  with the top 32. `status_hint` had none in any condition. Rewording to improve a score is
  not allowed by the rules above.
- **Host check on Raj's 20 development timelines.** Baseline against his archived Fireworks
  report: full timelines 9/20 and 9/20 (full archive), 15/20 and 14/20 (2,400 bytes). Stale
  calls were 7/24 and 6/24, then 1/24 and 4/24. On these dated trips, each variant changed at
  most 2 of 60 choices per condition. `status` had one reply that never finished (it counts as
  wrong).
