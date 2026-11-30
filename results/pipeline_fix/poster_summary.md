# Poster summary: does fixing what reaches the reader raise accuracy?

Phase 4 of Sanath's part of the project. **No person has reviewed these results yet.** 300 new trip
timelines (Raj's ten scenarios, 30 each, with new cities and ids) were run in nine setups on GLM 5.3 Flash on
Sail Research. The test was frozen before it ran. Do not compare these rates with phases 1 to 3, which used
other stories.

| Store | Setup | Full timeline right (of 300) | During-trip probe right (of 300) | Stale calls (of 360) | Historical recall right (of 300) | Reader input tokens per probe |
|---|---|---|---|---|---|---|
| Full archive | R0+E0: current system | 119 (39.7%) | 139 (46.3%) | 26 (7.2%) | 179 (59.7%) | 1,310 |
| Full archive | R1+E0: pin dated records, ties newest first | 138 (46.0%) | 169 (56.3%) | 34 (9.4%) | 157 (52.3%) | 1,266 |
| Full archive | R2+E0: planner writes the search terms | 119 (39.7%) | 143 (47.7%) | 33 (9.2%) | 146 (48.7%) | 1,282 |
| Full archive | K32+E0: show up to 32 keys instead of 8 | 242 (80.7%) | 256 (85.3%) | 25 (6.9%) | 294 (98.0%) | 2,380 |
| Full archive | R0+E1: one dated fact per trip | 123 (41.0%) | 126 (42.0%) | 10 (2.8%) | 97 (32.3%) | 1,212 |
| Full archive | **R1+E1: both fixes** | **226 (75.3%)** | **233 (77.7%)** | 34 (9.4%) | **72 (24.0%)** | 1,249 |
| Full archive | R2+E1: planner and one dated fact | 124 (41.3%) | 127 (42.3%) | 12 (3.3%) | 104 (34.7%) | 1,203 |
| 2,400 bytes | R0+E0: current system | 141 (47.0%) | 172 (57.3%) | 24 (6.7%) | 74 (24.7%) | 1,070 |
| 2,400 bytes | R0+E1: one dated fact per trip | 213 (71.0%) | 219 (73.0%) | 37 (10.3%) | 233 (77.7%) | 1,020 |

- **The setups.** R and E are the retrieval and extraction levels. **R1** shows records first if their dates
  cover the question date (at most 4), and breaks ranking ties newest first. **E1** adds one sentence to the
  extraction prompt, asking for one record per trip with the place and its dates. The 2,400-byte store uses
  `C2_pending_active`, and the full archive uses C2.
- **The measures.** **Full timeline:** the agent acts correctly before, during and after the trip. **Stale call:** it
  searches a city the user has left or is no longer going to. **Historical recall:** it answers where the user
  was staying on a past date. Recalling the dog's name was right every time in the full archive, and 264 and 267
  of 300 times at 2,400 bytes. Reader tokens include retries, but not planner calls (1.28 per probe for R2).

![Full-timeline success and during-trip accuracy for each of the nine setups, with 95% intervals](accuracy_by_config.png)

![Number of errors by cause, before and after both fixes](error_causes.png)

*Top: accuracy by setup, with 95% bootstrap intervals over timelines. Bottom: why errors happened on the full
archive, before and after the fixes. Both figures are also PDFs, and the CSV files with the same names have
their numbers.*

## Takeaways

1. **Fixing extraction and retrieval together nearly doubled full-timeline success.** It rose from 39.7% to 75.3%
   (+35.7 points, 95% interval 26.3 to 43.7, Holm p < 0.001). With the fixes, 209 of 210 trips were stored as one
   dated record (65 before), and the trip's city was shown on 97.6% of the during-trip probes that needed it (29.5%
   before). In the full archive, neither fix did much alone. In the 2,400-byte store, E1 alone raised full timelines
   from 47.0% to 71.0% (+24.0 points, 15.0 to 32.3, Holm p < 0.001).
2. **But the fixes trade one kind of error for another.** Historical recall fell from 59.7% to 24.0% (−35.7
   points, −42.7 to −28.0, Holm p < 0.001). When a trip was cancelled or became uncertain, during-trip accuracy
   fell from 53 to 2 of 60 (exploratory). For almost all of these trips, the original dated record still looked
   current and was shown. The overall stale-call test missed this (9.4% vs 7.2%, Holm p = 1.000), because stale calls
   outside cancelled trips fell from 23 to 5.
3. **Showing more memories did better than both fixes on these short timelines, for more tokens.** With up to 32 keys, K32
   got 80.7% of full timelines right, 85.3% of during-trip probes and 98.0% of historical questions. It used 82% more
   reader input tokens per probe than the current system (2,380 against 1,310). K32 beat the current system in the declared
   tests (Holm p < 0.001 on both main measures), but it was not formally compared with the fixes. Each timeline has
   only 6 or 7 messages, so 32 keys can show almost everything. Longer histories were not tested.

Source: `results/pipeline_fix/RESULTS.md`. The cancelled and uncertain plans are in its section 7, which is exploratory.
