# Versioned Fact Canvas: Datasets, Baselines, and Three Ablations

Prepared November 17, 2026. This is an experimental plan; no benchmark runs or new scores have been produced.

## Recommendation

Use **FactConsolidation** for inexpensive factual-update evaluation, **LongMemEval-S (cleaned)** for conversational and historical questions, and **EventQA-64k** as an optional third dataset directly connecting your results to the uploaded paper. These are three task datasets from two benchmark suites.

Run three main memory configurations with the same answering model, plus one targeted context-selection variant. This supports three controlled ablation comparisons without training a model or reproducing every competing memory system.

**Research question:** Does a canvas that preserves fact versions and selects the version applicable to a question improve factual accuracy per token?

**Project scope:** evidence-backed fact updates, archived versions, historical queries, and compact context selection. Status changes follow observed updates or explicit validity dates. Age alone does not make a fact false.

## 1. Reusing paper baselines to save compute

### What you can reuse

- **Published aggregate scores:** cite them as *reported by the authors*. They provide external context without rerunning all competitors.
- **Released per-question predictions:** if obtainable, re-score them on your exact question IDs with the same evaluator. Verify model, data revision, prompts, context allowance, and metric before treating them as matched results.
- **Released preprocessing:** LongMemEval links precomputed key-expansion outputs and timestamped events. They may reduce preprocessing work after checking IDs and compatibility with the cleaned histories. They are auxiliary artifacts, not model-answer baselines. [LongMemEval repository, Index Expansion and Time-Aware Query Expansion](https://github.com/xiaowu0162/LongMemEval).

### What still needs a small matched run

**An aggregate paper score cannot replace your internal ablation controls.** A different model, subset, prompt, or memory allowance can change accuracy independently of versioning. Keep two result tables:

1. **External references:** published results, with their original models, dataset versions, and metrics.
2. **Our controlled experiment:** the same model and question IDs across the four configurations below.

I have not verified a downloadable set of per-question baseline answers for the exact uploaded-paper setting. Plan to reuse its published numbers for context and run inexpensive local controls, rather than assuming those answers are available.

### Concrete published references already available

The uploaded [ScrubJay-MEM paper](https://arxiv.org/abs/2608.04746), Tables 1 and 11, reports these **EventQA-64k** scores. Values are percentages, transcribed from the local PDF:

| Answering backbone | Memory/retrieval system | Exact match | Token F1 |
|---|---|---:|---:|
| `llama3.1:8b` | BM25 | 33.60 | 55.18 |
| `llama3.1:8b` | Contriever | 38.60 | 57.67 |
| `llama3.1:8b` | Mem0 | 36.00 | 58.92 |
| `llama3.1:8b` | ScrubJay-MEM | 41.00 | 61.58 |
| `qwen3:30b-instruct` | Contriever | 66.80 | 78.68 |
| `qwen3:30b-instruct` | ScrubJay-MEM | 58.20 | 72.82 |

These are **retrieval/memory-system results, not a question-only base LLM**. The larger-backbone rows also show why changing the answering model makes a comparison difficult. The paper's Appendix D reports fact-consolidation failures, making that dataset particularly relevant to your canvas. [Paper, Sections 4.1 and Appendices C–D](https://arxiv.org/abs/2608.04746).

Use the table only for the corresponding full setting and metric. A score on your 100-question subset must not be presented as directly beating the paper's full-set score. Do not infer token savings from accuracy tables that do not provide comparable token measurements.

## 2. The three recommended datasets

### Dataset 1 — MemoryAgentBench FactConsolidation

**Best for:** testing whether the canvas uses updated facts instead of superseded values.

- **Data:** [ai-hyz/MemoryAgentBench](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench).
- **Split:** `Conflict_Resolution`; select the FactConsolidation single-hop and multi-hop sources. Record the actual `metadata.source` values and context variants from the pinned release.
- **Code:** [official MemoryAgentBench repository](https://github.com/HUST-AI-HYZ/MemoryAgentBench).
- **Metric:** the current official mapping uses `substring_exact_match` for `fact_sh` and `fact_mh`. Keep the scorer unchanged for the headline score. [Metric definitions](https://github.com/HUST-AI-HYZ/MemoryAgentBench#-clarification-on-evaluation-metrics).

**Illustrative question:** an earlier fact assigns Project X to Alice; a later update assigns it to Bob. Who is responsible now?

**Suggested first evaluation:** 100 questions, approximately balanced across single-hop and multi-hop tasks if the selected release permits. Start with shorter available context variants and freeze all selected context/question IDs before evaluation. Ingest each selected context in full; sampling questions must not remove inconvenient updates from the input.

This is the cheapest starting point because answer scoring needs no LLM judge. Multiple questions share a context, so build its memory once. Use benchmark-defined update ordering; sequence numbers are not elapsed calendar time. Run configurations C0–C2 here. Use available version order without inventing calendar dates.

### Dataset 2 — LongMemEval-S, cleaned

**Best for:** checking current facts, historical reasoning, and whether rejecting stale information causes unnecessary abstention.

- **Data:** [cleaned release](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/tree/main).
- **File:** `longmemeval_s_cleaned.json`.
- **Code/scorer:** [official LongMemEval repository](https://github.com/xiaowu0162/LongMemEval).

It contains 500 questions with timestamped histories. Prioritize `knowledge-update` and `temporal-reasoning`, while retaining other types to detect collateral damage. Report overall and category-level judged accuracy. Include abstention cases; use source/evidence IDs only for evaluation. The official evaluator accepts JSONL records containing `question_id` and `hypothesis`. [Format and evaluator instructions](https://github.com/xiaowu0162/LongMemEval#-testing-your-system).

**Suggested first evaluation:** 20 development questions, then a disjoint 150-question held-out sample stratified by question type. Keep shared histories together if encountered. Freeze the sample and do not compare this subset directly to full-dataset published numbers.

Run C0–C2 on the full selected sample. Run the context-selection variant C3 on a fixed 50-question subset, balanced across current-state and historical/temporal questions where possible. Compare C3 with C2's results on those same 50 questions.

### Dataset 3 — MemoryAgentBench EventQA-64k

**Best for:** comparing with ScrubJay-MEM and checking whether preserved event history remains useful.

- **Data:** [MemoryAgentBench](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench).
- **Split:** `Accurate_Retrieval`; select the EventQA 64k source/context configuration.
- **Code/scorer:** [MemoryAgentBench](https://github.com/HUST-AI-HYZ/MemoryAgentBench).

The uploaded paper's setting uses five long contexts and 100 questions per context, totaling 500 queries. For direct paper comparison, reproduce its exact 64k selection and scoring. Otherwise describe the evaluation as your selected EventQA subset. [ScrubJay-MEM, Section 4.1](https://arxiv.org/abs/2608.04746).

**Suggested first evaluation:** 20 fixed questions from each of those five contexts, for 100 queries. Keep the full histories. Reuse the existing model and prompts without tuning on these test queries.

Report upstream substring exact match; add EM and token F1 if reproducing the paper's table. Do not label F1 as accuracy. These lexical metrics need no LLM judge. An event having happened in the past does not make it false: historical event recall should not discard a memory merely because it is old.

**If time is tight:** run Datasets 1 and 2 first. Add EventQA after those results are complete.

## 3. Canvas configurations supporting three ablations

Extract a common, query-independent fact stream with fields such as:

```text
entity, attribute, value, scope, source_id, observed_at,
valid_from, valid_to_if_known, version_id, supersedes_id
```

The same attribute may allow multiple simultaneous values. Treat a later statement as a replacement only when the evidence and scope support that interpretation. Distinguish observation time from the time a change actually took effect. Unknown boundaries remain unknown.

| ID | Configuration | Update and retrieval behavior |
|---|---|---|
| C0 | Append-only fact retrieval | Store all extracted facts and timestamps. Retrieve by relevance without suppressing superseded versions. |
| C1 | Latest-value overwrite | Keep only the latest supported value for each replaceable entity/attribute/scope key. Earlier values are unavailable. |
| C2 | Versioned canvas | Preserve previous versions and their source links. Retrieve the version applicable to the question's requested time; suppress superseded values for current-state questions. |
| C3 | Canvas with unfiltered version history | Keep C2's versioned store and retrieve the same candidate fact keys, but show their available version chains within the same context cap instead of selecting only the applicable versions. Keep status and source annotations. |

**C2 is the proposed system.** C0 and C1 are inexpensive controls; C3 tests whether filtering the canvas into a compact, question-specific context helps beyond maintaining a versioned store. No model training is required.

### Ablation 1 — Remove version-aware selection: C2 versus C0

- **Question:** does selecting applicable versions reduce stale answers beyond ordinary fact retrieval?
- **Change:** disable version resolution and applicability filtering while retaining the same extracted facts, timestamps, answering model, and relevance retriever.
- **Evaluate on:** FactConsolidation and LongMemEval knowledge-update questions.
- **Measure:** official answer accuracy; stale-answer rate on cases with an identifiable superseded answer; answer-input tokens.
- **Interpretation:** higher accuracy with fewer stale answers supports the selection policy. If it only uses more tokens, report the cost and benefit together.

### Ablation 2 — Remove archived versions: C2 versus C1

- **Question:** does preserving history provide value beyond a cheap latest-write-wins store?
- **Change:** discard superseded versions instead of retaining them; keep current-value resolution rules aligned.
- **Evaluate on:** LongMemEval temporal questions and EventQA historical questions. Report current-state questions separately.
- **Measure:** historical answer accuracy, current-state accuracy, stored tokens/bytes, and tokens supplied to the answering model.
- **Interpretation:** historical gains without damaging current-state accuracy support retaining versions. If C1 matches C2 on current-state tasks, acknowledge that overwrite is sufficient there. This is an important inexpensive baseline.

### Ablation 3 — Remove compact version selection: C2 versus C3

- **Question:** does selecting only the applicable versions improve accuracy or reduce reader tokens compared with passing version history to the LLM?
- **Change:** preserve the same version graph, update rules, relevance scores, candidate fact keys, and status labels. In C3, include available version chains instead of filtering to the versions applicable to the requested time. Use a fixed chain order and the same truncation rule and context cap.
- **Evaluate on:** the fixed 50-question LongMemEval subset. Include current-state and historical questions so the selector cannot succeed by always returning the newest value.
- **Measure:** official accuracy, stale answers, actual reader input tokens, and the number of relevant candidate records lost to context truncation.
- **Interpretation:** similar accuracy with fewer actual tokens supports compact selection. Better accuracy at the same saturated cap supports resistance to stale-context interference, but does not demonstrate token savings. If scores fall, inspect whether filtering removed needed historical evidence.

For each contrast, use the same extraction pipeline and cache, answering prompt/model, embeddings, output limit, and maximum retrieved-memory allowance. Query-time applicability selection is shared machinery; C1's inability to access discarded history is the intended difference.

## 4. Accuracy and token accounting

**Primary factual measure:** the dataset's official answer score. Token F1 and substring match are proxies for answer correctness, not exhaustive audits of every factual claim in a generated response.

| Metric | Definition |
|---|---|
| Answer accuracy | Correct answers divided by evaluated questions, using the frozen official scorer. |
| Stale-answer rate | Answers asserting an identifiable superseded value as current, divided by the eligible current-state questions. Preserve correct historical mentions. Audit a fixed sample if automatic labels are ambiguous. |
| Historical accuracy | Official correctness on the predeclared historical/temporal slice. |
| Answer-input tokens/query | Actual full reader input, including instructions, question, timestamps, version metadata, and retrieved content. |
| End-to-end tokens/query | Ingestion, version-update processing, model-assisted retrieval, and answering input/output tokens, amortized over the questions served by each history. |
| Storage size | Retained record count, serialized tokens, and/or bytes. Report separately from inference tokens. |

Use API usage fields or the deployed model's tokenizer. Log input and output tokens separately; include reasoning/output accounting where provided. Record evaluator tokens separately from system tokens. Cache hits can change billing without changing the logical amount of context processed, so distinguish token volume, cache usage, and dollar cost.

For a history serving N questions:

```text
amortized_system_tokens_per_query =
    (ingest_input + ingest_output + maintenance_input + maintenance_output) / N
    + mean(retrieval_input + retrieval_output + answer_input + answer_output)

token_saving_vs_C0 = 100 * (1 - tokens_method / tokens_C0)
```

Use the same selected questions/N when comparing methods. Count all answer calls and retries. A negative saving means the method costs more. Versioning can increase storage while reducing answering context, so neither benefit should be assumed.

Start with a common maximum of **2,048 retrieved-memory tokens** and the same output cap, unless the benchmark protocol requires otherwise. Do not pad short retrievals. Report actual use and truncation. For multi-hop tasks, check on development examples that this cap permits useful evidence; freeze any revision before final runs. If every method saturates the cap, report accuracy at that budget rather than claiming token savings.

## 5. Minimum-compute execution plan

1. **Pin data and code revisions.** Save selected history/question IDs, model version, prompts, and metric settings. The benchmark card and paper may refer to different revisions or metrics.
2. **Pilot on development data.** Tune only on the 20 LongMemEval development questions; keep final FactConsolidation/EventQA selections untouched by tuning.
3. **Extract facts once per unique history.** Exclude questions, answers, `has_answer`, evidence labels, and gold update metadata from ingestion. Expose only sessions available by the question's observation cutoff; a later report about an earlier event must not leak backward into an earlier query. Reuse the common fact stream for C0–C3 and cache any model-assisted update-resolution outputs.
4. **Build deterministic store variants locally.** Share update parsing where possible. For the causal comparison, keep common preprocessing consistent across configurations. Log any method-specific calls separately.
5. **Run C0–C2 on 150 LongMemEval questions:** 450 answer generations, plus judged evaluations. Then run C3 on the fixed 50-question subset: 50 more generations, paired with the existing C2 outputs for those IDs.
6. **Run C0–C2 on 100 FactConsolidation questions:** 300 generations; lexical scoring.
7. **Optionally run C0–C2 on 100 EventQA questions:** 300 more generations; lexical scoring.

The core plan therefore uses **800 held-out answer generations** (450 + 50 + 300), plus ingestion, development, and judging calls; the optional third dataset brings that to **1,100**. These are call counts, not a validated dollar or runtime estimate. One answer per question/configuration is enough for a first pass; use fixed sampling settings and avoid a broad model sweep.

Reusing extraction saves physical compute, but **do not record a method's logical ingestion cost as zero simply because another run populated the cache**. Report shared experimental expenditure separately from the cost each method would incur independently. Reuse identical reader responses and judge results only when the complete request and configuration are unchanged.

Use paired uncertainty estimates over independent histories/contexts. Many MemoryAgentBench questions share a context; hundreds of questions are not hundreds of independent histories. With few contexts, report per-context scores and acknowledge wide uncertainty.

## 6. What to put in the report

Keep externally reported scores separate from this table:

| Dataset / slice | Config | Official score | Stale-answer rate | Reader input tokens/query | End-to-end input/output tokens/query | Stored bytes |
|---|---|---:|---:|---:|---:|---:|
| LongMemEval-S main subset | C0 / C1 / C2 | To measure | To measure where labeled | To measure | To measure separately | To measure |
| LongMemEval-S paired 50-question subset | C2 / C3 | To measure | To measure where labeled | To measure | To measure separately | Same canvas store |
| FactConsolidation SH / MH | C0 / C1 / C2 | To measure | To measure where labeled | To measure | To measure separately | To measure |
| EventQA-64k subset, optional | C0 / C1 / C2 | To measure | N/A unless annotated | To measure | To measure separately | To measure |

**Strongest affordable result:** a matched comparison showing whether version-aware selection reduces stale answers, whether retaining history beats overwrite on past-state questions, and whether compact context selection improves accuracy or token usage compared with passing version chains. Published paper scores provide context; the controlled canvas configurations provide the evidence for your claims.
