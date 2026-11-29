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
