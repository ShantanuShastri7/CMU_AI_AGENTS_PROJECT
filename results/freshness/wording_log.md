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

## Round 1

Both sentences are added after Raj's unchanged `ACTION_PROMPT`.

- `status`: "Each memory record has a time_status that is computed from its dates and the
  question date and is reliable."
- `status_hint`: the `status` sentence, then "If a record has no stated end date, consider
  whether that kind of situation usually still holds after that long, and use
  clarify_location if it likely does not."
