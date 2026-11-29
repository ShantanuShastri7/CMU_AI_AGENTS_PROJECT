# Poster summary: does showing the reader how fresh a memory is help?

Sanath's part of the project, phases 1 and 2. The phases used different models, tasks and memory
systems, so their numbers should not be compared with each other.

| Setting | Version | Measure | Baseline | Version | Difference, points (95% CI) | Holm p |
|---|---|---|---|---|---|---|
| **Phase 1:** LongMemEval facts that changed later (32 facts) | `confirm`: memory ages, plus text tags to doubt or ask | Stale answers (lower is better) | 15/32 (46.9%) | 23/32 (71.9%) | +25.0 (+9.4 to +40.6) | 0.070 |
| **Phase 2, declared primary:** new trip stories with no end date, full-archive C2 | `status_hint`: a computed time status, plus a hint to ask when a memory with no end date has probably ended | Matched pairs both right (higher is better) | 3/10 | 3/10 | 0 (0 to 0) | 1.000 |
| Phase 2, full-archive C2 | `status`: the time status only | Stale calls (lower is better) | 8/20 | 18/20 | +50 (+30 to +70) | **0.031** |
| Phase 2, full-archive C2 | `status_hint` | Stale calls | 8/20 | 4/20 | −20 (−40 to 0) | 1.000 |
| Phase 2, 2,400-byte store | `status_hint` | Stale calls | 10/20 | 2/20 | −40 (−60 to −20) | 0.117 |
| Phase 2, supplementary: up to 32 records shown instead of 8 | `status_hint` | Stale calls | 10/20 | 3/20 | −35 (−55 to −15) | 0.125 |

A *stale call* searches for restaurants in a city the user has left. In a *matched pair*, one user is in a
city "this week for a conference" and the other has just moved there for a job. Three weeks later, the agent
should ask the first user where they are and search the city for the second. Holm p-values correct for 12
comparisons in phase 1, 16 in the two main phase 2 conditions together and 8 in the 32-record condition. In
phase 2, the model was GLM 5.3 Flash on Sail Research, and each version's first run was used.

## Takeaways

1. **Fix what reaches the reader first.** In two of Raj's test setups, 108 of 117 errors (92%) happened
   before the reader saw the memory it needed. In his 2,400-byte store, the agent got 21 of 22
   during-trip questions right when the trip was saved as one dated memory, and 6 of 48 when it was split up.
2. **A time status alone made the reader worse.** With `status`, stale calls in full-archive C2 rose
   from 8 to 18 of 20 (Holm p = 0.031). It was the only result in phase 2 to pass the correction.
3. **Adding a hint to question memories with no end date looks promising, but is not proven.** Stale
   calls fell from 8 to 4, from 10 to 2 and from 10 to 3 of 20 in three settings, with at most one extra
   unnecessary question in each. None passes the Holm correction, and the declared primary test found no
   difference (3 of 10 pairs for both).
4. **Let the agent ask with a tool, not a text tag.** In phase 1, the reader used none of its doubt or ask
   tags in 648 `confirm` replies. In phase 2, asking was a tool, and the unchanged baseline used it on 18 of 80
   action probes in full-archive C2. The phases differ in other ways, so this contrast does not prove why.

Sources: `results/cbt/RESULTS.md` (phase 1) and `results/freshness/RESULTS.md` (phase 2). Takeaway 1
uses Raj's saved test runs, analysed in section 1 of the phase 2 results.
