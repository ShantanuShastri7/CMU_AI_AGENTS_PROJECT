# Memory retention under a fixed budget

Prithiraj Bhuyan · Team handoff for the final report and poster · November 30, 2026

## Main finding

Keeping **upcoming and active plans** gave the best full-timeline score at both storage limits. On 100 held-out synthetic timelines, it beat active-only by **3 percentage points at 900 bytes** and **4 points at 2,400 bytes**. Both paired 95% confidence intervals include zero. The policy improved during-trip tool accuracy and historical recall at both limits. Durable recall was unchanged within each limit.

## 1. Question and method

**Question.** When the agent runs out of space, does keeping plans that have yet to start help it make the right decision later?

The retention policy runs when a new batch of facts pushes the store over its byte limit. It ranks whole fact-version chains, takes the ones that fit, and exposes only those chains to C2 retrieval at that point in the replay. Evicting a chain as a unit prevents an older record from resurfacing just because its correction or retraction was dropped. Within each priority group, the most recently observed chain comes first.

| Condition | What it keeps under pressure |
| --- | --- |
| `C2` | Full fact archive for the dates observed so far. The reader still has the same prompt limit. |
| `C2_recency` | Newest chains first. |
| `C2_active` | Chains with an active dated event first, then newer chains. |
| `C2_pending_active` | Active dated events first, then upcoming dated events, then newer chains. |

Protection requires an event with an extracted start and end date. A chain can be protected before the event starts without making that event applicable to a current question. C2 still checks dates when reading the retained chains. After an event ends it loses priority at the next compaction. It can still support a historical question if its chain survives.

The primary comparison, upcoming + active versus active-only at each limit, tests the added priority for plans that have yet to start. Recency measures what is gained from event-aware priority. Full-archive C2 shows what happens when the write-side storage cap is removed. The storage caps measure serialized UTF-8 bytes, including source quotes. Across all seven configurations, the shared C2 reader still had a 2,048-token memory allowance and the same retrieval settings. GLM 5.3 Flash on Fireworks extracted facts and answered probes. Comparable conditions used the same extracted facts. [Retention code](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/memory_canvas/memory.py) · [Shared configuration](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/configs/base.toml)

## 2. Data, runs, and scoring

The generator creates ten kinds of conversation timelines: advance notice, late memory pressure, short trips, cancellations, extensions, changed cities, overlapping plans, undated plans, returning home, and competition with durable facts. It generated two timelines per kind for development and ten for the held-out test. The splits use separate timeline IDs, dates, city and name pools, and different initial trip wording. They share the same ten scenario families.

| Run | Coverage | Purpose |
| --- | --- | --- |
| Live pilot | 3 timelines, 13 questions, 52 completed condition–question evaluations | Check the pipeline and see whether storage policies changed real tool calls. |
| Completed development run, v3 | 20 timelines, 100 probes, 700 completed evaluations | Check extraction, eviction, scoring, and the run setup. |
| Held-out test, v3 | 100 timelines, 500 probes, 3,500 completed evaluations | Compare all seven configurations at the fixed budgets. |

Each development and test timeline has five probes: the tool decision before, during, and after the trip, plus one historical and one durable recall question. A tool decision is correct only if the agent picks the expected tool and, for a search, the expected city. The agent can call `clarify_location` when the city is unclear. The harness scores the call without running a restaurant search.

- **Full-timeline success** is the primary outcome. All three action probes must be correct. The denominator is 100 timelines per test configuration.
- **Tool accuracy** is reported overall across 300 probes and by phase across 100 probes per phase. Each recall metric also has 100 probes and uses normalized exact match for the city or name.
- **Stale calls** count matches to annotated old-city answers on 120 probes per test configuration. This measure captures a specific kind of wrong action.
- **Uncertainty** is estimated by pairing the two policies on each timeline and resampling those 100 timelines 2,000 times for a 95% interval.

[Dataset generator and scoring](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/memory_canvas/retention_suite.py)

## 3. Held-out results

| Storage cap | Policy | Full timeline | All tool probes | Before | During | After | Stale calls | Historical recall | Durable recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full archive | C2 full archive | 38% | 76.3% | 91% | 49% | 89% | 16/120 | 69% | 100% |
| 900 B | Recency | 45% | 80.3% | 98% | 49% | 94% | 4/120 | 11% | 43% |
| 900 B | Active only | 45% | 80.7% | 98% | 50% | 94% | 4/120 | 14% | 42% |
| 900 B | Upcoming + active | 48% | 82.3% | 98% | 54% | 95% | 4/120 | 22% | 42% |
| 2,400 B | Recency | 38% | 77.0% | 92% | 48% | 91% | 11/120 | 15% | 89% |
| 2,400 B | Active only | 39% | 77.7% | 92% | 50% | 91% | 11/120 | 17% | 89% |
| 2,400 B | Upcoming + active | 43% | 78.7% | 92% | 54% | 90% | 12/120 | 23% | 89% |

| Budget | Improved timelines | Regressed timelines | Unchanged | Net gain | 95% CI |
| --- | --- | --- | --- | --- | --- |
| 900 B | 6 | 3 | 91 | +3 pp | -3 to +9 pp |
| 2,400 B | 5 | 1 | 94 | +4 pp | +0 to +9 pp |

**During the trip**, upcoming + active improved from 50% to 54% compared with active-only at both storage limits. **Historical recall** improved from 14% to 22% at 900 bytes and from 17% to 23% at 2,400 bytes. **Durable recall** tied at 42% and 89%, respectively. The stale-call count was tied at 900 bytes and increased by one at 2,400 bytes.

The higher storage limit helped preserve durable facts. For upcoming + active, durable recall rose from 42% to 89%, full-timeline success fell from 48% to 43%, and stale calls increased from 4 to 12. Full-archive C2 had the strongest recall and the most annotated stale calls. These are observed trade-offs on this synthetic test set.

### Tool decisions by scenario

Each cell counts correct before, during, and after decisions across ten test timelines. This breakdown is descriptive.

| Scenario | 900 B active | 900 B upcoming + active | 2,400 B active | 2,400 B upcoming + active |
| --- | --- | --- | --- | --- |
| Advance notice | 20/30 | 20/30 | 20/30 | 20/30 |
| Cancelled | 30/30 | 29/30 | 27/30 | 27/30 |
| Changed city | 29/30 | 30/30 | 18/30 | 17/30 |
| Durable pressure | 20/30 | 21/30 | 20/30 | 21/30 |
| Extended | 26/30 | 26/30 | 27/30 | 27/30 |
| Late pressure | 19/30 | 20/30 | 21/30 | 21/30 |
| Overlapping | 30/30 | 29/30 | 30/30 | 29/30 |
| Returned home | 18/30 | 22/30 | 20/30 | 24/30 |
| Short trip | 20/30 | 20/30 | 20/30 | 20/30 |
| Undated | 30/30 | 30/30 | 30/30 | 30/30 |

[Full held-out results, including recency and full-archive scenario breakdowns](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/artifacts/retention-fireworks-v3/test-report.json)

## 4. Examples and failure cases

- **A plan survived long enough to use.** On `test-durable_pressure-02`, upcoming + active correctly searched Cincinnati during the trip at both caps. Active-only asked for clarification at both caps.
- **Overlapping plans still caused confusion.** On `test-overlapping-03`, upcoming + active searched Milwaukee at both caps, although the correct action was to ask for the city. Active-only got this timeline right.
- **Preserving a plan can preserve an outdated choice.** On `test-cancelled-07` at 900 bytes, upcoming + active searched Chicago after the user shortened the trip. Active-only correctly asked for the location.
- **Dates depend on extraction.** In the pilot, a separate departure-city record without an end date was still available as evidence after the trip. A date check on the main trip record cannot resolve every stale fact produced by extraction. The held-out run measures the whole pipeline, so it does not assign every error to retention.

## 5. Pilot, development, and what changed

In the live pilot, upcoming + active got 9 of 9 tool decisions right and active-only got 7 of 9. That small run exposed two issues: an exact-answer check could miss a correct city or name in a longer sentence, and undated location facts could persist after a trip. The later recall probes explicitly requested only the city or name.

Early development runs hit output limits. A profile that sent a reasoning-control option received HTTP 400 errors. The completed runs used a profile that retries cut-off responses with a larger output limit and stops on provider rejection. Those changes were fixed before the held-out run and applied to every condition.

| Storage cap | C2 full archive | Recency | Active only | Upcoming + active |
| --- | --- | --- | --- | --- |
| Full archive | 45% | — | — | — |
| 900 B | — | 35% | 45% | 70% |
| 2,400 B | — | 35% | 45% | 70% |

On development, the upcoming + active advantage over active-only was 25 points at both caps (95% CI −5 to +55 points). It shrank to 3–4 points on the held-out test. Use the held-out figures in the final report and poster. [Pilot summary](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/artifacts/retention-fireworks-glm53-flash-summary.json) · [Completed development report](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/artifacts/retention-fireworks-v3/development-report.json)

## 6. Storage and Fireworks usage

| Storage cap | Policy | Mean stored bytes | Mean reader input tokens | Probes after eviction |
| --- | --- | --- | --- | --- |
| Full archive | C2 full archive | 4,417 | 1,294 | 0/500 |
| 900 B | Recency | 681 | 493 | 499/500 |
| 900 B | Active only | 683 | 493 | 499/500 |
| 900 B | Upcoming + active | 691 | 490 | 499/500 |
| 2,400 B | Recency | 2,241 | 1,062 | 490/500 |
| 2,400 B | Active only | 2,244 | 1,063 | 490/500 |
| 2,400 B | Upcoming + active | 2,236 | 1,048 | 490/500 |

Mean stored bytes and mean reader input tokens are per probe. At 2,400 bytes, 490 of 500 probes per bounded policy still occurred after an eviction. The wider budget continued to put pressure on memory.

| Test stage | Physical API attempts | Reported input tokens | Reported output tokens |
| --- | --- | --- | --- |
| Full archive | 1,218 | 836,412 | 498,931 |
| 900 B | 564 | 272,140 | 56,813 |
| 2,400 B | 582 | 587,246 | 66,856 |

The held-out run logged **2,364 physical API attempts**, **1,695,798 reported input tokens**, and **622,600 reported output tokens**. Identical requests could be reused through the cache. The token figures describe reported usage rather than billed cost.

## 7. Team integration and limitations

This experiment addresses **which facts survive a storage cap**. The versioning experiment addresses **which record applies after an update**. The lifetime experiment addresses **when a fact may expire without an explicit update**. Our experiment used explicit dates and kept C2 versioning in every condition. A model–dataset comparison across the team’s separate experiments would require a shared evaluation.

For the report, use the seven-row results table and the paired contrasts. For the poster, use the active-only versus upcoming + active full-timeline comparison at both budgets. Keep the intervals with the point estimates. A concise caption is:

> Across 100 held-out synthetic timelines, protecting upcoming plans improved full-timeline tool accuracy from 45% to 48% at 900 bytes and from 39% to 43% at 2,400 bytes. Both paired 95% intervals include zero.

The study used one model and one replicate per condition. The test set is held out within the same synthetic scenario families. Recall uses exact match, and the stale-call metric only covers annotated wrong answers. Tests of other models, real conversation histories, and a combined policy that also predicts missing end dates are outside these results.

## 8. Reproduction and evidence

- **Branch and revision.** `feature/memory-retention`, run commit `2333aba`.
- **Test dataset SHA-256.** `1498d3ecba2939ae78e6493f6527117f1a2b40c8b8b0f915278d8155c5371788`.
- **Run code SHA-256.** `cef9bc990c939099444d033173b5eb03fc3db057ec27dce75a7d7ca22030a933`.
- **Archived files.** [Held-out results](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/artifacts/retention-fireworks-v3/test-report.json), [development results](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/artifacts/retention-fireworks-v3/development-report.json), and [branch findings](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/artifacts/retention-fireworks-v3/FINDINGS.md).
- **Raw output and cache.** The verified `retention-test-runs.zip` contains `runs/retention-fireworks-test-v3/` and `runs/retention-fireworks-test/requests.sqlite`, including the probe-level predictions and 2,364 cache entries.

From the project root with `FIREWORKS_API_KEY` set:

```bash
export FIREWORKS_MODEL=accounts/fireworks/models/glm-5p3-flash
bash scripts/run_retention_fireworks.sh test preview
bash scripts/run_retention_fireworks.sh test
```

The preview counts the work without API calls. The test command runs full-archive C2 and then both capped stages. It writes the combined report to `runs/retention-fireworks-test-v3/report.json`. [Runner](https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT/blob/feature/memory-retention/scripts/run_retention_fireworks.sh)
