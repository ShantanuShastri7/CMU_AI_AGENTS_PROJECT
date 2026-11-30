Hi Raj and Shantanu,

I tested fixes for the two problems we found earlier. Extraction split trips into several records, and for most
questions the top 8 was close to alphabetical. **This is a draft that nobody has reviewed, so please check with me
before using any of it.** Both fixes are options that are off by default.

**The test.** 300 new timelines, using Raj's generator, ten scenarios and wording. They have new cities and
pet names, and hashed ids, because Raj's ids name the scenario and the reader can see them. The model was GLM
5.3 Flash on Sail, with my phase 2 settings (except a longer timeout). The code, stories and tests were frozen
before the test ran.

**What worked**
- **Both fixes together** raised full-timeline success from 39.7% to 75.3% on full-archive C2 (+35.7 points, 95%
  CI 26.3 to 43.7).
- **E1** adds one sentence to the extraction prompt, asking for one fact per trip, with its place and dates. It
  stored 209 of 210 trips as one dated record, up from 65.
- **R1** pins up to 4 records whose dates cover the question date, and breaks ties newest first. With E1, the
  trip's city was shown on 97.6% of the probes that needed it, up from 29.5%.
- **At 2,400 bytes with `C2_pending_active`, E1 alone** raised full timelines from 47.0% to 71.0%. R1 was not tested there.
- **In the full archive, neither fix did much alone,** and the LLM planner (R2) made no detectable
  difference. Its terms were already used for ranking, but they replace the question instead of adding to it.

**What broke. Please don't turn these on as they are.**
1. **Plans that change.** When a trip was cancelled or became uncertain, during-trip accuracy fell from 53 to 2
   of 60 with both fixes. Stale calls during cancelled trips rose from 3 to 29 of 30. With E1, the old dated record was
   still in force in 59 of those 60 timelines. In the two cancelled-trip errors that Claude read, the extractor had
   saved the cancellation under a different key. C2 only replaces records under the same key, so the old dates stay. For uncertain plans, the update
   was usually shown, but the reader still searched the original city. The action prompt says a dated trip "supports the city
   during its validity window". That may be part of it, but I didn't test it. E1 alone has the same problem at
   2,400 bytes: those two scenarios went from 53 to 1 of 60, and changed-city trips from 30 to 13 of 30.
2. **Questions about past dates.** Accuracy on "Which city was I staying in as of [date]?" fell from 59.7%
   to 24.0% in the full archive. The right city was shown on 72 of 300 questions, down from 185. One likely
   reason, which I didn't test: R1 pins by the question date, not the date being asked about, and its newest-first
   ties favour newer messages. At 2,400 bytes, E1 alone raised this recall from 24.7% to 77.7%.

**Showing 32 keys instead of 8 (K32) did better here:** 80.7% of full timelines and 98.0% on the past-date questions, for
82% more reader input tokens per probe. I didn't formally compare it with the fixes. It also got most uncertain plans
wrong (1 of 30 right). These timelines have only 6 or 7 messages, so 32 keys can show almost everything. Long histories
may be different.

**Ideas I haven't tested**
- **Extraction:** save cancellations and changes under the same key as the original trip, so C2 replaces it.
- **Retrieval:** for questions about a past date, pin by that date.
- **Action prompt:** tell the reader what to do when a newer record says a dated plan changed or became uncertain.
- **Checks:** look at each scenario separately. The overall stale-call test found nothing (9.4% vs 7.2%), because the
  other stale calls fell from 23 to 5.

**Nothing you had has changed.** Raj's two splits come out byte for byte the same, and his three saved test runs
still replay exactly (3,500 rows). My earlier test runs do too. The new options are `retrieval = "pinned"`,
`extraction_prompt = "dated_stay"`, `planner_fallback` and `keep_unfinished_text`. Everything is on
`sanath/confirm-before-trust`. Start with `results/pipeline_fix/RESULTS.md`. Section 7 covers what broke, but
it's exploratory, because the breakdown by scenario was only made after the results were known.
