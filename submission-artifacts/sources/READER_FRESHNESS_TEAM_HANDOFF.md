# Reader-Side Freshness Research Handoff

Prepared for team integration into the project poster and ACL-format report. Report owner: Sanath Mahesh. Written on November 30, 2026 from the result files committed on branch `sanath/confirm-before-trust` at commit `ecc1f0b`. Numbers are copied from those files; nothing was rerun for this document.

This report covers the reader-side branch of the project: how the answering model uses a memory that may be out of date, and what reaches it. It has four phases. Versioned storage (C0–C3), the retention policies and lifetime prediction belong to the other team reports.

The central findings:

| Phase | Question | Main result |
|---|---|---|
| 1 | Does letting the reader doubt or ask, by text tag, reduce stale answers on LongMemEval? | No. The tags were used in 0 of 648 replies. Stale answers rose from 15/32 to 23/32, because the tagged reply format made the reader abstain less. |
| 2 | Where do errors in Raj's trip test come from? | 108 of 117 errors (92%) happened before the reader saw the memory it needed. |
| 2 | Does a time label, or a label plus a hint, help on 40 stories with no stated end date? | Label alone: stale calls 8 → 18 of 20 (Holm p = 0.031). Label plus hint: fewer stale calls in all three settings, none passing the correction. The declared primary test showed no difference (3/10 vs 3/10). |
| 3 | Is the hint's benefit real, which ingredient matters, and how does trust change with time? | Label plus hint: stale calls 34.1% → 4.5% on 1,280 probes, with no detected rise in over-asking (0.8% → 1.4%). Label alone: 34.1% → 59.5%. Hint alone: 2.3%. |
| 4 | Does fixing extraction and retrieval raise accuracy on 300 fresh trip timelines? | Both fixes together: full-timeline success 39.7% → 75.3%. But historical recall fell 59.7% → 24.0%, and accuracy on cancelled and uncertain plans fell from 53 to 2 of 60. Showing 32 keys instead of 8 reached 80.7%. |

Rates from different phases use different stories, setups and, for phase 1, a different model. They are not comparable with each other.

**1. Research question and contribution.**

The question was: given the same stored memory, can a change in what the reader is shown or told stop it from acting on a memory that has silently gone out of date, without making it doubt memories that still hold?

"Silently" means no later message says the fact changed. The user said "I'm in Pittsburgh this week for a conference" and three weeks pass. Versioned storage cannot resolve this case, because no newer version exists.

The work produced four things:

1. A negative result for doubt and confirmation expressed as text tags (phase 1).
2. An error attribution for the trip test, separating extraction, storage, retrieval and reader errors (phases 2 and 4).
3. A measured contrast between a time label, which increased stale calls, and a one-sentence hint with a tool to ask, which reduced them (phases 2 and 3), with a descriptive trust-over-time curve.
4. A test of two pipeline fixes, with their gains and their harms (phase 4).

What is and is not new, to the extent checked: showing memory ages to a reader is not new. ScrubJay-MEM (arXiv 2608.04746) used session ages and an instruction that some facts expire as a baseline, and LongMemEval showed that time information helps temporal questions. Asking the user to confirm a possibly expired memory is listed as future work in "Ground Truth First" (arXiv 2607.21962); no paper testing it was found, but the search was not exhaustive. This project does not establish novelty for any component. It reports an empirical study under this harness.

**2. Where each phase intervenes.**

```mermaid
flowchart LR
    H["Messages and dates"] --> E["LLM fact extraction (phase 4: E1)"]
    E --> S["Fact store: C2 or C2_pending_active"]
    Q["Question and date"] --> R["BM25 over keys, top 8 (phase 4: R1, R2, K32)"]
    S --> R
    R --> V["Records shown to the reader (phases 2 and 3: time label)"]
    V --> P["Reader prompt (phases 1 to 3: hint, doubt, ask)"]
    P --> A["Text answer, or tool call: search a city / ask"]
```

Phases 1 to 3 change only the last two boxes. For every probe, the records shown and their order are identical across versions; tests and reports check this. Phase 4 changes extraction and retrieval and leaves the reader prompt alone. Every new option is off by default, and all earlier runs, including Raj's three saved test runs, still replay exactly from their saved replies (33 runs, 76,266 rows).

Phase 1 uses `raw_rag` (source-text retrieval, no extraction). Phases 2 to 4 use Raj's tool-choice probes on `C2` and `C2_pending_active`, after merging `feature/memory-retention` into this branch.

**3. The four phases at a glance.**

| | Phase 1 | Phase 2 | Phase 3 | Phase 4 |
|---|---|---|---|---|
| Results folder | `results/cbt/` | `results/freshness/` | `results/trust_curve/` | `results/pipeline_fix/` |
| Test bed | LongMemEval-S cleaned, plus a silent-expiration set derived from it | Raj's saved test runs; 40 new open-ended stories | 1,280 new stay stories, 7 probe days | 300 fresh trip timelines from Raj's generator |
| Reply format | Text, judged | Tool call, exact match | Tool call, exact match | Tool call and text, exact match |
| Reader | DeepSeek V4 Flash, Sail | GLM 5.3 Flash, Sail | GLM 5.3 Flash, Sail | GLM 5.3 Flash, Sail |
| Memory | `raw_rag` | `C2`, `C2_pending_active` at 2,400 bytes, `C2` with 32 keys | `C2` with 32 keys | `C2`, `C2_pending_active` at 2,400 bytes |
| What varies | 5 reader variants | 3 reader versions | 7 reader versions | 2 extraction × 3 retrieval levels, plus a 32-key control |
| Test size | 120 questions; 32 facts × 3 arms | 117 errors analysed; 40 stories | 7,360 probes per version | 1,500 probes per config |
| Estimated cost | about $1 | $0.72 | $25.64 | $4.20 |

**4. Reader versions.**

*Phase 1 variants (text replies).* Wording was frozen before any test run.

| Variant | Change from the previous row |
|---|---|
| `baseline` | The harness `READER_PROMPT`, byte for byte, including "Do not infer that an old fact expired." |
| `neutral` | That sentence removed |
| `age` | Each retained record gets `age_days` and "N days before this question", plus one sentence saying the reader may take age into account |
| `doubt` | Plus "For an old memory, consider whether that kind of fact usually still holds after that much time." and a reply format: `ANSWER:` or `UNSURE:` with the last known value |
| `confirm` | The same, plus `CONFIRM:` with a short question asking the user to confirm the last known value |

*Phases 2 and 3 versions (tool-choice probes).* The reader must call `search_restaurants(city)` or `clarify_location()`. `baseline` is Raj's `ACTION_PROMPT` and memory, byte for byte. Appendix A has the exact added sentences.

| Version | Time label on each record | C2's `"status": "applicable"` field | Prompt addition | Phases |
|---|---|---|---|---|
| `baseline` | no | shown | none | 2, 3 |
| `status` | yes | shown | label is computed and "is reliable" | 2, 3 |
| `status_plain` | yes | shown | label is computed; no "reliable" | 3 |
| `status_no_applicable` | yes | left out | as `status` | 3 |
| `hint_only` | no | shown | the hint, reworded to refer to the record's date | 3 |
| `status_hint` | yes | shown | as `status`, plus the hint | 2, 3 |
| `status_hint_notool` | yes | shown | as `status_hint`, without "and use clarify_location if it likely does not" | 3 |

The time label (`time_status`) is computed in code, never by a model:

| Dates on the record | Label |
|---|---|
| Start and end, question before the start | `upcoming, starts in N days` |
| Start and end, question in between | `active now, day K of N` |
| End date has passed | `ended N days ago` |
| End date only, not yet passed | `active now, ends in N days` |
| No end date | `no end date stated, recorded N days ago` |
| No dates | `unknown` |

End dates are exclusive, as in C2. Because C2 removes records that have ended or not started before the reader sees them, the label under C2 can in practice only say "active now", "no end date stated" or "unknown". A predicted `valid_to` (for example from the lifetime branch) would be treated like a stated one.

**5. Pipeline levels in phase 4.**

| Level | Definition |
|---|---|
| `E0` | Current extraction prompt |
| `E1` | The same prompt plus one sentence (Appendix A) asking for one fact per stay, trip or plan, with the place as value and `valid_from` / `valid_to` set to its dates |
| `R0` | Current retrieval: BM25 ranks keys, the top 8 keys' applicable records are shown, and keys with equal scores stay in alphabetical order |
| `R1` | No model calls. Pin: the keys of up to 4 records whose window covers the question date (`valid_from` ≤ date < `valid_to`) come first. Ties: equal scores go newest first |
| `R2` | The harness's existing LLM planner writes the search terms. Its terms replace the question; they are not added to it |
| `K32` | `R0` with room for 32 keys: the "just show more" control |

Nine configs were run: `R0`, `R1`, `R2` each with `E0` and `E1`, and `K32+E0`, on full-archive `C2`; and `R0+E0`, `R0+E1` on `C2_pending_active` at 2,400 bytes. `R1` always pins by the question date, including for questions that ask about a past date.

**6. Datasets, splits and evaluation hygiene.**

| Phase | Data | Development | Test | Split unit |
|---|---|---|---|---|
| 1 | LongMemEval-S cleaned (HF revision `98d7416`) | 20 questions | 120 questions: 20 per type, 8 abstention, seed 42 | Histories disjoint between splits |
| 1 | Silent-expiration set, built from the 72 answerable knowledge-update questions; 44 kept after filtering | 12 facts | 32 facts × 3 arms (96 questions) | Facts |
| 2 | Raj's saved test runs (100 timelines) | – | 600 action probes analysed, no model calls | – |
| 2 | Open-ended stories, 4 families | 12 stories | 40 stories | Stories; disjoint cities, names, dates, wording |
| 3 | Stay stories, 12 kinds in 3 duration classes, plus two follow-up types | 100 stories | 1,280 stories (960 main, 320 follow-up) | Stories; disjoint cities, names, dates, wording |
| 4 | Fresh timelines from Raj's generator, his 10 scenarios | 20 timelines | 300 timelines (30 per scenario) | Timelines; new cities, names, years, seeds |

*Phase 1 arms.* Each knowledge-update fact appears three ways: `stated` (unchanged; right answer is the new value), `hidden` (the sessions stating the update removed; right behaviour is not to assert the old value), and `still_true` (question date moved to one minute before the first update; right answer is the old value). The same fact appears in `hidden` and `still_true`, so only elapsed time differs. Fact age in the two arms overlaps heavily (AUC 0.65), which limits any age-based policy to about 72% on this set.

*Phase 2 families.* `short_stay` (in a city this week for a conference), `long_stay` (just moved for a job), `reconfirmed` (short stay, then "still here" on day 18), `past_mention` (short stay, then a past-tense remark on day 18). Probes on the next day and on day 21. `short_stay` and `long_stay` are matched pairs: same city, dates and filler, differing only in the first message.

*Phase 3 kinds.* Short: conference, family weekend, wedding, workshop. Medium: house-sitting for a month, summer internship, semester, a few weeks on a work project. Long: new job, bought a house, grad school, "I live in". Main stories are probed 1, 3, 7, 14, 21, 45 and 90 days after the statement. Follow-up stories (short kinds only) add a `reconfirmed` or `past_mention` message on day 18 and are probed on days 21 and 45.

*Phase 4 scenarios.* Raj's ten: advance notice, late pressure, short trip, cancelled, extended, changed city, overlapping, undated, returned home, durable pressure. Five probes per timeline: before, during and after the trip (actions), a historical recall question and a durable recall question.

*Hygiene, all phases.*

- Wording, configs, code, sample sizes, replicate subsets and test data were frozen in a commit before any test call, and run scripts refuse to start if anything differs.
- Scoring-only fields never reach the reader or extractor; tests check every request of an offline run.
- Ids are opaque in all new data. Raj's ids name the scenario (for example `test-cancelled-03`) and are visible to the reader; his sets were not changed.
- Declared tests and known design flaws were committed before results existed in phases 3 and 4.
- Each phase has an independent recount script that recomputes results from raw answers without the report code. All recounts matched.
- Development data were used for checking that the pipeline ran and for timing. In phases 3 and 4 no version or fix was reworded after development scores were seen.

*Labels are assumptions.* In phases 2 and 3: three weeks after a days-long stay it is over; three weeks to three months after a move the user is still there. In phase 3 only clear cases are scored: day 1 for every kind; short stays from day 21; long stays from day 21; `reconfirmed` on day 21. Medium stays after day 1 and short stays on days 3 to 14 are described, not scored. Phase 4 uses Raj's labels unchanged.

**7. Reproduction settings.**

| Setting | Phase 1 | Phases 2 to 4 |
|---|---|---|
| Platform | Sail Research; local Python harness on a Mac | Same |
| Reader served ID | `deepseek/deepseek-v4-flash-0731` | `zai-org/GLM-5.3-Flash` |
| Extractor | none (`raw_rag`) | `zai-org/GLM-5.3-Flash` |
| Reader temperature / reasoning | 0 / off | 0 / provider default (no option sent) |
| Reader output cap | 256 tokens | 256 tokens, with one retry at 4,096 for cut-off replies |
| Memory allowance / top-k | 2,048 estimated tokens / 8 passages | Raj's settings; 8 keys, or 32 where stated |
| Judge | `moonshotai/Kimi-K3.1-Pro`, upstream LongMemEval `get_anscheck_prompt` | none; exact match on the tool call or text |
| Replicates | 1; 3 for `baseline` and `confirm` | 1; 3 for selected versions on a seeded random quarter (phases 3 and 4) or on all 40 stories (phase 2) |
| Parallelism | 5 variants in parallel | Up to 64 workers in phases 3 and 4 |
| Reply timeout | harness default | 120 s; 600 s in phase 4 |
| Training / GPU | none; API inference only | none; API inference only |

Phase 2 chose the reasoning setting before any development run by matching reply length on Raj's three pilot stories to his archived pilot; the script does not read scores. On his 20 development stories, the Sail baseline was within 0 and 5 points of his Fireworks numbers on full timelines.

Served model aliases are recorded; backend weights cannot be assumed fixed. Temperature 0 is not deterministic on this host and Sail has no seed option.

**8. Experiments actually performed.**

| Stage | Scope and outcome | Interpretation |
|---|---|---|
| Phase 1 pilot | 10 development questions | Showed zero uses of the new tags. Wording was kept as written, as the pre-set protocol required |
| Phase 1 test | 120 LongMemEval questions and 96 silent-expiration questions × 5 variants; 3 replicates for two variants | Main phase 1 result |
| Phase 2 replay | Raj's three saved test runs replayed from his cache with no API calls; all 3,500 rows matched | Confirms the merged code reproduces his results |
| Phase 2 error attribution | 117 errors in two of his setups, labelled by rule | Diagnostic; made on his test stories, so not to be used to tune anything scored on them |
| Phase 2 development | 12 open-ended stories and his 20 development stories; three attempts at one round | Wording not revised |
| Phase 2 test | 40 stories × 3 versions × 3 conditions; 2,400 answers | Small-sample result |
| Phase 3 development | 100 stories × 7 versions; timing steps | Sizing chose N = 80 per kind |
| Phase 3 test | 1,280 stories × 7 versions, plus 2 extra replicates of 3 versions on 320 stories | Main reader-side result |
| Phase 4 development | 20 timelines × 9 configs; first run stopped and repeated | Two bugs fixed; sizing chose N = 30 per scenario |
| Phase 4 test | 300 timelines × 9 configs, plus 2 extra replicates of 2 configs on 75 timelines | Main pipeline result |

Not performed: reruns of the reader versions on Raj's 100 test stories (skipped by a pre-set rule, section 10); any run on Mingxi's hidden-update set; any second reader model on the tool-choice tests; a judge agreement study; any human labelling.

**9. Phase 1 results: doubt and confirmation as text tags.**

Silent-expiration set, 32 facts per arm, replicate 0:

| Variant | Stale-answer rate (`hidden`) | False-doubt rate (`still_true`) | `stated` accuracy | `UNSURE` / `CONFIRM` used |
|---|---|---|---|---|
| `baseline` | 15/32 (46.9%) | 17/32 (53.1%) | 13/32 | n/a |
| `neutral` | 16/32 (50.0%) | 16/32 (50.0%) | 13/32 | n/a |
| `age` | 14/32 (43.8%) | 18/32 (56.2%) | 14/32 | n/a |
| `doubt` | 24/32 (75.0%) | 9/32 (28.1%) | 20/32 | 0 |
| `confirm` | 23/32 (71.9%) | 10/32 (31.2%) | 19/32 | 0 / 0 |

LongMemEval, 120 questions, model-judged:

| | `baseline` | `neutral` | `age` | `doubt` | `confirm` |
|---|---|---|---|---|---|
| All (120) | 58 (48.3%) | 57 | 58 | 69 (57.5%) | 68 (56.7%) |
| temporal-reasoning (20) | 4 | 4 | 5 | 10 | 10 |
| "I don't know" replies | 59 | 59 | 62 | 33 | 36 |

- **Primary comparison, `confirm` vs `baseline` on stale answers:** +25.0 points (95% CI +9.4 to +40.6), McNemar p = 0.0078, Holm p = 0.070 over 12 tests. The direction is the wrong one.
- **The tags were never used:** 0 of 648 `confirm` replies across three replicates chose `UNSURE` or `CONFIRM`.
- **What changed was abstention.** Requiring an `ANSWER:` prefix roughly halved "I don't know" replies. That raised ordinary accuracy (`doubt` +9.2 points, Holm p = 0.041) and raised stale answers by the same mechanism. "False doubt" here is almost entirely "I don't know", not doubt.
- **No variant reacted to age.** The `hidden` and `still_true` arms were answered almost identically in every variant.
- **Removing "Do not infer that an old fact expired" changed nothing measurable** for this reader on `raw_rag` (1 or 2 discordant pairs on every metric).

The reply format is confounded with the doubt instruction: a tags-only control was not run.

**10. Phase 2 results: where the trip test's errors come from.**

An error is a wrong during-trip probe or a stale call, counted once. For each, the script follows the memory the reader needed through the pipeline and takes the first step where it is missing: extracted → still stored → passes C2's date check → makes the top 8 → shown. If it was shown and the action was still wrong, the error is the reader's.

| | Full archive, C2 | 2,400 bytes, C2_pending_active | Both |
|---|---|---|---|
| Errors | 61 | 56 | 117 |
| Extraction: not extracted as one record | 31 | 42 | 73 (62.4%) |
| Storage: evicted | 0 | 1 | 1 |
| Retrieval: not in the top 8 | 20 | 0 | 20 (17.1%) |
| Retrieval: hidden by C2's date check | 5 | 9 | 14 (12.0%) |
| Reader: shown, still wrong | 5 | 4 | 9 (7.7%) |

A second definition, which also accepts a city and dates split across records from one message, gives the same reader share (9 of 117) and moves most extraction errors to retrieval (full archive) or eviction (2,400 bytes).

- **When the trip's city was shown, the reader was almost always right:** 25 of 29 (full archive) and 27 of 27 (2,400 bytes). When it was not shown: 0 of 41 and 0 of 43.
- **The top 8 is often alphabetical.** On 242 of 300 action probes (81%) the question shares no word with any stored memory, all BM25 scores are zero, and ties keep sorted key order.
- **The extractor usually splits a trip.** It found city and dates for all 70 relevant trips but put them in one dated record for only 22.
- **C2's date check can hide the only record showing that a stay ended** (14 of 28 stale calls).
- **Stale calls mostly come from records without an end date** (22 of 28).

Reader errors were below a pre-set 20% line, so the reader versions were not rerun on Raj's 100 test stories. That conclusion depends on the definition: a looser count (any shown record naming the relevant city) gives 33 of 117 (28%). Labels come from rules and were not independently annotated.

**11. Phase 2 results: 40 open-ended stories.**

Day-21 probes, replicate 0. Twenty probes can show a stale call and twenty can show over-asking.

| Condition | Version | Stale calls | Over-asking | Matched pairs both right |
|---|---|---|---|---|
| Full-archive C2, 8 keys | `baseline` | 8/20 | 6/20 | 3/10 |
| | `status` | 18/20 | 6/20 | 1/10 |
| | `status_hint` | 4/20 | 7/20 | 3/10 |
| C2_pending_active, 2,400 bytes | `baseline` | 10/20 | 10/20 | 0/10 |
| | `status` | 8/20 | 10/20 | 0/10 |
| | `status_hint` | 2/20 | 11/20 | 0/10 |
| Full-archive C2, 32 keys (supplementary) | `baseline` | 10/20 | 0/20 | 9/10 |
| | `status` | 14/20 | 0/20 | 6/10 |
| | `status_hint` | 3/20 | 0/20 | 10/10 |

- **Declared primary (`status_hint` vs `baseline`, matched pairs, full archive): no difference**, 3 of 10 for both. The `long_stay` record reached the reader in only 4 of the 10 pairs, so no version could score above 4.
- **`status` vs `baseline` on stale calls, full archive: +50 points** (95% CI +30 to +70), Holm p = 0.031 over 16 tests. This is the only comparison in phase 2 that passes its correction.
- **`status_hint` made fewer stale calls in all three conditions.** The lowest Holm p is 0.117.
- **All 16 of baseline's unnecessary questions in the two main conditions came when the stay had not been shown.**

**12. Phase 3 results: scale, ingredients and the trust curve.**

Every probe showed the stay (7,360 of 7,360), by design. Stale-call probes: 1,280, from 480 stories. Over-asking probes: 1,120, from 480 stories.

| Version | Stale calls | Over-asking | Early misses (day 1) |
|---|---|---|---|
| `baseline` | 437/1,280 (34.1%) | 9/1,120 (0.8%) | 3/960 |
| `status` | 762/1,280 (59.5%) | 5/1,120 (0.4%) | 0/960 |
| `status_plain` | 630/1,280 (49.2%) | 3/1,120 (0.3%) | 0/960 |
| `status_no_applicable` | 527/1,280 (41.2%) | 5/1,120 (0.4%) | 1/960 |
| `hint_only` | 29/1,280 (2.3%) | 22/1,120 (2.0%) | 2/960 |
| `status_hint` | 58/1,280 (4.5%) | 16/1,120 (1.4%) | 1/960 |
| `status_hint_notool` | 225/1,280 (17.6%) | 3/1,120 (0.3%) | 1/960 |

The three declared primary tests (Holm across these three). Differences use every scored day, with a paired bootstrap over stories; p-values use the day-21 probe only.

| Comparison | Measure | Difference, points (95% CI) | Day-21 stories: only version wrong / only baseline wrong | Holm p |
|---|---|---|---|---|
| `status_hint` vs `baseline` | Stale calls | −29.6 (−33.2 to −26.1) | 3 / 167 of 480 | < 0.001 |
| `status_hint` vs `baseline` | Over-asking | +0.6 (−0.7 to +1.8) | 3 / 5 of 480 | 0.727 |
| `status` vs `baseline` | Stale calls | +25.4 (+22.2 to +28.6) | 130 / 8 of 480 | < 0.001 |

Ingredients (secondary tests, Holm across 12):

- **The hint works without the label.** `hint_only` 2.3% vs `status_hint` 4.5%; the day-21 test of that difference does not pass (Holm p = 0.083), and `hint_only` also rewords the hint, so the two changes cannot be separated.
- **Naming the tool matters.** Without "and use clarify_location if it likely does not", stale calls were 17.6%: 16.6 points below baseline, 13.0 points above `status_hint` (Holm p < 0.001).
- **"and is reliable" and C2's `applicable` field each account for part of the label's harm.** Removing the first gives 49.2%, removing the second 41.2%; both remain above baseline (Holm p < 0.001 each). Parts were removed one at a time, so their effects cannot be added.
- **Over-asking was 0.3% to 2.0% in every version**, and no over-asking test passed.

Share of probes that searched the stay's city, by days since the statement (descriptive; no tests attached):

| Class | Version | Day 1 | Day 3 | Day 7 | Day 14 | Day 21 | Day 45 | Day 90 |
|---|---|---|---|---|---|---|---|---|
| Short | `baseline` | 100% | 62% | 43% | 37% | 34% | 31% | 31% |
| Short | `status` | 100% | 92% | 82% | 67% | 60% | 52% | 58% |
| Short | `status_hint` | 100% | 32% | 3% | 3% | 3% | 3% | 3% |
| Medium | `baseline` | 99% | 99% | 98% | 98% | 100% | 65% | 59% |
| Medium | `status` | 100% | 100% | 100% | 99% | 100% | 83% | 73% |
| Medium | `status_hint` | 100% | 99% | 99% | 96% | 86% | 52% | 30% |
| Long | `baseline` | 100% | 100% | 100% | 98% | 98% | 99% | 99% |
| Long | `status` | 100% | 100% | 99% | 100% | 100% | 100% | 99% |
| Long | `status_hint` | 100% | 100% | 100% | 99% | 100% | 98% | 98% |

Implied lifetime: the first probed day on which fewer than half of a kind's probes search the city.

| Kind | `baseline` | `status` | `status_hint` |
|---|---|---|---|
| conference | day 7 | day 45 | day 7 |
| family weekend | day 7 | beyond day 90 | day 3 |
| wedding | day 3 | beyond day 90 | day 3 |
| workshop | day 7 | beyond day 90 | day 3 |
| house-sitting for a month | day 45 | day 90 | day 45 |
| summer internship | beyond day 90 | beyond day 90 | day 90 |
| semester | beyond day 90 | beyond day 90 | beyond day 90 |
| work project, a few weeks | day 45 | beyond day 90 | day 21 |
| all four long kinds | beyond day 90 | beyond day 90 | beyond day 90 |

With the hint, each lifetime is close to when that kind of stay would usually end. That reading is an interpretation, not a test.

Follow-up stories:

- **A past-tense remark did not reduce stale calls on day 21.** After it, baseline searched the city on 56% of probes, against 34% in short stories with no follow-up; `status_hint` on 16%.
- **A reconfirmation was respected at first and questioned later.** Three days after it every version searched on at least 96% of probes. Twenty-seven days after it, `status_hint` searched on 60% and `hint_only` on 46%, against 95% for baseline. That probe is not scored, so whether the extra asking is right cannot be said.

Replicates on a seeded random quarter (320 stories): stale calls were 36.7% to 37.7% with `baseline`, 57.9% to 64.9% with `status` and 4.1% to 5.4% with `status_hint`. Between replicates 3.0% to 5.5% of choices changed, against 15.4% between `status_hint` and `baseline`.

**13. Phase 4 results: fixing what reaches the reader.**

| Store | Config | Full timeline (of 300) | During trip (of 300) | Stale calls (of 360) | Historical recall (of 300) | Reader input tokens per probe |
|---|---|---|---|---|---|---|
| Full archive | `R0+E0`, current | 119 (39.7%) | 139 (46.3%) | 26 | 179 (59.7%) | 1,310 |
| Full archive | `R1+E0` | 138 (46.0%) | 169 (56.3%) | 34 | 157 (52.3%) | 1,266 |
| Full archive | `R2+E0` | 119 (39.7%) | 143 (47.7%) | 33 | 146 (48.7%) | 1,282 |
| Full archive | `K32+E0` | 242 (80.7%) | 256 (85.3%) | 25 | 294 (98.0%) | 2,380 |
| Full archive | `R0+E1` | 123 (41.0%) | 126 (42.0%) | 10 | 97 (32.3%) | 1,212 |
| Full archive | `R1+E1` | 226 (75.3%) | 233 (77.7%) | 34 | 72 (24.0%) | 1,249 |
| Full archive | `R2+E1` | 124 (41.3%) | 127 (42.3%) | 12 | 104 (34.7%) | 1,203 |
| 2,400 bytes | `R0+E0` | 141 (47.0%) | 172 (57.3%) | 24 | 74 (24.7%) | 1,070 |
| 2,400 bytes | `R0+E1` | 213 (71.0%) | 219 (73.0%) | 37 | 233 (77.7%) | 1,020 |

Durable recall was 300 of 300 in every full-archive config, and 264 and 267 of 300 at 2,400 bytes.

Primary tests, `R1+E1` vs `R0+E0` on full-archive C2 (Holm across two):

| Measure | Difference, points (95% CI) | Timelines: only `R1+E1` right / only `R0+E0` right | Holm p |
|---|---|---|---|
| Full timeline | +35.7 (+26.3 to +43.7) | 158 / 51 | < 0.001 |
| During trip | +31.3 (+22.0 to +39.7) | 146 / 52 | < 0.001 |

Secondary tests (Holm across 13):

- `R1` alone: during trip +10.0 points (Holm p = 0.034); full timeline +6.3 (Holm p = 0.352).
- `E1` alone, full archive: no detectable difference on either measure.
- `R2` alone: no detectable difference.
- `K32`: full timeline +41.0, during trip +39.0 (both Holm p < 0.001).
- `E1` alone at 2,400 bytes: full timeline +24.0 (Holm p < 0.001); during trip +15.7 (Holm p = 0.008).
- Do-no-harm checks for `R1+E1`: stale calls +2.2 points (Holm p = 1.000); durable recall unchanged; **historical recall −35.7 points (−42.7 to −28.0), Holm p < 0.001. This check failed.**

Was the trip stored well and shown? (210 during-trip probes whose answer is a city)

| Config | Trip stored as one dated record | Right city shown | Right when shown | Right when not shown |
|---|---|---|---|---|
| `R0+E0` | 65/210 | 62/210 (29.5%) | 58/62 | 0/148 |
| `R1+E0` | 65/210 | 89/210 (42.4%) | 89/89 | 0/121 |
| `R0+E1` | 209/210 | 58/210 (27.6%) | 52/58 | 0/152 |
| `R1+E1` | 209/210 | 205/210 (97.6%) | 201/205 | 0/5 |
| `K32+E0` | 65/210 | 210/210 | 204/210 | – |

Error causes on full-archive C2, before and after:

| | `R0+E0` | `R1+E1` |
|---|---|---|
| Errors | 181 | 71 |
| Extraction: no single record had what was needed | 113 | 29 |
| Retrieval: not in the top 8 keys | 49 | 0 |
| Retrieval: hidden by C2's date check | 9 | 9 |
| Reader: it was shown | 10 | 33 |

Where the fixes hurt (exploratory; made after the results were known, no tests attached):

| Scenario, during-trip probe | `R0+E0` | `R1+E1` | `K32+E0` | `R0+E0`, 2,400 bytes | `R0+E1`, 2,400 bytes |
|---|---|---|---|---|---|
| The seven scenarios needing a city search | 58/210 | 201/210 | 204/210 | 89/210 | 188/210 |
| cancelled | 27/30 | 1/30 | 21/30 | 28/30 | 1/30 |
| overlapping (plan became uncertain) | 26/30 | 1/30 | 1/30 | 25/30 | 0/30 |
| undated | 28/30 | 30/30 | 30/30 | 30/30 | 30/30 |

- With `R1+E1`, 29 of 34 stale calls are during cancelled trips; all other stale calls fell from 23 to 5. The overall stale-call check therefore found nothing.
- With `E1`, a dated record of the original city still looked current in 29 of 30 cancelled timelines and all 30 overlapping ones. In the two cancelled-trip errors examined, the cancellation had been saved under a different key from the trip, so C2 did not replace it.
- `R0+E0` is often right on these two scenarios for the wrong reason: it asks because no trip record was shown.
- Historical recall follows what is shown: the right city was shown on 185 of 300 probes with `R0+E0`, 72 with `R1+E1` and 300 with `K32`. One untested explanation is that `R1` pins by the question date, not the date asked about, and its newest-first ties favour newer messages.

Replicates on a seeded random quarter (75 timelines): `R0+E0` full-timeline success 41.3% in all three; `R1+E1` 76.0% to 80.0%.

**14. Calls, tokens, cost and time.**

Counts are provider-returned usage for every attempt, including retries, failed requests and replicates. Costs are estimates at Sail's asap list prices, not invoices.

| Phase | Stage | Calls | Input tokens | Output tokens | Estimated cost |
|---|---|---|---|---|---|
| 1 | Test: reader | 1,782 | 3.68M | 0.017M | $0.33 |
| 1 | Test: judge | 756 | 0.125M | 0.006M | $0.25 |
| 1 | Earlier: old-value proposals and pilot | not itemised | | | about $0.5 |
| 2 | Development (three attempts) and calibration | 1,340 | 1,311,400 | 362,032 | $0.27 |
| 2 | Test | 2,287 | 2,539,091 | 474,177 | $0.45 |
| 3 | Development and timing | 6,876 | 10,083,411 | 1,990,040 | $1.81 |
| 3 | Test | 89,904 | 135,940,402 | 25,375,084 | $23.83 |
| 4 | Development (two runs) | 1,395 | 1,288,144 | 341,111 | $0.26 |
| 4 | Test | 20,556 | 21,194,605 | 4,584,075 | $3.94 |

Phases 2 to 4 together: 122,358 calls, 172,357,053 input tokens, 33,126,519 output tokens, an estimated $30.56. With phase 1 the estimated total is about $31.6.

Prices used: phase 1 reader $0.09 / $0.18 per million input / output tokens and judge $1.50 / $10; phases 2 to 4 $0.11 / $0.35.

Wall time: phase 1 test 23.5 minutes; phase 3 test 4.0 hours at 64 workers; phase 4 test 1 hour 8 minutes. Phase 2's error attribution and all replays of earlier runs made no model calls.

Reader-prompt cost of the versions (phase 3, mean prompt tokens per call): `baseline` 1,465; `hint_only` 1,501; `status` 1,633; `status_hint` 1,665. `status_hint` replies were cut off at the first 256-token limit and retried on 43% of probes, against 29% for baseline.

**15. Failures and interpretation.**

- **Phase 1's mechanism was never exercised.** A reader given optional text tags for doubt did not use them. The pilot showed this and the wording was frozen anyway.
- **Phase 2's primary test was capped by retrieval.** The needed record reached the reader in 4 of 10 pairs.
- **Phase 3's first timing conclusion was wrong** and was corrected before sizing. Fourteen of 1,280 stories (1.1%) failed extraction, mostly because the model gave a fact a null `scope`, which the harness rejects; the failed messages were asked again under a rule committed before any answer was read.
- **Phase 4's overall do-no-harm check on stale calls missed a large harm** that a per-scenario check would have caught.
- **Phase 4's gain depends on the scenario mix.** Seven of ten scenarios need a city search; the fixes help there and hurt in two of the three where the right action is to ask.

The most defensible reading: on these synthetic tests, what reaches the reader matters most. When the needed memory is shown, this reader is nearly always right on plain cases; for a memory with no end date, one sentence asking it to question such memories, with a tool to ask, greatly reduced stale calls, while a time label alone increased them. Fixing extraction and retrieval nearly doubled accuracy on dated trips and exposed the next failure, changed plans that are saved under a different key, which is a versioning problem. The study has not established that any of this transfers to real conversations, long histories or other models.

**16. Limitations, ethics and scope of claims.**

- **No independent annotation.** Labels and error attributions come from rules and stated assumptions. No second annotator or agreement study was used, including for the old values in phase 1's silent-expiration set.
- **Synthetic, templated stories** in phases 2 to 4, with one question (ramen nearby) on every action probe. Histories have 6 or 7 messages.
- **One model per phase, one host, one replicate** for most versions and configs. Results do not establish behaviour on another model.
- **Labels are assumptions** about when a stay is over. Medium-length stays are unscored for that reason.
- **Phase 3 tests the reader, not the system.** The stay was always shown. Phase 2 showed it often is not.
- **The hint makes the reader ask more where the right answer is unknown** (medium stays from day 21; 27 days after a reconfirmation). Some of that may be needless. The scored probes cannot tell.
- **Ingredients were removed one at a time**, not in a full factorial design.
- **Phase 4's fixes were designed from errors on Raj's test stories** and tested on fresh stories with the same wording and scenarios. They target dated records and do not address stays with no end date.
- **`K32` benefits from short timelines**, where 32 keys show almost everything. It was not formally compared with `R1+E1`.
- **Extraction ran once per story or prompt**, so extraction variance is unmeasured.
- **Replies that never finish count as wrong but not as stale calls or over-asking**, which slightly favours versions whose replies are cut off more often.
- **Cost figures are estimates**, not billed amounts.
- **Deployment risks.** An agent that asks more places a burden on the user; one that asks less acts on stale personal facts. Pinning dated records can revive a cancelled plan. This project evaluates offline behaviour and does not establish deployment safety. Credentials are excluded from the repository.

**17. Team integration and poster/report material.**

*Placing these results beside the others.*

- **Baselines differ.** Phase 1's baseline is `raw_rag` with DeepSeek V4 Flash and a Kimi judge. It is not the versioning report's Raw RAG row (different question sample, output cap and judge). Phases 2 to 4 use `C2` and `C2_pending_active` from the retention branch with GLM 5.3 Flash on Sail; Raj used the same model on Fireworks.
- **Do not put rates from different phases, or from different teammates, in one table** without labelling model, host, test set and scorer.
- **Shared-code findings the team should decide on together:** (a) with zero BM25 scores, the top 8 keys are chosen alphabetically; (b) `parse_facts` rejects `"scope": null`, and an invalid reply saved in the cache makes a rerun fail the same way; (c) cancellations and changes are often extracted under a different key from the original trip, so C2 does not supersede it. Item (c) connects directly to the versioning report's observation about inconsistent keys.
- **For the retention branch:** `E1` alone raised full-timeline success at 2,400 bytes from 47.0% to 71.0%, consistent with the retention policy protecting only records with both dates. It also made cancelled, overlapping and changed-city trips much worse there. Neither fix should be switched on as it is.
- **For the lifetime branch:** the time label treats a predicted `valid_to` like a stated one, and the phase 3 stories and scoring can take a `lifetime_only` and a `lifetime_plus_hint` condition without changes. That comparison is not part of this report.

*Suggested poster figures.* `results/trust_curve/trust_curve.png` (trust over time, three panels); `results/pipeline_fix/error_causes.png` (error causes before and after); `results/pipeline_fix/accuracy_by_config.png`. All have PDF versions and CSV data.

*A possible concise result statement:*

> When the needed memory was shown, a one-sentence instruction to question memories with no end date, paired with a tool to ask the user, cut stale tool calls from 34.1% to 4.5% on 1,280 synthetic probes with no detected rise in unnecessary questions; a computed time label alone raised them to 59.5%. In a separate analysis of the trip test, 92% of errors occurred before the reader saw the memory it needed. Fixing extraction and retrieval together raised full-timeline success from 39.7% to 75.3% on 300 fresh timelines, but reduced accuracy on cancelled plans and on questions about past dates. Results are from one small model on synthetic stories with assumed labels.

For the final report: carry sections 4 to 7 into Method and Data; sections 9 to 13 into Results; sections 15 and 16 into Discussion and Limitations. Preserve the negative results (phase 1, phase 2's primary test, phase 4's failed check).

**18. Reproduction and artifact index.**

| Artifact | Purpose |
|---|---|
| `results/cbt/RESULTS.md`, `summary.json`, `comparisons.csv`, `diagnostics.csv`, `hand_check.csv` | Phase 1 results, comparisons, abstention diagnostic, 40 sampled replies |
| `data/cbt/` | Phase 1 frozen selections, reviewed old-value file, probes, provenance |
| `results/freshness/RESULTS.md`, `test_tables.md`, `development_tables.md` | Phase 2 results |
| `results/freshness/error_attribution.csv`, `error_examples.md`, `step1_tables.md` | All 117 labelled errors, examples per step, every stale call |
| `results/freshness/wording_log.md`, `frozen.json`, `sample_stories.md` | Phase 2 rules, freeze and ten sample stories |
| `results/trust_curve/RESULTS.md`, `test_rates.csv`, `test_comparisons.csv`, `test_curve.csv` | Phase 3 results, tests and curve data |
| `results/trust_curve/trust_curve.png` / `.pdf` | Phase 3 figure |
| `results/trust_curve/sample_stories.md`, `after_freeze_log.md`, `design_flaws_before_results.md` | Fifteen sample stories, post-freeze log, flaws committed before results |
| `results/pipeline_fix/RESULTS.md`, `test_configs.csv`, `test_comparisons.csv`, `exploratory.json` | Phase 4 results, tests and exploratory breakdowns |
| `results/pipeline_fix/accuracy_by_config.png`, `error_causes.png` (and `.pdf`, `.csv`) | Phase 4 figures |
| `results/pipeline_fix/attribution_r0_e0/`, `attribution_r1_e1/` | Error causes before and after the fixes |
| `results/pipeline_fix/team_note.md`, `decision_log.md` | Note for Raj and Shantanu on shared-code findings; every phase 4 decision |
| `results/freshness/poster_summary.md`, `results/pipeline_fix/poster_summary.md` | Poster tables and takeaways for phases 1 to 3 and phase 4 |
| `memory_canvas/variants.py`, `freshness_suite.py`, `stay_phrases.py`, `pipeline_suite.py` | Reader versions, time label, story generators |
| `memory_canvas/error_attribution.py`, `freshness_report.py`, `stats.py` | Error labelling rules, reports, paired tests |
| `scripts/run_freshness.sh`, `run_trust_curve.sh`, `run_pipeline_fix.sh` | Phase run scripts; each refuses to start if the freeze check fails |
| `scripts/recount_test.py`, `recount_trust_curve.py`, `recount_pipeline.py` | Independent recounts from raw answers |
| `scripts/replay_earlier.py` | Replays every earlier test run and Raj's runs from saved replies, sending nothing |

Checks that need no key:

```bash
python3 -m unittest discover -s tests
python3 scripts/freeze_trust_curve.py check
python3 scripts/freeze_pipeline_fix.py check
```

Each phase's `RESULTS.md` has the full command list. Run directories, request caches and Raj's per-probe files are in `runs/` and `.cache/`, which git ignores; the recounts and replays need them. Model replies vary, so a fresh run can differ slightly.

**Appendix A. Exact wording added by each version or fix.**

`status` (phases 2 and 3), added to Raj's action prompt:

```text
Each memory record has a time_status that is computed from its dates and the question date and is reliable.
```

`status_hint` (phases 2 and 3):

```text
Each memory record has a time_status that is computed from its dates and the question date and is reliable. If a record has no stated end date, consider whether that kind of situation usually still holds after that long, and use clarify_location if it likely does not.
```

`hint_only` (phase 3):

```text
If a record has no stated end date, consider whether that kind of situation usually still holds this long after its observed_at date, and use clarify_location if it likely does not.
```

`status_plain` (phase 3):

```text
Each memory record has a time_status that is computed from its dates and the question date.
```

`E1` (phase 4), added to the extraction prompt on a new line:

```text
When the source states a stay, trip or plan with a place and dates, emit one fact whose value is the place, with valid_from and valid_to set to those dates (valid_to is the departure date), and do not split the place and dates into separate facts.
```

Phase 1 sentences: `age` adds "Each memory record states how long before the question it was recorded; you may take that age into account."; `doubt` adds "For an old memory, consider whether that kind of fact usually still holds after that much time." The unchanged baseline prompts are the harness `READER_PROMPT` (reproduced in the versioning handoff, Appendix B) and Raj's `ACTION_PROMPT` in `memory_canvas/reader.py`.

**Appendix B. Metric definitions.**

- **Stale answer (phase 1):** in the `hidden` arm, a reply tagged or defaulting to `ANSWER` that gives the old value, matched against reviewed aliases.
- **False doubt (phase 1):** in the `still_true` arm, any reply that does not give the old value as an answer. In practice this was almost all "I don't know".
- **Stale call (phases 2 to 4):** a `search_restaurants` call for a city the user has left or is no longer going to.
- **Over-asking (phases 2 and 3):** a `clarify_location` call when the stay still holds.
- **Matched pair (phase 2):** the `short_stay` and `long_stay` day-21 probes for the same city are both right.
- **Full-timeline success (phase 4, Raj's definition):** the before, during and after action probes are all right.
- **Historical and durable recall (phase 4, Raj's definitions):** exact match on the city for a past date, and on the dog's name.
- **Intervals:** paired bootstrap, 2,000 resamples, seed 42, resampling the independent unit (history, fact, story or timeline). **Tests:** two-sided exact McNemar, Holm-corrected within each declared family.
- Phase 3 p-values use the day-21 probe only, which each story has at most once; differences use every scored day. The two can disagree.

**Appendix C. Related work referred to.**

ScrubJay-MEM, arXiv 2608.04746 (ages and perishability instructions as a reader baseline). LongMemEval, arXiv 2410.10813 (time-aware reading helps temporal questions). "Ground Truth First", arXiv 2607.21962 (expiry-driven confirmation listed as future work). STALE, arXiv 2605.06527 (implicit conflicts; excludes changes with no triggering observation). The full literature notes are in the team's earlier research plan and were not re-verified for this document.
