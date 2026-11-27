# Reviewing the silent-expiration CSV (STOP 1)

`review_proposed.csv` has one row per answerable LongMemEval-S knowledge-update question (72).
Kimi-K3.1-Pro proposed the old value from the earliest evidence session. Only rows you mark
`keep = yes` enter the frozen set; the build refuses to run while any row has an empty `keep`.

For each row, read `question`, `old_value_excerpt`, `proposed_old_value` and `gold_new_value`:

| Column | What to put there |
|---|---|
| `keep` | `yes` or `no` (required on every row) |
| `corrected_old_aliases` | Leave empty to accept `proposed_old_value` + `proposed_old_aliases`. Otherwise the full replacement list, separated by ` \| ` |
| `corrected_new_aliases` | Leave empty to accept `proposed_new_aliases`. Otherwise the full replacement list |
| `reviewer_note` | Optional |

Drop a row (`keep = no`) when:

- the old value is wrong or the earlier session states no different earlier value;
- `flags` contains `update_after_question_date` (the update is hidden even in the `stated` arm);
- `new_value_in_remaining_session = yes` and the hit in `new_value_hits` really states the new
  value (then `hidden` is not hidden). A hit on an unrelated use of the same words is fine;
- the question cannot be answered by one short value (aliases cannot score it).

Alias tips: matching is whole-token after lower-casing and dropping punctuation and articles, so
`27:12` matches "27:12" but `3` does not match "13". Add digit and word forms where a reader might
use either ("3 | three"). Keep aliases specific enough that they do not appear in an answer
about the new value.

Save the edited file as `review.csv` in this folder (keep `review_proposed.csv` unchanged).
