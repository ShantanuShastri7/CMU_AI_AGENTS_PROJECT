# Fireworks memory retention ablation

**Protecting upcoming plans produced a small gain in complete timelines at both storage budgets.** Upcoming + active beat active-only by 3 percentage points at 900 bytes and 4 points at 2,400 bytes. Both confidence intervals include zero. During-trip tool accuracy and historical recall improved at both budgets, while durable recall was tied within each budget.

## What we tested

- **Question.** Under a fixed memory allowance, does protecting explicitly dated upcoming plans help an agent use them at the right time?
- **Policies.** C2 with access to the full fact archive served as the reference. Three bounded policies shared C2 retrieval and date checks. Recency kept recent facts, active-only prioritized events already underway, and upcoming + active also prioritized future plans. The replays evicted entire fact-version chains when necessary to keep corrections and retractions consistent.
- **Controls.** GLM 5.3 Flash on Fireworks extracted the facts and answered probes. The policies shared the extracted facts, retrieval method, and prompt allowance. The two bounded storage limits were 900 and 2,400 serialized UTF-8 bytes, including stored source quotes.
- **Dataset.** The held-out evaluation used 100 synthetic timelines across ten scenario families, five probes per timeline, and seven configurations. Each timeline had three restaurant tool decisions (before, during and after), one historical recall question, and one durable recall question. All **3,500** evaluations finished, including the 500 reference evaluations and 1,500 at each budget. The dataset used the same scenario families as development with separate test timelines, dates, and city pools.
- **Scoring.** Tool decisions were scored by exact tool and expected city. Clarification was an explicit tool action. A full timeline requires all three action probes to be correct. Historical and durable recall used normalized exact match on responses asked to contain only a city or name. Stale calls are measured on the 120 action probes with annotated stale alternatives per configuration. Confidence intervals use paired bootstrap resampling by timeline.

[Held-out report](test-report.json) · [Suite generator and report code](../../memory_canvas/retention_suite.py)

## Held-out results

| Storage cap | Policy | Full timeline | All tool probes | Before | During | After | Stale calls | Historical recall | Durable recall |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Full archive | C2 | 38% | 76.3% | 91% | 49% | 89% | 16/120 | 69% | 100% |
| 900 bytes | Recency | 45% | 80.3% | 98% | 49% | 94% | 4/120 | 11% | 43% |
| 900 bytes | Active-only | 45% | 80.7% | 98% | 50% | 94% | 4/120 | 14% | 42% |
| 900 bytes | Upcoming + active | **48%** | **82.3%** | 98% | **54%** | 95% | 4/120 | 22% | 42% |
| 2,400 bytes | Recency | 38% | 77.0% | 92% | 48% | 91% | 11/120 | 15% | 89% |
| 2,400 bytes | Active-only | 39% | 77.7% | 92% | 50% | 91% | 11/120 | 17% | 89% |
| 2,400 bytes | Upcoming + active | **43%** | **78.7%** | 92% | **54%** | 90% | 12/120 | 23% | 89% |

Full-timeline, individual phase, and recall columns each have 100 trials per policy. All tool accuracy covers 300 probes per policy. The stale-call column counts an annotated wrong action, so other incorrect actions can also occur.

### What improved

- **Full-timeline success.** At 900 bytes, upcoming + active fixed six timelines and broke three compared with active-only, a net gain of **3 pp** (95% CI **−3 to +9 pp**). At 2,400 bytes it fixed five and broke one, a net gain of **4 pp** (95% CI **0 to +9 pp**).
- **Use during the trip.** Upcoming + active answered 54 of 100 during-trip probes correctly at each budget, up from 50 for active-only. For example, it correctly searched Cincinnati during one durable-pressure trip at both budgets. Active-only asked for clarification on that same probe.
- **Historical recall.** Upcoming + active gained **8 pp** at 900 bytes and **6 pp** at 2,400 bytes over active-only. Durable recall was **42%** for both policies at the tight budget and **89%** for both at the roomier budget.
- **Counterexamples.** On one overlapping-plan timeline, upcoming + active searched Milwaukee at both budgets when it should have asked for the city. At 900 bytes it also made a stale Chicago search on a shortened trip where active-only correctly clarified. Across the annotated probes, stale-call counts tied at 900 bytes and increased by one at 2,400 bytes.
- **Storage trade-off.** With upcoming + active, increasing the allowance brought durable recall from **42% to 89%** and raised historical recall from **22% to 23%**. Full-timeline success went from **48% to 43%**, while stale calls went from **4 to 12**. Full-archive C2 reached **100%** durable and **69%** historical recall, with **38%** full-timeline success and **16** stale calls. Even at 2,400 bytes, 490 of 500 probes per bounded condition occurred after at least one eviction.

## How the experiment evolved

1. **Live pilot.** On three timelines, upcoming + active got **9/9** tool decisions right, versus **7/9** for active-only. The pilot exposed overstrict text grading and stale location evidence from extracted facts such as a departure-city record without an end date.
2. **Development and recovery.** Early development runs exposed output truncation. A later profile that sent a reasoning-control option received HTTP 400 errors. The final profile removed that option, retries cut-off responses at a larger output limit, and stops a stage on request rejection. The completed development run had 20 timelines and an upcoming + active advantage of **25 pp** at both budgets (95% CI **−5 to +55 pp**).
3. **Held-out run.** The gains shrank to **3–4 pp** on 100 timelines. The held-out estimates are the ones to use in the project report.

[Pilot summary](../retention-fireworks-glm53-flash-summary.json) · [Completed development report](development-report.json)

## Interpretation and reproducibility

The held-out test suggests a modest improvement from keeping future plans through compaction. The study used one model, a synthetic dataset, and one replicate per configuration. Scenario examples help explain the differences. Generalization to real conversations and other models remains open. Exact-match recall may still miss correct answers embedded in extra text. End-to-end errors can also come from extraction, relevance ranking, or tool selection. The study isolated the retention-policy change across matched configurations and did not separately estimate those sources of error.

- **Run code.** Commit `2333aba` on `feature/memory-retention`.
- **Held-out dataset digest.** `1498d3ecba2939ae78e6493f6527117f1a2b40c8b8b0f915278d8155c5371788`.
- **Run code digest.** `cef9bc990c939099444d033173b5eb03fc3db057ec27dce75a7d7ca22030a933`.
- **Fireworks usage for the completed test stages.** 2,364 physical attempts with 1,695,798 reported input tokens and 622,600 reported output tokens. The request cache can serve identical requests across configurations. Reported token counts do not establish billed cost.
- **Reproduction.** Set `FIREWORKS_API_KEY` and `FIREWORKS_MODEL=accounts/fireworks/models/glm-5p3-flash`, then run `bash scripts/run_retention_fireworks.sh test` from the repository root. The run writes its local report under `runs/retention-fireworks-test-v3/`.

[Runner and setup instructions](../../README.md) · [Archived test report, including scenario breakdowns and usage](test-report.json)
