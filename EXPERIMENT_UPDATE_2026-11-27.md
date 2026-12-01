# Versioned memory experiments and current results

Snapshot: November 27, 2026, 11:57 AM EST. Current matched experiment configuration: `runs/research-sail-v6`.

The FactConsolidation development experiment is complete. The proposed versioned canvas scored 8/10, versus 3/10 for append-only fact retrieval and 5/10 for Raw RAG. It tied the overwrite snapshot at 8/10. The one-question LongMemEval probe is complete and both tested conditions answered correctly. The six-question LongMemEval development experiment is still running and has no judged accuracy yet. These are development findings; held-out evaluation remains to be run.

**Research question.** Can a shared fact canvas retain earlier versions while selecting the facts appropriate to the question, improving answer accuracy and reducing the reader context? Explicit observed updates drive versioning. Predicting a fact's lifetime is a separate team contribution and has not been evaluated by these conditions.

**Conditions and comparisons.** All fact conditions receive the same ingestion artifacts and use the same reader model and prompt.

| Condition | Memory behavior | Comparison it supports |
|---|---|---|
| Raw RAG | Retrieves original source passages with BM25 | Reference without LLM fact extraction |
| C0 | Retains extracted facts and ranks them by relevance, without supersession filtering | Fact retrieval baseline |
| C1 | Exposes a current-value overwrite snapshot; discarded versions cannot be retrieved | Current-only memory baseline |
| C2 | Retains the archive and selects applicable state or historical records for the query | Proposed versioned canvas |
| C3 | Retains the same archive and sends version chains with statuses | Compare compact selection against exposing all retrieved versions |

The main ablations are C2 versus C0 for version-aware selection, C2 versus C1 for historical access, and C2 versus C3 for compact context selection. C1 is a deterministic logical snapshot built from the shared extracted artifact; these experiments do not measure the update latency of a separately implemented database.

**Experimental setup.** Extraction and answering run through Sail using `deepseek/deepseek-v4-flash-0731`. The harness and memory policies run on the local Mac. LongMemEval judging uses the upstream rubric through Fireworks model `accounts/fireworks/models/glm-5p3`; this differs from reproducing the original paper's full judge configuration.

The reader uses temperature 0, reasoning effort `none`, and a 1,024-token output allowance. The extractor uses the same served model with a 2,048-token output allowance. Retrieval selects up to eight keys or source passages and packs whole records within an estimated 2,048-token memory allowance. Full reader input also includes the question, instructions and metadata. Packing estimates text tokens using UTF-8 bytes divided by four; tables use returned provider usage. There is one replicate per condition and question. Memory is injected into the answering prompt; these runs use no agent-issued memory search calls. A rule-based planner chooses the temporal read mode.

Four extraction workers process independent chunks concurrently. Results are assembled in original source order so version ordinals remain stable. Each invocation shares one limit of 500 physical API attempts and 2,000,000 estimated reserved tokens. Repeating a budget-limited command resumes saved answers and extraction checkpoints.

**FactConsolidation development experiment.** MemoryAgentBench FactConsolidation supplies short synthetic histories containing conflicting updates. The frozen development selection has 10 questions: five single-hop and five multi-hop. All five conditions ran on identical question IDs, yielding 50 successful, scored answers. No answers were truncated and no source-excerpt fallback was needed.

The two SH/MH source labels have identical context and source sessions. They share one independent context, one ingestion stream and one set of 455 extracted facts. Conservative normalization changed the keys of 73 records, reducing 369 raw keys to 343 canonical keys. It merges clear relation aliases and redundant scopes while preserving original evidence.

| Condition | Correct | Substring accuracy | Mean reader input tokens | Mean logical total tokens per question |
|---|---:|---:|---:|---:|
| Raw RAG | 5/10 | 50% | 2,046.9 | 2,053.2 |
| C0 append only facts | 3/10 | 30% | 1,181.2 | 7,361.0 |
| C1 overwrite snapshot | 8/10 | 80% | 993.4 | 7,173.6 |
| C2 versioned canvas | 8/10 | 80% | 976.9 | 7,157.1 |
| C3 all versions with statuses | 7/10 | 70% | 1,282.9 | 7,462.8 |

Logical total tokens include ingestion, planning and answering input plus output. Shared extraction is amortized over the ten selected questions and charged logically to each fact method. This is a method-cost comparison, not a sum of new physical expenditure across conditions. The ingestion stream costs 21,255 input and 40,508 output tokens, or 6,176.3 tokens per question at this workload size.

C2 improves by 50 percentage points over C0 on this pilot. It uses 17.3% fewer reader input tokens than C0, 52.3% fewer than Raw RAG, and 23.9% fewer than C3. Total logical tokens remain higher than Raw RAG after including extraction. C2's logical archived store is 154,984 bytes, versus C1's 117,629-byte snapshot; the archive saves reader context relative to some controls while retaining more logical storage than overwriting.

C1 and C2 each answered all five single-hop questions and three of five multi-hop questions correctly. C0 answered three of five single-hop questions and none of the multi-hop questions. The C1/C2 tie means this current-state workload has not established an advantage from historical access. The C2/C3 difference is one question.

The benchmark scorer uses normalized substring matching. Raw RAG's strict exact-match diagnostic is 20%, versus 50% substring accuracy, so inspect its outputs before interpreting all five matches as equally strong answers. With one independent context, the harness omits a context-bootstrap confidence interval. These ten questions cannot establish generalization across users or contexts.

**LongMemEval probe.** The frozen probe uses one knowledge-update question from the six-question development selection, with a complete dated conversation history. It is part of that development set, not an additional independent test sample. The history contains 106 original extraction chunks and 502,541 source characters.

The question asks how long the user has used a Fitbit Charge 3. After the shared retrieval fix, both C0 and C2 answered `9 months`, matching the reference and receiving a positive Fireworks judgment. Each condition is therefore 1/1 on this probe, with no measured accuracy difference. Both the six-month and nine-month records were retrieved, and they still have different attribute keys. This example validates retrieval and reader reasoning over observation dates; it does not establish that the version resolver merged this particular update chain. Semantically equivalent relations represented by different keys remain a limitation.

| Probe statistic | Value |
|---|---:|
| Parsed fact records | 2,409 |
| Unresolved verbatim source passages | 7 |
| Source characters in unresolved passages | 3,135 / 502,541 or 0.62% |
| C0 reader input and output | 1,115 input and 4 output tokens |
| C2 reader input and output | 1,179 input and 4 output tokens |
| Unresolved passages included in either answer context | 0 |
| Initial serial run with cached prerequisites | 90.2 min and 395 physical API attempts |
| Revised probe using completed extraction | 3.53 seconds and 2 physical reader requests |

The original ingestion artifact carries a logical cost of 347,873 input and 400,219 output tokens over 419 extraction calls, including recovery. Its logical cost is retained in method summaries even when reused from cache. The revised probe's 3.53-second runtime demonstrates reuse of a completed extraction; it is not a cold-start four-worker speed benchmark. Judging produced two labels with one physical Fireworks request and one cached judgment; returned usage for the physical request was 118 input and 3 output tokens.

**LongMemEval development run in progress.** The frozen selection contains 6 questions from six disjoint histories. C0 and C2 each answer all six, for 12 planned records. At the snapshot, 4/12 answers are complete, covering 2 histories; no answer errors are recorded and no development answers have been judged. Extraction has completed or cached 393/632 unique original chunks (62.2%), including checkpoints reused from the probe or earlier attempts. Chunk progress and answer progress measure different stages: answers are generated after a full history is ingested.

Two closed invocations each reached the 500-request cap; the table below records their usage. The currently active invocation is excluded from those totals. A budget stop preserves completed work and is resumed with the same command. Current partial generations must not be reported as final development accuracy.

**Observed physical usage for completed invocations.** These rows include cache reuse and resumed extraction. They exclude Fireworks judging, earlier run directories and the unfinished active invocation. Elapsed time is the sum of logged invocation runtimes, not an end-to-end speed comparison between datasets.

| Current phase | Closed invocations | API attempts | Returned input tokens | Returned output tokens | Logged elapsed time |
|---|---:|---:|---:|---:|---:|
| dev-facts | 1 | 26 | 29,956 | 103 | 0.6 min |
| probe-lme | 1 | 2 | 2,294 | 8 | 0.1 min |
| dev-lme | 2 | 1,000 | 802,038 | 845,681 | 98.1 min |

Dollar spending has not been calculated from these token logs. Provider billing can differ by rates, discounts and requests without returned usage; use the account dashboards for actual charges.

**Development changes and lessons.** Earlier development exposed three harness issues. Inconsistent relation keys prevented some explicit updates from joining the same version chain; conservative shared normalization addressed clear aliases. Non-verbatim quotes or malformed optional fields could abort an entire history; bounded recovery now preserves a failing leaf as explicitly unresolved verbatim source evidence. Finally, snake_case attributes were indexed as single words, causing the first completed LongMemEval probe to answer `I don't know` despite relevant duration facts in its store; shared tokenization now splits underscores and letter/digit boundaries for queries and documents.

C0–C3 share the hybrid ingestion policy. Unresolved passages use their observation timestamp and are labeled `unresolved_source`; no semantic predicate, effective date or expiry is inferred for them. Version selection cannot resolve unparsed updates inside those passages. Stores and summaries record the fallback rate. Earlier experiments are development history and should not be pooled with the current matched results or described as controlled ablations isolating each engineering fix.

**Remaining experiments.** Finish the 12 LongMemEval development answers, judge them, and inspect category-level accuracy and failures. Then freeze settings and run the prepared held-out selections: 100 FactConsolidation questions and 50 LongMemEval-S questions, each across Raw RAG and C0–C3. Those held-out runs have not started under the current run root. FactConsolidation holds out questions while sharing its source context; LongMemEval holds out entire histories from development. Integrating the teammate's lifetime method requires separately named matched conditions.

The current implementation has passed 88 offline tests, including cache reuse, source-order equivalence under parallel extraction, shared invocation budgets, grounding recovery and retrieval tokenization. Offline test results describe implementation checks, not benchmark accuracy.

**Result artifacts.** Current results and provenance are saved locally under these paths. Run artifacts are excluded from Git by the repository ignore rules; teammates need copies or access to these outputs to inspect them.

- `runs/research-sail-v6/dev-facts/table.json` and `table.csv`: matched FactConsolidation results.
- `runs/research-sail-v6/probe-lme/table.json`, `results.jsonl` and `judgments.jsonl`: generated and judged probe answers.
- `runs/research-sail-v6/dev-lme/results.jsonl`, `extraction-progress.jsonl` and `invocations.jsonl`: partial development results and progress.
- Each run's `manifest.json` and `stores/`: configuration, models, selected IDs, extracted evidence and quality audits.
- `RUN_RESEARCH.md`: execution commands and protocol details.
