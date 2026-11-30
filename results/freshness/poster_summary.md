# Poster summary: when should an agent stop trusting an old memory?

Sanath's part of the project, phases 1 to 3. **No person has reviewed the phase 2 and 3 results yet.** The
phases used different stories and setups, and phase 1 also used a different model. Do not compare rates
across phases.

| Phase and setting | Version | Measure | Baseline | Version | Difference, points (95% CI) | Holm p |
|---|---|---|---|---|---|---|
| **1:** LongMemEval facts that changed later (32 facts) | `confirm`: memory ages, plus text tags to doubt or ask | Stale answers (lower is better) | 15/32 (46.9%) | 23/32 (71.9%) | +25.0 (+9.4 to +40.6) | 0.070 |
| **2, declared primary:** trip stories with no end date, full-archive C2 | `status_hint` | Matched pairs both right (higher is better) | 3/10 | 3/10 | 0 (0 to 0) | 1.000 |
| **2:** full-archive C2 | `status` | Stale calls (lower is better) | 8/20 | 18/20 | +50 (+30 to +70) | **0.031** |
| **2:** up to 32 records shown | `status_hint` | Stale calls | 10/20 | 3/20 | −35 (−55 to −15) | 0.125 |
| **3, declared primary:** up to 32 records shown, and the stay shown every time | `status_hint` | Stale calls | 437/1,280 (34.1%) | 58/1,280 (4.5%) | −29.6 (−33.2 to −26.1) | **< 0.001** |
| **3, declared primary:** same setting | `status_hint` | Over-asking (lower is better) | 9/1,120 (0.8%) | 16/1,120 (1.4%) | +0.6 (−0.7 to +1.8) | 0.727 |
| **3, declared primary:** same setting | `status` | Stale calls | 437/1,280 (34.1%) | 762/1,280 (59.5%) | +25.4 (+22.2 to +28.6) | **< 0.001** |
| **3, secondary:** same setting | `hint_only` | Stale calls | 437/1,280 (34.1%) | 29/1,280 (2.3%) | −31.9 (−35.6 to −28.4) | **< 0.001** |

- **The versions.** `status` adds a time label worked out from each memory's dates (such as "no end date
  stated, recorded 21 days ago") and calls it reliable. `status_hint` also adds a **hint**: if a memory has no end
  date, consider whether that kind of situation usually still holds, and ask the user if it likely does not.
  `hint_only` is the hint without the label. It points to the date the memory was recorded instead.
- **The measures.** A **stale call** searches for restaurants in a city the user has left. **Over-asking** is
  asking where the user is while the stay still holds. In a **matched pair**, one user is in a city "this week
  for a conference" and the other has just moved there for a job. Three weeks later, the agent should ask the
  first user and search the city for the second.
- **The p-values** are Holm-corrected for 12 comparisons in phase 1, 16 in phase 2's two main conditions together, 8 in
  its 32-record condition, and, separately, 3 primary and 12 secondary comparisons in phase 3. In phase 3, the
  p-values use the day-21 probes only, and the differences use every scored day. Phase 2's numbers are from each
  version's first run. Phases 2 and 3 use GLM 5.3 Flash on Sail Research.
- **Not in the table:** in phase 2's other settings, `status_hint` cut stale calls from 8 to 4 of 20 (full-archive
  C2, Holm p = 1.000) and from 10 to 2 of 20 (2,400-byte store, Holm p = 0.117).

![How often the agent searches the stay's city, by days since the user mentioned it, for short, medium and long stays](../trust_curve/trust_curve.png)

*Phase 3: how often the agent still searches the city, by days since the user mentioned the stay. The strip
above each panel gives the right answer. Bands are 95% bootstrap intervals. Each line is one run of that
version, and the curves are descriptive. Files: `results/trust_curve/trust_curve.png`, `.pdf` and
`test_curve.csv`.*

## Takeaways

1. **Fix what reaches the reader first.** In two of Raj's test setups, 108 of 117 errors (92%) happened
   before the reader saw the memory it needed. Phase 3 showed the stay every time, so its results are about the
   reader, not the whole system.
2. **A time label on its own makes the reader trust old memories more.** In phase 3, stale calls rose from
   34.1% to 59.5%. Dropping "and is reliable" or C2's `"status": "applicable"` field brought them down to 49.2% and 41.2%,
   both still above baseline. Phase 2 found the same direction on a much smaller test: 8 to 18 of 20.
3. **When the memory is shown, a one-sentence hint to question memories with no end date works.** In phase 3, stale
   calls fell from 34.1% to 4.5%, and no rise in over-asking was detected (0.8% to 1.4%, with up to 1.8 points
   more not ruled out). The label was not needed: with the hint alone, stale calls were 2.3%.
4. **With the hint, trust ends at about the time each kind of stay usually would.** This is the first probed day on
   which fewer than half of `status_hint` probes still searched the city: day 3 for family weekends, weddings and
   workshops, day 7 for conferences, day 45 for a month of house-sitting, and day 90 for a summer internship.
   Semesters and long stays stayed above half on day 90. The baseline still searched the city on
   31% of short-stay probes on day 90. This is descriptive, and the hint also makes the agent ask more where
   the stories cannot show whether asking is right. 27 days after a user said they were still there, it searched
   on 60% of probes, against 95% for the baseline.
5. **Give the agent a way to ask, and tell it to use it.** In phase 1, where asking meant writing a text tag, the
   reader used its doubt and ask tags in 0 of 648 `confirm` replies. In phase 3, where asking was a
   tool, leaving the tool out of the hint raised stale calls from 4.5% to 17.6%. The phases also
   differ in other ways, so comparing them does not prove that using a tool is the reason.

Sources: `results/cbt/RESULTS.md` (phase 1), `results/freshness/RESULTS.md` (phase 2) and
`results/trust_curve/RESULTS.md` (phase 3). The 108 of 117 comes from Raj's saved test runs, analysed
in section 1 of the phase 2 results.
