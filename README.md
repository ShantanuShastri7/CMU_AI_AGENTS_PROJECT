# Versioned Fact Canvas experiment harness

The integrated four-person report is in [submission-artifacts/report-draft.md](submission-artifacts/report-draft.md), with [ACL source and compilation instructions](submission-artifacts/README.md). The [frozen versioning handoff](artifacts/versioning-final/README.md) includes the final selections, prepared data, fact stores, predictions, judgments and baseline summaries requested for lifetime integration. The [combined-ablation plan](submission-artifacts/COMBINED_ABLATION_PLAN.md) distinguishes optional follow-up runs from completed evidence. This snapshot preserves the original versioning implementation; the teammates' other implementations remain on their cited branches/working folders, not silently merged into this harness.

This implements **your fact-versioning project**: do explicit updates and archived fact versions improve answer accuracy or reduce context tokens? It keeps Mingxi's proposed prediction of memory lifetimes separate. It does not predict expiry, train a model, or silently treat old facts as false.

For the complete command sequence, provider configuration, held-out splits and final tables, follow [RUN_RESEARCH.md](RUN_RESEARCH.md). `bash scripts/research.sh help` lists the available phases. The research defaults use Sail through your existing A1 `.env` for extraction/answering, and Fireworks through Project `.env` for judging. Set `FIREWORKS_API_KEY` and `FIREWORKS_MODEL` in Project `.env`; choose a different underlying model from the reader. Run `doctor` for Sail, `doctor-judge` for Fireworks, and `probe-judge` for a tiny live judge-format check. The research helper starts no Modal deployments.

Start with automatic memory retrieval followed by context injection. A read-only `memory_search` tool mode is included as a separate experiment. The offline demo makes no provider calls. Mock scores verify implementation behavior; evaluate real models separately using the research workflow.

## Run the offline demo first

From this Project directory, with Python 3.11+:

```bash
python3 -m unittest discover -s tests -v
python3 -m memory_canvas run --config configs/demo.toml --data data/fixtures/demo.jsonl --run-dir runs/demo
python3 -m memory_canvas summarize --run-dir runs/demo --output runs/demo/table.json
python3 -m memory_canvas run --config configs/demo_tools.toml --data data/fixtures/demo.jsonl --run-dir runs/demo-tools
```

The demo uses seven synthetic questions, structured fixture facts, and a deterministic fake reader. It makes **zero external calls**. It verifies current/historical retrieval and the tool loop, not LLM performance. `table.csv` is written beside `table.json`. Repeating the exact run resumes it. After changing code or configuration, use a new run directory.

The core harness uses only the Python standard library. To download benchmark data:

```bash
uv sync --extra data
uv run python -m memory_canvas --help
```

Use `uv run python` instead of `python3` in subsequent commands when using that environment. Optional `uv sync --extra data --extra tokenizer` enables locally cached Hugging Face tokenizers. No GPU dependency is needed on your laptop. Runtime dependencies should be locked with your generated `uv.lock` before final experiments; the supplied extras are compatible ranges, not a fully pinned environment.

## How memory integrates

```mermaid
flowchart LR
    H[Timestamped source sessions] --> E[Shared fact extractor]
    E --> F[Cached facts with source quotes]
    F --> P[C0 / C1 / C2 / C3 policy]
    Q[Question and query date] --> R[Shared query planner]
    R --> P
    P --> V[Retrieve and pack memory]
    V --> L[Same answering LLM]
    Q --> L
    L --> S[Answer scorer and token logs]
```

**Writes happen during ingestion, outside the answering agent.** Only history text and source timestamps reach the extractor. The harness validates a verbatim supporting quote for each fact. Gold answers, `has_answer`, evidence-session labels, and MAB gold event metadata stay outside model inputs. A quote proves provenance, not that the extracted entity, replacement relation, or date is correct: audit those on development data.

**Reads default to injection.** Python chooses the memory view, inserts it into the reader's user message, and makes one answer request. This isolates your memory policy from tool-calling skill and avoids an extra model turn. All fact conditions share extracted facts, the reader prompt, query plan, key-candidate retriever, and memory cap; C1's ranking cannot use discarded versions.

**Tool mode is optional.** In `configs/tools.toml`, the reader can call:

```json
{"name":"memory_search","arguments":{"query":"Atlas owner","mode":"as_of","as_of":"2026-03-01T23:59:59+00:00"}}
```

The backend, observation cutoff and storage policy remain the same. Search cannot write memory. The default limit is two tool calls; each read has the configured memory allowance. Multiple reads may expose more total evidence than injection and incur repeated context tokens, so compare injection and tools separately with their actual token totals. The model may also answer without searching. Native function calling must be supported by the chosen model/server; the harness does not parse simulated tool calls from plain text.

**Recommendation:** complete C0–C3 with injection first. Then compare injection versus tools on a fixed subset using C2. Mixing tool access only into C2 would confound the main versioning comparison.

To implement another memory system, follow `MemoryBackend.retrieve` in `memory_canvas/memory.py`: return a `MemoryView` with packed text and audit counts. Keep ingestion independent of questions, and keep the reader/scorer unchanged. Dense retrieval, a graph database, learned entity resolution, and a graphical canvas are extension points; the initial implementation uses an inspectable local fact store and BM25.

## What each condition does

| Condition | Behavior | Purpose |
|---|---|---|
| C0 | Append-only facts; relevance ranking; no supersession filtering or status labels | Fact-retrieval control |
| C1 | Current-value snapshot; discarded exclusive versions unavailable for ranking/reads | Overwrite control |
| C2 | Archive versions; select applicable state or historical records | Proposed canvas |
| C3 | Same candidate keys and archive as C2; send version chains with statuses | Test compact version selection |
| raw_rag | BM25 over source-text chunks, without fact extraction | Inexpensive base memory benchmark |
| recent | Most recent available source chunks, within cap | Recent-context control |
| full_history | All available source text; fails if it exceeds model context | Long-context reference |
| no_memory | Question and date only | Diagnostic; often intentionally unanswerable |

Run **C2 versus C0**, **C2 versus C1**, and **C2 versus C3** for your three main ablations. `configs/base.toml` includes C0–C3 and raw RAG; `configs/baselines.toml` runs the four source/question baselines. Both use the same reader prompt and model.

The key is `(entity, attribute, scope)`, with conservative normalization shared across C0–C3. Attribute separators and clear aliases such as `citizen of`/`citizenship` are normalized; redundant scopes such as `current` or a repeated relation label are removed. Meaningful qualifiers such as `home`/`work` remain distinct. The rules are in `memory_canvas/normalization.py`; raw extracted fields, IDs and evidence quotes are preserved, and each store records a versioned normalization audit. `set` replaces exclusive state; `add` preserves events or simultaneous values; `retract` explicitly removes a value. Sequence order resolves undated MAB updates. `observed_at` controls what was known; `valid_from`/`valid_to` describe supported effective dates. End dates use half-open intervals. Retractions and expired newer states do not revive an older value.

Shared BM25 tokenization splits underscores and letter/digit boundaries in both queries and documents (for example, `device7_usage_duration` and `device 7 usage duration`). This keeps model-generated snake_case attributes searchable without answer-dependent query rewriting. It does not resolve semantic predicate aliases by itself.

C1 is implemented as a deterministic **logical overwrite snapshot** built from the shared fact artifact at each question's observation cutoff. It uses C2's current-state resolver, then exposes no discarded versions. This controls current-state semantics while testing archive access. Store-byte metrics describe logical retained records, not the physical disk use or update latency of an independently implemented database. Shared caches intentionally retain the full experimental artifact.

For C2/C3, candidate keys are ranked identically using all facts known by the question date. Whole JSON records are packed up to the same memory cap; chains are ordered by descending effective time/sequence within ranked keys. C3 can lose more records to the cap. `history` queries expose historical records in C2 too; C3 additionally provides applicability statuses. Point-in-time queries provide the clearest test of compact selection.

The default rule planner recognizes ISO-date cutoffs and common historical terms. It does not reliably resolve every natural-language date. `configs/llm_planner.toml` enables a cached question-only LLM planner shared across conditions; include its tokens in the comparison. Unresolved historical references use a history view rather than an invented date. Stable entity/attribute naming across independently extracted chunks is another known limitation to audit.

## Use your credits and assignment infrastructure

| Resource inspected | What carries over | How this harness uses it |
|---|---|---|
| A1 `CMU_AI_Agents_A1` | OpenAI-compatible client configuration, structured agent loop | `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`; optional native tool loop |
| A2 `CMU_AI_AGENTS_A2/infrastructure` | Protected Modal vLLM inference; Qwen service uses an L4 | `configs/modal_a2.toml`, served alias `qwen` |
| A3 `CMU_AI_AGENTS_A3/skyrl_tinker_modal` | Separate training and evaluation serving | Reuse an existing inference service only if useful; `TINKER_BASE_URL` is not chat inference |
| Fireworks | OpenAI-compatible chat inference | `configs/fireworks.toml` |

A2's Qwen service is smaller than A3's two-H100 evaluation deployment and is a sensible cheap development candidate. Check extraction quality before using a small coding model for final conversational memory evaluation. Use one fixed reader across conditions, and keep the extractor fixed even if it is a different model.

For a course/SAIL inference endpoint already configured in A1:

```bash
python3 -m memory_canvas doctor --config configs/base.toml --env-file ../A1/CMU_AI_Agents_A1/.env
```

This checks variables only. Your course email identifies A1's API settings as Sail credentials. Reuse that private env file for extraction and answering; live endpoint availability and balances must be checked separately.

For your existing A2 Modal Qwen service:

```bash
python3 -m memory_canvas doctor --config configs/modal_a2.toml --env-file ../A2/CMU_AI_AGENTS_A2/.env
```

The profile reads `GENERATION_QWEN_BASE_URL` and `GENERATION_API_KEY` from A2; it uses `qwen` unless `CANVAS_MODAL_MODEL` overrides it. Use the `/v1` API base; a full `/chat/completions` URL is also accepted. Your A2 service already requires Modal proxy authentication. Its combined bearer credential is supported; separate headers can be configured with `[models.reader.headers_env]`, mapping `Modal-Key` and `Modal-Secret` to environment-variable names. See [Modal proxy authentication](https://modal.com/docs/guide/webhook-proxy-auth).

This harness never deploys the service. If it is no longer deployed, use your existing A2 infrastructure deployment procedure deliberately; do not launch A3's training service for these experiments. An inference request may wake an existing scaled-to-zero Modal service and consume credits.

For Fireworks, create `.env` using `.env.example`, set your available model ID, then run:

```bash
python3 -m memory_canvas doctor --config configs/fireworks.toml --env-file .env
```

Its base is `https://api.fireworks.ai/inference/v1`; model availability is account-dependent. See [Fireworks compatibility documentation](https://docs.fireworks.ai/tools-sdks/openai-compatibility). Credit balance, inference eligibility, and deployed models have not been checked. `doctor` makes no network calls.

Credentials are read only from the explicit env file or exported variables. Exports take precedence. They are excluded from request-cache keys/logs; endpoint URLs must not embed credentials. Data, contexts and model outputs are saved locally in the cache and run directory. Keep those private if using private histories.

To use a different extractor or judge, create a TOML profile extending your provider profile, e.g.:

```toml
extends = "fireworks.toml"

[models.extractor]
copy_from = "reader"
model_env = "EXTRACTOR_MODEL"
max_tokens = 2048

[models.judge]
copy_from = "reader"
model_env = "JUDGE_MODEL"
max_tokens = 16
```

Set those environment variables and keep that profile fixed. All paths in `extends` are relative to the TOML file. Extraction uses JSON with verbatim supporting quotes. Invalid JSON/quotes receive bounded repairs and recursive splitting within configured limits. JSON `scope: null` denotes an unspecified optional scope. The basic profile uses `extraction_failure_policy = "error"`; unresolved chunks fail visibly. The research profile explicitly uses `"source_excerpt"`: after bounded validation recovery, an invalid leaf is retained verbatim with `record_type = "source_excerpt"` and reader status `unresolved_source`. It uses an `add` operation and its original observation timestamp; no semantic relation, effective date or expiry is inferred. The model's unsupported propositions are rejected. C0–C3 share the same hybrid ingestion; passages with unparsed internal updates cannot benefit from version resolution. Network and budget failures still propagate. Policy-specific caches prevent fallback records from entering strict runs and allow reuse of earlier strictly validated chunks. Cache checkpoints include logical recovery cost. Inspect `stores/*.audit.json` and the saved facts on development histories before scaling up. Report stores' `extraction_quality` diagnostics and the summary's unresolved-source character fraction and stored/retained excerpt counts. These distinguish parsed-fact evidence from source-passage fallback; averaging summary diagnostics over questions does not make the histories independent. Changes to chunk sizes or output caps require a new run directory. The research profile uses eight bounded extraction workers (basic profiles use one). A completed chunk immediately releases its slot for another original chunk, even while an earlier source chunk is still repairing. Results are buffered until they can be assembled in source order. Original chunks may complete out of order, but fact IDs and ordinals are assembled in source order. Cache access and invocation-wide token/API-attempt accounting are synchronized; worker count does not invalidate existing extraction checkpoints. Rate limits and chunk difficulty determine real speedup. Freeze the worker count with the rest of the configuration.

## Prepare the benchmarks

Downloads require internet access and the `data` extra. `--revision main` resolves to a concrete Hugging Face commit SHA and records it. For the final run, reuse that recorded SHA. Local JSON/JSONL input also works with `--input path` and records its file hash.

### FactConsolidation: start here

Inspect source names, then select the short single-hop/multi-hop variants:

```bash
python3 -m memory_canvas sources --benchmark mab --split Conflict_Resolution --revision main
python3 -m memory_canvas prepare --benchmark mab --split Conflict_Resolution --revision main --source-regex '^factconsolidation_(sh|mh)_6k$' --output data/prepared/fact6k.jsonl
python3 -m memory_canvas sample --data data/prepared/fact6k.jsonl --count 10 --output data/prepared/fact-pilot.json
```

Upstream's configuration confirms `factconsolidation_sh_6k`; inspect the pinned data before assuming variant availability. See [official configuration](https://github.com/HUST-AI-HYZ/MemoryAgentBench/blob/main/configs/data_conf/Conflict_Resolution/Factconsolidation_sh_6k.yaml). The source field distinguishes the hop/context variants. **Question sampling retains complete source contexts and all their updates.** For the actual held-out experiment, freeze 100 question IDs across SH/MH after a development-only pilot. Prefer separate context variants for development; queries sharing a context are not independent.

### LongMemEval-S, cleaned

```bash
python3 -m memory_canvas prepare --benchmark lme --revision main --output data/prepared/lme-s.jsonl
python3 -m memory_canvas sample --data data/prepared/lme-s.jsonl --count 20 --output data/prepared/lme-dev.json
python3 -m memory_canvas sample --data data/prepared/lme-s.jsonl --count 150 --exclude data/prepared/lme-dev.json --output data/prepared/lme-test.json
```

Sampling is seeded and stratified by question category where possible. `--exclude` removes all histories touched by the earlier selection, keeping development/test histories disjoint. If too few independent contexts remain, it fails instead of making a misleading split. Do not use the oracle-history release as the full-history baseline. The adapter supports native LongMemEval dates, removes gold turn annotations, and retains abstention questions. See the [official dataset and scoring instructions](https://github.com/xiaowu0162/LongMemEval).

### Optional EventQA-64k

```bash
python3 -m memory_canvas sources --benchmark mab --split Accurate_Retrieval --revision main
python3 -m memory_canvas prepare --benchmark mab --split Accurate_Retrieval --revision main --source-regex '^eventqa_65536$' --output data/prepared/eventqa64k.jsonl
python3 -m memory_canvas sample --data data/prepared/eventqa64k.jsonl --count 100 --output data/prepared/eventqa-test.json
```

The upstream 64k configuration uses **`eventqa_65536`**, not a source named `eventqa_64k`: [official configuration](https://github.com/HUST-AI-HYZ/MemoryAgentBench/blob/main/configs/data_conf/Accurate_Retrieval/EventQA/Eventqa_64k.yaml). The sampler balances question categories, not individual histories; inspect the manifest if you need exactly 20 questions per context to match your earlier plan. Save manually specified valid `question_ids` in the same manifest format for exact per-context counts.

## Preview, pilot, then expand

For the first live run, use the existing A1/course endpoint or substitute the Modal/Fireworks profile. Preview is offline and does not need credentials:

```bash
python3 -m memory_canvas preview --config configs/pilot.toml --data data/prepared/fact6k.jsonl --selection data/prepared/fact-pilot.json
python3 -m memory_canvas run --config configs/pilot.toml --env-file ../A1/CMU_AI_Agents_A1/.env --data data/prepared/fact6k.jsonl --selection data/prepared/fact-pilot.json --run-dir runs/fact-pilot
python3 -m memory_canvas summarize --run-dir runs/fact-pilot --output runs/fact-pilot/table.json
```

`pilot.toml` caps each invocation at 100 physical API attempts and 250,000 estimated reserved tokens, including retries. These are guardrails, not a dollar cap or a reliable tokenizer upper bound. Extraction can dominate cost: ten LongMemEval questions can require hundreds of source chunks. `preview` counts uncached ingestion calls; reducing questions does not shorten their histories. Budget exhaustion leaves the run incomplete with exit code 2. Resume with the same command; the per-invocation budget resets, completed requests are cached, and existing completed rows are skipped. Changing the budget/profile/code requires a new run directory but can reuse identical cached requests.

`run` skips existing errors by default. Fix a transient problem and use `--retry-errors`; configuration changes require a new run directory. Do not run simultaneous writers in one run directory. Cache reuse assumes the same model behind the endpoint; change `cache_namespace` and use a new directory if deployment weights change without a model-ID change.

After the pilot, freeze code, prompts, data revision, selection manifest, reader/extractor versions, tokenizer, retrieval cap and output cap. Run C0–C2 on the main set and C3 on the same set or a predeclared subset. Existing results are keyed by question/configuration/replicate. A separate C3-only run is fine, but compare it only against C2 on identical IDs. For end-to-end token comparisons across differently sized subsets, recompute both methods' ingestion amortization using the same selected questions per unique ingestion stream; their precomputed per-query ingestion costs otherwise use different denominators. Reader-only token comparisons need no such adjustment.

## Scoring and token accounting

For FactConsolidation/EventQA, the harness implements the upstream normalized substring-match function and max-over-reference semantics, with normalized EM/F1 diagnostics. It scores the entire concise answer without upstream `parse_output` preprocessing. The metric mapping is documented in [MemoryAgentBench](https://github.com/HUST-AI-HYZ/MemoryAgentBench#-clarification-on-evaluation-metrics); function semantics were checked against [its scoring utilities](https://github.com/HUST-AI-HYZ/MemoryAgentBench/blob/main/utils/eval_other_utils.py). Report these as local scores under your harness protocol unless you reproduce the upstream pipeline. Substring match can accept contradictory answers containing both values; manually audit such failures.

Native LongMemEval scores remain **null until judged**. Lexical diagnostics are not substituted for official accuracy. Export predictions for the authors' evaluator:

```bash
python3 -m memory_canvas export-lme --run-dir runs/lme-test --condition C2 --output runs/lme-test/C2.predictions.jsonl
```

The export has `question_id` and `hypothesis`. Use the original cleaned reference file and the upstream script's documented command; its supported judge-model setup differs from your credits. Alternatively use this harness's bounded provider client with the exact prompt function from a trusted, pinned upstream checkout:

```bash
python3 -m memory_canvas judge --config configs/research_judge_fireworks.toml --env-file .env --data data/prepared/lme-s.jsonl --run-dir runs/lme-test --upstream-evaluator /path/to/LongMemEval/src/evaluation/evaluate_qa.py --output runs/lme-test/judgments.jsonl
python3 -m memory_canvas summarize --run-dir runs/lme-test --judge-file runs/lme-test/judgments.jsonl --output runs/lme-test/table.json
```

This records the upstream source hash and judge identity. If you use a different judge from the paper, disclose it. The harness accepts only a complete yes/no judgment, slightly stricter than upstream's substring parser. Judge calls are cached and their usage is recorded separately from system costs. The judge requires its input dataset to match the run's histories and references; do not edit references between generation and judging.

Each run writes:

| File | Contents |
|---|---|
| `manifest.json` | Config/model identities, code/data hashes, selected IDs, planned coverage |
| `stores/*.json` | Full shared extracted facts, source quotes and logical ingestion usage |
| `results.jsonl` | Predictions, scores, plans, retained/dropped records, logical token use and errors |
| `invocations.jsonl` | Shared physical API attempts, returned usage, reservation estimates and cache hits |
| `extraction-progress.jsonl` | Timestamped chunk requests, cache hits, validation failures and splits, written during ingestion |
| `summary.json` / exported CSV | Coverage, accuracy, category/context scores, storage/context diagnostics |

Provider input/output usage takes precedence. Missing usage is estimated and flagged. Without a tokenizer, packing uses `ceil(UTF-8 bytes / 4)`, so call it an **estimated token allowance**; configure the reader's actual tokenizer before publishing matched-token results. Chat-template overhead is estimated even with exact text tokenization. Returned reader input tokens count the entire prompt, including metadata, tool schemas and repeated tool context. Provider completion usage may include reasoning tokens; no billing discounts or dollar amounts are inferred.

Logical end-to-end tokens charge every fact condition its own share of common extraction even when another condition populated the cache:

```text
tokens per query = ingestion-stream extraction tokens / selected questions sharing that stream
                 + shared planner tokens + all reader-call tokens
```

Each replicate represents a separate method workload and receives the same amortized ingestion charge. Raw-source baselines have zero LLM fact-extraction cost. Local index/storage computation is not a model-token cost. Extraction is precomputed for the selected histories; future-observed records are filtered before ranking and reading. Its full ingestion cost is conservatively charged even if an earlier query could not use some sessions. Physical shared expenditure remains separately visible; failed requests may be billed without returning usage, so successful-request usage is not a complete billing ledger.

Identical ordered sessions (including source IDs and observation dates) share an ingestion stream even when they have different dataset history labels. All selected questions across those labels enter the denominator. Context grouping for uncertainty ignores arbitrary source IDs but retains text, order and observation dates. Both groupings are recorded in the manifest. The prepared FactConsolidation SH/MH histories currently share one exact context and one ingestion stream.

Summary JSON/CSV reports successful/scored counts, not a fabricated score for missing generations. Check `all_planned_successful` and LongMemEval judge coverage before comparing methods. Paired contrasts use intersection question IDs and bootstrap exact-context groups. One context cannot support a context-bootstrap interval: the interval is omitted, with a diagnostic. Legacy runs without context accounting also omit intervals until regrouped. With few contexts, intervals remain weak evidence; show per-context results. `stale_mention_proxy` is populated only for separately annotated `stale_answers`, and needs an assertion/time audit before being reported as stale-answer rate. The standard benchmark adapters do not invent such labels.

For bounded automatic resumption of an existing run, use `.venv/bin/python scripts/continue_research.py test-lme --run-root runs/research-sail-v7 --max-invocations 4`. This permits up to four new 500-attempt invocations, stops on errors or completion, and leaves judging separate. Finish any manually running experiment before starting it. See `RUN_RESEARCH.md` for the exact limits and stop conditions.

## Relationship to the referred papers

The uploaded [ScrubJay-MEM paper](https://arxiv.org/abs/2608.04746) motivates fact-level episodic memory and an EventQA comparison. Its decay policy is not reproduced here; your contribution is explicit, evidence-based version selection. See `versioned_memory_ablation_plan.md` for its transcribed external-reference numbers and the planned contrasts. Keep those numbers separate from this harness's matched experiments. Published aggregates cannot replace C0/C1 controls with your model and selected questions, and no released per-question answer baseline for that exact setting has been verified.

[LongMemEval](https://arxiv.org/abs/2410.10813) motivates temporal/update/abstention evaluation; [MemoryAgentBench](https://arxiv.org/abs/2507.05257) supplies conflict-resolution and event-retrieval tests. This harness uses their data conventions and scoring interfaces, with its own fact schema and prompts. It is not a reproduction of every paper's complete system.

Suggested team split: one person audits extraction and keys, one owns version/update policies, one owns benchmark execution/scoring, and one owns analysis/token accounting. Everyone should inspect a shared set of failures and understand the complete pipeline.
