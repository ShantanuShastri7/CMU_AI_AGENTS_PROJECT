# Commands for the versioned memory experiments

Run the harness from your Mac terminal. Your Mac downloads the data, builds the memory views, selects versions, scores lexical answers, and saves results. The chosen inference service runs the extractor and answering model. Every condition uses the same service and model configuration.

The supplied workflow uses Sail for extraction and answering, and Fireworks for judging. It runs Raw RAG and C0–C3 on 100 FactConsolidation questions and 50 LongMemEval-S questions, following development checks. These are selected subsets; report their sizes explicitly. This completes the core experiments for your versioning contribution. Your teammate's lifetime method is a later integration, with separately named conditions.

## Faster continuation of the held out evaluation

The current research profile uses eight extraction workers and refills a slot whenever any original chunk finishes. Earlier scheduling waited for the oldest chunk in its window, which could leave workers idle while that chunk retried or split. Final facts are still assembled in source order. Models, prompts, normalization, recovery rules, chunk/output sizes, selected questions and the shared request cache are preserved. Concurrency and scheduler changes affect execution; no held-out answer labels were used to choose them.

Stop an old running `test-lme` process with Ctrl-C before switching. Existing checkpoint data stays in `.cache/canvas.sqlite`. Use the prepared new root because the harness code fingerprint and worker count changed:

```bash
export CANVAS_RUN_ROOT=runs/research-sail-v7
bash scripts/research.sh test-lme
```

The completed FactConsolidation evaluation has already been replayed under this root with network disabled: all 500 predictions, scores, reader inputs and logical usage match the v6 results, with zero physical API attempts. Its tables are available under `runs/research-sail-v7/test-facts/`; it is the same matched test set and must not be counted as another independent experiment. All 13,240 records in six completed LongMemEval development histories were also checked against the new scheduler and found identical using zero API attempts. `execution_transition.json` records provenance. Partial held-out extraction remains reusable from the same shared cache.

Monitor in a second terminal:

```bash
.venv/bin/python scripts/monitor_run.py runs/research-sail-v7/test-lme
```

The 500-attempt and 2,000,000-reserved-token limits remain shared by the whole invocation. Repeat the same `test-lme` command after a budget stop. Eight workers change simultaneous requests, not the invocation allowance. Real throughput depends on provider capacity and repair frequency; tests establish concurrency, cache compatibility and ordering, not a measured Sail speedup. The current suite has 91 passing offline tests, including a slow-first-chunk regression and eight-way concurrency bounds.

Once all 250 answers succeed, run separately:

```bash
bash scripts/research.sh judge-test
bash scripts/research.sh tables
```

Use the v7 root for both commands. The earlier v6 runs remain intact. The development history below describes the earlier four-worker execution configuration.

## Configure Sail and Fireworks

| Role | Platform | Configuration | Credentials |
|---|---|---|---|
| Extraction and answering for all conditions | Sail | `research.toml` extends `base.toml` | Existing A1 `.env`, using `OPENAI_*` |
| LongMemEval judge | Fireworks | `research_judge_fireworks.toml` | Project `.env`, using `FIREWORKS_*` |
| Data, memory policies, retrieval and analysis | Your Mac | The local Python harness | No inference credential needed for local work |

Your course email confirms that A1's API URL and key are Sail credentials. Reuse them; do not deploy a model or GPU for this workflow. To share a matched baseline with your teammate's DeepSeek reader, use the exact model version and generation settings they used. Merely using the same provider is insufficient.

Keep the default reader configuration in `configs/research.toml`:

```toml
extends = "base.toml"
```

The extractor initially inherits the Sail reader model. You can select another extractor during development, then freeze it across C0–C3. Your script and memory system continue running on your Mac.

The research profile explicitly sets Sail `reasoning_effort = "none"`, with a 1,024-token reader output allowance and the extractor's separate 2,048-token allowance. This prevents an implicit reasoning mode from using a small output budget before producing answer text. Keep reasoning mode fixed across the C conditions and record it when comparing with your teammate's runs. Fireworks judging retains its separate low-reasoning configuration.

Create Project `.env` for the Fireworks judge. This command preserves an existing file:

```bash
cp -n .env.example .env
open -e .env
```

Fill in `FIREWORKS_API_KEY` with your private key. The recommended `FIREWORKS_MODEL` is `accounts/fireworks/models/glm-5p3`, which Fireworks lists for [serverless inference](https://fireworks.ai/models/fireworks/glm-5p3). It is a different family from the Sail DeepSeek reader; a different provider alone would not make it an independent model. The judge profile sets low reasoning effort and a 4,096-token output allowance to leave room for a final yes/no answer. This is a starting configuration to validate on development data, not a guarantee of judge quality or account access. Do not leave the placeholder API key in place.

The harness calls the providers through OpenAI-compatible HTTP endpoints. Fireworks uses its inference API base and account-specific model IDs; see [Fireworks compatibility](https://docs.fireworks.ai/tools-sdks/openai-compatibility). The helper has no Modal deployment step.

The defaults require no exported routing variables. If an earlier terminal session exported provider overrides, either start a new terminal or explicitly select this plan:

```bash
export CANVAS_ENV_FILE=../A1/CMU_AI_Agents_A1/.env
export CANVAS_JUDGE_CONFIG=configs/research_judge_fireworks.toml
export CANVAS_JUDGE_ENV_FILE=.env
```

Sail and Fireworks credentials are loaded in separate CLI processes. Each role's configuration refers only to its provider's key names. Your A1 file is not modified or copied into the project.

## Set up the local environment

Run all commands from the project folder:

```bash
cd /Users/shantanushastri/Documents/Fall_26/AiAgents/Assignments/Project
bash scripts/research.sh setup
bash scripts/research.sh doctor
bash scripts/research.sh doctor-judge
```

`setup` installs the data dependencies with uv and runs the offline tests. Keep the resulting `uv.lock` for reproducibility. `doctor` checks Sail's reader/extractor configuration; `doctor-judge` checks Fireworks' judge configuration. Neither sends a model request or checks balances. To test one tiny Fireworks request before ingestion:

```bash
bash scripts/research.sh probe-judge
```

This is a paid format/endpoint check, with at most one uncached request and no automatic HTTP retries. It checks a synthetic yes/no question, not benchmark accuracy. A cached successful probe can be reused. An unexpected answer or truncation returns exit code 2; choose a suitable judge/reasoning setting on development data before proceeding.

The helper defaults to `../A1/CMU_AI_Agents_A1/.env` for the Sail reader and `.env` for the Fireworks judge. To use another Sail env file:

```bash
export CANVAS_ENV_FILE=/absolute/path/to/your/private.env
```

Environment exports override values loaded from a file. If you previously exported model or endpoint variables, make sure they belong to the intended provider. API keys stay in private env files or your shell; do not paste them into configs, messages, or the report.

## Prepare and freeze the data

```bash
bash scripts/research.sh prepare
```

This downloads the cleaned LongMemEval-S release and short FactConsolidation SH/MH sources. Each download resolves `main` to a concrete dataset revision and saves a provenance manifest. Existing prepared files are reused. The official short source naming is documented in [MemoryAgentBench's configuration](https://github.com/HUST-AI-HYZ/MemoryAgentBench/blob/main/configs/data_conf/Conflict_Resolution/Factconsolidation_sh_6k.yaml).

The split helper creates:

| Selection | Questions | Separation |
|---|---:|---|
| `facts-dev.json` | 10 | Development questions |
| `facts-test.json` | 100 | Different question IDs and texts; complete contexts can be shared with development |
| `lme-dev.json` | 6 | Development histories |
| `lme-test.json` | 50 | Histories disjoint from development |

Selections are under `data/prepared/selections/`. Sampling balances task categories where possible. Each question retains its full source history. The prepared FactConsolidation SH/MH histories have identical source contexts: its question split is not a split into independent users or histories. Describe that limitation and show per-context results. Gold answers and annotations are used for scoring, never memory construction.

The helper refuses to overwrite different existing selections. To change sample sizes before final evaluation, create a new selection directory explicitly, for example:

```bash
uv run python scripts/make_research_splits.py \
  --facts-dev 10 --facts-test 100 --lme-dev 6 --lme-test 100 \
  --output-dir data/prepared/selections-larger
export CANVAS_SELECTION_ROOT=data/prepared/selections-larger
export CANVAS_RUN_ROOT=runs/research-larger
```

Adjust sizes using development performance, available time, and previewed workload before inspecting held-out answers. If a release has insufficient eligible examples, the helper fails; choose a smaller predeclared sample or another documented context variant.

## Run development checks

```bash
bash scripts/research.sh smoke
```

This asks one FactConsolidation development question using Raw RAG, with no LLM fact extraction. Inspect `runs/research-v1/smoke/results.jsonl`: check for a complete answer, a lexical score, and reported or clearly estimated token usage. An incorrect answer is a useful diagnostic; an API error, empty response, or truncated answer needs investigation before continuing.

```bash
bash scripts/research.sh dev-facts
```

This runs Raw RAG and C0–C3 on the same 10 development questions: 50 logical answer generations, plus shared extraction. Inspect `dev-facts/stores/*.json` for source-grounded facts and consistent keys. Audit whether changed state is represented with `set`, whether events remain `add`, and whether C2 selects the intended version. Missing historical questions in this dataset are a reason to add LongMemEval, not proof that C1 equals C2 generally.

Next, test one complete LongMemEval history, then the six-question development selection:

```bash
bash scripts/research.sh probe-lme
bash scripts/research.sh dev-lme
```

The probe runs C0 and C2 for one question; `dev-lme` runs those conditions for all six questions. Check `stores/*.audit.json` for successful extraction, split/repair events and incomplete sources. Audit at least a small set of extracted facts against their original sessions. Quote validation establishes a source link; it does not guarantee that entity resolution or update interpretation is correct.

Extraction now repairs malformed JSON or unsupported quotes up to the configured limit and splits truncated chunks within a bounded depth. Validated chunks are cached with their logical extraction cost. Repeated invalid JSON/quote replies are removed from the request cache so later attempts can recover. A source that remains invalid fails visibly; its history is not treated as complete.

Use development runs to select reader/extractor models, prompts, output caps, and retrieval settings. The default memory cap uses a token estimate. For a claim about matched token budgets, configure the actual reader tokenizer as described in `README.md`; otherwise label the cap estimated and use returned API usage for actual reader-token comparisons.

## Configure and validate the judge

FactConsolidation uses automatic lexical scoring. LongMemEval needs an LLM judge; its accuracy stays null until judged. Download a trusted upstream checkout once:

```bash
bash scripts/research.sh setup-judge
```

This obtains the [official LongMemEval evaluator](https://github.com/xiaowu0162/LongMemEval/blob/main/src/evaluation/evaluate_qa.py) and prints its checkout revision. The harness loads its prompt function and records the evaluator source hash.

The judge runs through Fireworks, using Project `.env` and `configs/research_judge_fireworks.toml`. Audit its labels and keep the same model for all conditions. Check it on development examples:

```bash
bash scripts/research.sh judge-dev
```

Inspect the yes/no labels against your own reading of several answers. A malformed or truncated judgment stops the judge run. Check the model's reasoning mode and output cap on development data before retrying. Do not choose the judge based on which one favors C2 on the test set.

Using the official rubric with a Fireworks model is a different judge setting from published scores. Report the actual judge model. To configure another available compatible judge, create a private env file with these variable names:

```dotenv
CANVAS_JUDGE_BASE_URL=https://your-judge-service/v1
CANVAS_JUDGE_API_KEY=your-private-key
CANVAS_JUDGE_MODEL=your-available-judge-model
```

Then select it before judging:

```bash
export CANVAS_JUDGE_CONFIG=configs/research_judge.toml
export CANVAS_JUDGE_ENV_FILE=/absolute/path/to/private-judge.env
```

Keep the judge fixed for all compared methods. Choose an instruction model that can return a complete yes/no answer within its configured allowance; reasoning models may require explicit provider-specific settings. Check those in the judge development run.

## Freeze settings and run the held out experiments

Before this stage, preserve the prepared data, selections, configs, code, environment lockfile, and model identities. Finish prompt and model decisions using development examples. Changing these after looking at held-out results turns those examples into development data.

Preview the uncached workload before submitting final runs:

```bash
bash scripts/research.sh preview-facts
bash scripts/research.sh preview-lme
```

The previews count answer generations and original extraction chunks. They exclude recovery calls, judge calls and billing discounts. LongMemEval ingestion may dominate runtime and tokens. Estimate the practical cost from development usage and elapsed time; credits have not been priced or checked automatically.

Run FactConsolidation first:

```bash
bash scripts/research.sh test-facts
```

Then LongMemEval and its judge:

```bash
bash scripts/research.sh test-lme
bash scripts/research.sh judge-test
```

The default held-out workloads are:

| Dataset | Conditions | Logical answer generations | Judge calls before cache reuse |
|---|---|---:|---:|
| FactConsolidation, 100 questions | Raw RAG, C0, C1, C2, C3 | 500 | 0 |
| LongMemEval-S, 50 questions | Raw RAG, C0, C1, C2, C3 | 250 | Up to 250 |

Extraction adds model calls and is shared physically across conditions. Each fact condition is still charged its own logical ingestion cost in the summaries. Identical ingestion streams under different dataset history labels share that cost across their selected questions; the current FactConsolidation development split has one stream serving ten questions. Using identical selected questions for C0–C3 keeps that amortization comparable. No training is involved.

Compare C2–C0 for version-aware selection, C2–C1 for archive access, and C2–C3 for compact version selection. Inspect temporal and knowledge-update results separately. A current-state-only result cannot establish a benefit from retaining historical versions.

## Recorded development setup before the scheduler improvement

The `v5/probe-lme` completed both answers after 5,410 seconds (about 90 minutes). It produced 2,409 extracted facts and 7 unresolved source excerpts; excerpts cover 3,135 of 502,541 source characters (0.62%). Both reader answers were "I don't know." Development failure analysis found the relevant duration facts in the saved store, but the shared BM25 tokenizer treated snake_case attributes as single tokens and omitted them from retrieval. This is pipeline completion, not evidence of answer accuracy or a C2 improvement.

The tokenizer now decomposes underscores and letter/digit boundaries in both queries and documents. The rule applies to every condition, including Raw RAG, and uses no answer labels or entity-specific mappings. Offline retrieval now includes the saved duration records for this development example; new reader accuracy remains unmeasured. Semantic relation aliases beyond the conservative key-normalization rules remain a limitation.

The v6 research profile used `extraction_workers = 4`. Up to four independent original chunks were processed concurrently, with recursive repairs confined to their worker. Facts are assembled in original source order so version ordinals remain stable. SQLite access, API-attempt counts, token reservations and usage updates are synchronized. The 500-attempt/2,000,000-reserved-token limits remain shared by the whole invocation. Pending work is cancelled on failure; in-flight requests may finish and checkpoint before exit. Basic profiles default to one worker. The completed v6 development run logged 226.3 minutes across five invocations with cache reuse. This is an observed workload duration, not a controlled concurrency speed benchmark.

A network-disabled check loaded all 2,416 records from the completed `v5` history with four workers, zero physical API attempts and exactly identical fact records. Worker count is recorded in the config/manifest but does not change extraction request/cache identity. Existing extraction prompts, models, chunk sizes, output caps and the declared source-excerpt policy are preserved. The new retrieval changes reader inputs, so answer requests can require fresh inference.

Use a fresh root for the code/config changes and rerun only the probe first:

```bash
export CANVAS_RUN_ROOT=runs/research-sail-v6
bash scripts/research.sh probe-lme
```

Expect two successful answers. `scored_records: 0` remains expected until judging. The completed history is cached; this probe should reuse ingestion and generate answers from the revised retrieved views. To install the official evaluator (once) and judge the two probe answers through Fireworks:

```bash
bash scripts/research.sh setup-judge
bash scripts/research.sh judge-probe
```

`setup-judge` downloads code without inference. `judge-probe` makes paid judge requests as needed and writes `probe-lme/judgments.jsonl`, `table.json` and `table.csv`. Inspect answers, retrieved contexts and judge labels before scaling. Then run development commands separately:

```bash
bash scripts/research.sh dev-facts
bash scripts/research.sh dev-lme
bash scripts/research.sh judge-dev
```

If an invocation stops at its budget, inspect its output and repeat the same command to resume. Keep the same root and frozen selections. Before held-out runs, review development results and freeze settings. Later phases remain `preview-facts`, `preview-lme`, `test-facts`, `test-lme`, `judge-test` and `tables`.

## Common ingestion and recovery policy

The research profile declares `extraction_failure_policy = "source_excerpt"`. After bounded validation repairs and splitting, a repeatedly invalid leaf is retained verbatim as explicitly unresolved source evidence. The model's unsupported propositions are rejected. JSON `scope: null` denotes an unspecified optional scope. Network, credential and invocation-budget failures still propagate. Basic profiles default to `extraction_failure_policy = "error"` for strict experiments.

C0–C3 share the resulting hybrid store. Each unresolved passage has its observation timestamp, an `add` operation, a distinct passage key and `record_type = "source_excerpt"`. Reader views label it `unresolved_source`; version selection cannot resolve its internal claims. No semantic relation, effective date or expiry is inferred for that passage. Policy-specific caches keep fallback-containing chunks out of strict runs and allow reuse of earlier strictly validated chunks. Raw RAG reads original source chunks without fact extraction.

Inspect `extraction_quality` in `stores/*.json`, including extracted-fact counts, source-excerpt counts and the fraction of source characters retained as unresolved passages. Summaries export `mean_source_excerpt_fraction_characters` and stored/retained excerpt counts. Report these diagnostics and analyze whether unresolved evidence dominates a result. The summary fraction is averaged over successful questions, not independent histories. Store audits retain recovery events; `[extract]` progress lines include failure reasons and write `extraction-progress.jsonl`. With multiple workers, progress lines interleave while final fact ordinals retain source order.

## Monitor a running experiment

Open a second terminal in the Project directory, leaving the experiment terminal running:

```bash
.venv/bin/python scripts/monitor_run.py runs/research-sail-v7/test-lme
```

Replace the path with the actual run directory. The monitor refreshes every five seconds and shows successful/error answer counts by condition, completed unique original-chunk extraction checkpoints, and shared-cache activity. It reads the run manifest and opens SQLite in read-only mode; it does not call either provider or change the experiment. Ctrl-C in the monitor terminal stops monitoring only.

The harness constructs memory before answering each history, so the original terminal may be quiet before its first answer row. A split chunk can still be processing children before its original-chunk checkpoint completes. Cache checkpoints can also come from earlier runs. Answer percentages do not include ingestion work. For a one-time snapshot, append `--once`; pass `--data path/to/canonical.jsonl` for a dataset not inferred from the standard run name.

Check the Sail dashboard for request activity, tokens and spend during `dev-facts`. Fireworks is used only when a judge phase is explicitly invoked. The monitor's shared-cache activity indicator is not a billing ledger or a run-specific API request count.

## Resume several budget limited invocations automatically

An optional continuation wrapper runs an existing generation phase for an explicit number of invocations. Finish or interrupt any manually running experiment before using it. The wrapper prevents a second wrapper for the same run, but a manually launched `research.sh` process does not take that lock.

```bash
.venv/bin/python scripts/continue_research.py test-lme \
  --run-root runs/research-sail-v7 \
  --max-invocations 4
```

This command permits at most four new invocations. With the recorded profile, that is at most 2,000 new physical API attempts and 8,000,000 estimated reserved tokens in total. It may finish sooner if all 250 answers complete. It stops after the configured batch count, on answer errors, on a non-budget command failure, or on Ctrl-C. Token reservations are conservative guardrails rather than a dollar-cost estimate or elapsed-time limit.

Automatic resumption requires exit code 2 plus a newly written `budget_exhausted` invocation record and no answer errors. An old budget log cannot cause a startup/configuration failure to loop. Models, prompts, sample IDs, recovery policy and the per-invocation budget remain unchanged. The wrapper starts no background service and performs no judging. Existing answers and checkpoints remain reusable. Run the wrapper again explicitly for another bounded block; use `--max-invocations 1` for one ordinary invocation.

This helper is outside the `memory_canvas` package and does not change the run's harness fingerprint. Continue using the v7 root. After all answers complete, run `judge-test` and `tables` separately.

## Resume an incomplete run

Each reader invocation permits 500 physical API attempts and 2,000,000 estimated reserved tokens, including HTTP retries. These are per-invocation guardrails, not dollar limits. A large run can stop with exit code 2 before finishing. Read its error rows, extraction audits and `invocations.jsonl`, then repeat the same phase to resume, for example:

```bash
bash scripts/research.sh test-lme
```

The helper retries existing error rows and reuses successful answers and validated extraction chunks. It does not automatically loop and spend another invocation's budget. Do not change the code, profile, dataset, or selected IDs to resume a frozen run. After a deliberate configuration/code/model change during development, use a new run root:

```bash
export CANVAS_RUN_ROOT=runs/research-v2
```

Identical cached requests can still be reused. If model weights change behind an unchanged served alias, change the appropriate model's `cache_namespace` too. To judge a partially generated run, use a separate judgment filename or finish generation first: the judge manifest binds its output to the exact predictions being judged.

## Export the tables and report your contribution

```bash
bash scripts/research.sh tables
```

The command checks complete generation and scoring coverage. Final outputs are:

```text
runs/research-v1/test-facts/table.csv
runs/research-v1/test-facts/table.json
runs/research-v1/test-lme/table.csv
runs/research-v1/test-lme/table.json
```

JSON includes paired contrasts and per-history/per-context scores, plus unique context and ingestion-stream counts. A single context receives no context-bootstrap confidence interval. CSV includes condition/category accuracy, reader input/output tokens, amortized system input/output tokens, storage diagnostics and truncation counts. Keep extraction audits, manifests, raw predictions and judge labels for failure analysis and reproduction.

Report the selected dataset sizes, completed/scored counts, actual reader/extractor/judge models, retrieval cap and tokenizer/estimation method. Show input/output tokens separately, and distinguish logical method cost from shared physical expenditure. With only a few independent contexts, uncertainty estimates are weak; show per-context scores and representative failures. Standard adapters do not annotate stale answers, so a stale-answer-rate claim requires a separately documented annotation/audit.

Your contribution is evidence-based versioning and selection. The lifetime-only and combined conditions require your teammate's implementation and frozen derived-data protocol; they are not implemented by assigning a different meaning to C3.

## Optional EventQA comparison

Add this only after completing the two core datasets and their analysis. The upstream 64k source is `eventqa_65536`, as documented in its [configuration](https://github.com/HUST-AI-HYZ/MemoryAgentBench/blob/main/configs/data_conf/Accurate_Retrieval/EventQA/Eventqa_64k.yaml).

```bash
uv run python -m memory_canvas prepare --benchmark mab --split Accurate_Retrieval \
  --revision main --source-regex '^eventqa_65536$' --output data/prepared/eventqa64k.jsonl
uv run python -m memory_canvas sample --data data/prepared/eventqa64k.jsonl \
  --count 100 --seed 42 --output data/prepared/eventqa-test.json
uv run python -m memory_canvas preview --config configs/research_all.toml \
  --data data/prepared/eventqa64k.jsonl --selection data/prepared/eventqa-test.json
```

Set the reader env file for your chosen provider, then run and summarize:

```bash
# Default course reader; use .env for the Fireworks profile.
uv run python -m memory_canvas run --config configs/research_all.toml \
  --env-file ../A1/CMU_AI_Agents_A1/.env --data data/prepared/eventqa64k.jsonl \
  --selection data/prepared/eventqa-test.json --run-dir runs/research-v1/test-eventqa --retry-errors
uv run python -m memory_canvas summarize --run-dir runs/research-v1/test-eventqa \
  --output runs/research-v1/test-eventqa/table.json
```

This adds 500 logical answer generations plus ingestion, with lexical scoring. Describe it as your selected EventQA subset. Published paper scores remain external references unless model, preprocessing, questions and scoring are matched.
