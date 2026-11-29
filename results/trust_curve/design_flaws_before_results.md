# Phase 3 design flaws, written before any test result was seen

Committed while the test was still sending its first requests, so that this list could not be
shaped by the results. `RESULTS.md` repeats it, and marks anything found later.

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
   of drift (the replicate noise section of `RESULTS.md`).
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
12. **The word "asks" is the same in every probe.** Every question is about finding ramen nearby. A
    question that depends less on the city could lead to different answers.
13. **The stay message always comes first.** In a real history, other facts can come before it, and it can be
    changed, repeated or contradicted in more ways than the two follow-up types cover.
14. **Asking is counted as right whenever the stay is over,** whatever the reason. The agent may ask
    because it doubts the stay, or for another reason.
