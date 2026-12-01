# Additional combined ablations: priorities and frozen protocol

The report can stand on the completed studies. Do not hold it up for a large new experiment or present an unrun combined score as a result. The existing lifetime report already supplies a four-way versioning/lifetime comparison on Memora with two readers; repeating that table is not the missing experiment.

The main gap is **a matched evaluation across branches**. Shared names such as C2 do not make different readers, datasets, prompts, caps and judges comparable.

## 1. First priority: lifetime overlay on the frozen versioning tests

This directly answers Mingxi's request and creates a common-model comparison. Use `artifacts/versioning-final/` and its exact selections, histories, facts, plans and scorer. Match the saved baseline locally before making calls.

**Freeze before scoring:** lifetime predictor and its development fit, treatment of unknown dates and `add` records, source-versus-predicted date precedence, applicability semantics, and new variant output roots. Do not choose the predictor, hard/soft form, or threshold from held-out accuracy. Predictions must depend on allowed statement information and training/development data, not the gold answer or withheld update.

| Base policy | Existing control | New hard variant | New soft variant |
|---|---|---|---|
| C1 | Current snapshot | Snapshot + predicted expiry | Snapshot + uncertainty text |
| C2 | Selective archive | Archive + predicted expiry | Archive + uncertainty text |
| C3 | Version chains | Chains + predicted expiry | Chains + uncertainty text |

On the **50 dated LongMemEval histories**, this is 150 existing control answers plus **300 new answers** if both forms are run on all three policies. Count up to 300 new judge labels before cache reuse. Running only one predeclared form halves that new-reader count. Classification/type-readout costs are additional and must be previewed; do not perform a separate LLM duration prediction for all 111,047 facts without a budget plan. Reuse saved stores explicitly; the normal runner does not automatically read them as an extraction cache.

On **100 undated FactConsolidation questions**, a days-based predictor has no valid time origin. Leave it inactive and verify identical views locally. If the full request is unchanged, reuse its existing answer. Report this as an invariance/negative control, not evidence that a lifetime method improves undated facts. Do not invent dates or equate source ordinals with days. A genuinely sequence-based expiry method would be a separately motivated new method.

Keep original source-stated validity bounds/retractions authoritative. Record `predicted_valid_to`, predictor identity and provenance separately before rendering any hard/soft view. Do not treat a persistent historical event as a temporary current state merely because it is old. C1's discarded versions cannot be recovered by adding a date afterward; specify whether the adapter acts before or after snapshot formation and keep that choice fixed.

**Report:** paired overall accuracy differences, category/current/history splits, answer/abstention changes, reader and total logical tokens, physical calls and runtime. Bootstrap by the 50 histories. Inspect newest stated updates and historical questions as harm checks. These ordinary questions have no audited stale-value labels, so do not invent a stale-answer metric for them. The existing historical/as-of mode gap remains unless a new diagnostic explicitly exercises it.

This is a **new experiment on a previously analyzed test subset**, not a new untouched test set or a pre-registered original hypothesis. Label it follow-up analysis and do not repeatedly tune against its answers.

## 2. If time permits: one matched factorial trip experiment

Use **one reader/model endpoint**, one extractor, one prompt cap and a fresh frozen dataset. Do not compare Sail/Fireworks numbers as if only the memory method changed. Start with 20 development timelines, then freeze 100 fresh test timelines with opaque IDs. Use common extracted facts across every condition. Include explicit updates, future plans, silent temporary stays, durable facts, cancellations/overlaps and historical questions; benchmark-label assumptions must be documented.

Keep versioning at C2 and cross three factors:

| Factor | Off | On |
|---|---|---|
| Retention R | Full archive | Upcoming-plus-active chains, 2,400 bytes |
| Lifetime L | No predicted expiry | One frozen lifetime source/form |
| Reader H | Original action prompt | One frozen freshness hint naming clarification |

Run all **eight R × L × H cells** on the same histories. With 100 timelines and five probes each, that is **4,000 answer generations**, plus shared ingestion and any predictor calls/retries. This count assumes all five probes are generated in every cell. Tool and recall scoring is local; an LLM judge is not required for these exact-answer tasks. This jointly tests all four ideas because every cell includes versioned memory, but does **not** identify versioning's own factorial effect. A full additional C0/C2 factor would require 16 cells and 8,000 answers; that is optional, not the immediate priority.

Predeclare full-timeline success as primary. Report stale calls **and** unnecessary clarification, historical recall, durable recall, actual retained bytes, reader tokens, and per-scenario results. Pair comparisons and bootstrap by timeline, with a declared multiple-comparison family. Count ambiguous or truncated outputs consistently. A decrease in stale calls obtained only by always asking must not be called a correctness gain.

Keep E0/R0 retrieval fixed for this experiment unless you independently validate a replacement. E1+R1 failed historical/cancellation checks; switching it on silently would add another factor. If the small histories let K32 expose nearly everything, add a separately labeled wider-retrieval control to distinguish a policy effect from evidence exposure.

Predicted end dates should not automatically qualify a record for the retention policy's **explicit-date protection**. Otherwise turning on lifetime changes both read applicability and write retention. If that interaction is of interest, declare it as a separate factor. Preserve whole chains and tombstones, and trace which component removed each record.

## 3. Cheap diagnostic before either run: historical and cancellation consistency

Use a small **fresh** set of source-verified timelines, with expected record/view behavior written before running:

- A planned trip is cancelled under a paraphrased attribute or scope.
- A city changes while the original date window remains active.
- A historical question asks about a date different from the question's own date.
- A future plan must survive compaction without becoming current early.
- A predicted end passes without reviving an older overwritten value.
- A durable `add` event remains historically true after an unrelated state expires.

First inspect extraction/key grouping, retained chains, planner target time and serialized evidence without any reader calls. Use manually supplied facts for unit-level resolver checks, clearly labeling this oracle representation diagnostic rather than a benchmark score. If an extractor is evaluated, score its representation separately. This targets the exact harms already observed and may be more useful before a poster than another large aggregate run.

No experiment in this plan was executed during report integration. All reported completed results remain separate from these recommendations.
