# Final versioned memory benchmark results

Verified November 29, 2026, 08:15 AM EST. All 750 planned held-out generations succeeded and were scored: 500 FactConsolidation answers and 250 LongMemEval-S answers. No generation was truncated. These results cover the versioning branch of the project; the teammate's lifetime predictor and any combined condition remain separate.

The results support a narrow conclusion: version-aware selection improved this controlled fact-update workload, while retaining history did not deliver a general improvement on the conversational-memory subset. C2 led FactConsolidation at 45% but was one question ahead of C1. On LongMemEval, C2 scored 32%, matching Raw RAG and C3, below C0 at 34% and C1 at 38%. Total extraction cost dominated LongMemEval despite a smaller reader context than Raw RAG.

**Conditions and protocol.** Raw RAG ranks original source passages. C0 ranks extracted facts without supersession filtering. C1 exposes a logical current-value snapshot. C2 retains an archive and selects applicable state or historical records. C3 exposes retrieved version chains with statuses. All fact conditions share the ingestion artifacts, reader, planner, memory cap and selected question IDs. C1's candidate ranking uses its retained snapshot; C2/C3 rank archived keys, so C1/C2 differ in candidate ranking as well as retained history.

Reader and extractor: Sail `deepseek/deepseek-v4-flash-0731`, temperature 0, reasoning effort `none`, reader output cap 1,024 tokens and extractor output cap 2,048. FactConsolidation uses the local MemoryAgentBench normalized substring metric. LongMemEval uses its upstream judging prompt with Fireworks `accounts/fireworks/models/glm-5p3`, low reasoning effort and a 4,096-token output cap. These are this harness's matched results, rather than reproductions of the papers' complete systems.

Retrieval uses BM25, up to eight candidate keys or passages, and a 2,048-token estimated memory allowance; complete reader inputs also contain instructions and question metadata. The common tokenizer splits snake_case and letter/digit boundaries. A rule-based temporal planner uses question text/date. Memory is injected into the reader; these experiments use one replicate and no agent-issued memory-search calls. Eight extraction workers use completion-driven scheduling with source-order assembly. The initial held-out ingestion began under four workers; the execution transition retained the same model requests, recovery policy, source order and cache.

**Accuracy.** Each condition used identical questions within a dataset.

| Condition | FactConsolidation | LongMemEval-S |
|---|---:|---:|
| Raw RAG | 25/100 (25%) | 16/50 (32%) |
| C0 append only facts | 15/100 (15%) | 17/50 (34%) |
| C1 overwrite snapshot | 44/100 (44%) | 19/50 (38%) |
| C2 versioned canvas | 45/100 (45%) | 16/50 (32%) |
| C3 all versions with statuses | 41/100 (41%) | 16/50 (32%) |

FactConsolidation holds out 100 questions, split evenly between single-hop and multi-hop, from one exact source context shared by the two source labels. C2 scored 39/50 on single-hop and 6/50 on multi-hop. C1 scored 39/50 and 5/50 respectively. Thus, the observed 30-percentage-point gain over C0 is confined to this shared context, and the archive-versus-overwrite difference is one multi-hop question. No context-bootstrap interval can be estimated from one context.

LongMemEval holds out 50 histories from development, one question per history. Category samples contain eight or nine questions each. The earlier probe belongs to the development set and is excluded from these 50 held-out questions.

| Category | Raw RAG | C0 | C1 | C2 | C3 |
|---|---:|---:|---:|---:|---:|
| knowledge-update | 1/9 | 3/9 | 5/9 | 3/9 | 3/9 |
| multi-session | 2/9 | 2/9 | 2/9 | 2/9 | 2/9 |
| single-session-assistant | 8/8 | 6/8 | 6/8 | 6/8 | 6/8 |
| single-session-preference | 0/8 | 1/8 | 1/8 | 0/8 | 0/8 |
| single-session-user | 5/8 | 5/8 | 5/8 | 5/8 | 5/8 |
| temporal-reasoning | 0/8 | 0/8 | 0/8 | 0/8 | 0/8 |

All methods failed all eight temporal-reasoning questions. C2 also failed all eight preference questions. These are current harness results; they do not establish that versioned memory generally cannot solve those categories. Retrieval coverage, extraction fidelity, key consistency, planning and reader behavior need qualitative analysis.

**Paired uncertainty for LongMemEval.** The table uses the existing 2,000-resample context-bootstrap procedure, seed 42. Differences are percentage points of judged accuracy; positive values favor C2. All intervals include or touch zero.

| Comparison | Observed difference | Bootstrap 95% interval |
|---|---:|---:|
| C2 versus C0 append only facts | -2 pp | [-8, +4] pp |
| C2 versus C1 overwrite snapshot | -6 pp | [-14, +0] pp |
| C2 versus C3 all versions with statuses | +0 pp | [+0, +0] pp |
| C2 versus Raw RAG | +0 pp | [-12, +12] pp |

Against C0, C2 won one question, lost two and tied on 47. Against C1, C2 won none, lost three and tied on 47. C2 and C3 had identical correctness on all 50 questions and identical answer strings on 48. The degenerate C2/C3 interval reflects this sample's all-zero paired differences; it is not evidence of equivalence in other settings. These intervals do not capture reader/judge variation or uncertainty from using one model and one replicate.

**FactConsolidation token use.** Means are per selected question. Logical total tokens include ingestion, planning and reader input plus output. Shared ingestion is amortized over the 100 selected questions and charged to each fact method as a separate logical workload.

| Condition | Reader input | Reader output | Logical total tokens |
|---|---:|---:|---:|
| Raw RAG | 2,016.8 | 6.00 | 2,022.8 |
| C0 append only facts | 1,189.7 | 4.69 | 1,812.0 |
| C1 overwrite snapshot | 993.7 | 4.59 | 1,615.9 |
| C2 versioned canvas | 977.3 | 4.44 | 1,599.4 |
| C3 all versions with statuses | 1,292.7 | 4.35 | 1,914.6 |

C2 used 20.9% fewer logical total tokens than Raw RAG at this 100-question workload size. This token comparison includes extraction; dollar costs also depend on input/output rates and provider discounts. FactConsolidation needed no unresolved-source fallback. Its 455 shared fact records came from one ingestion stream, not two independent histories.

**LongMemEval token use.** Each selected history serves one question, so extraction has little opportunity to amortize across repeated reads.

| Condition | Reader input | Reader output | Logical total tokens |
|---|---:|---:|---:|
| Raw RAG | 2,026.0 | 8.22 | 2,034.2 |
| C0 append only facts | 1,529.8 | 8.84 | 778,017.3 |
| C1 overwrite snapshot | 1,621.1 | 8.80 | 778,108.6 |
| C2 versioned canvas | 1,565.3 | 6.82 | 778,050.9 |
| C3 all versions with statuses | 1,604.2 | 6.82 | 778,089.7 |

C2 reduced reader input by 22.7% relative to Raw RAG. Including ingestion, it used approximately 778,051 tokens per question versus 2,034, about 382.5 times as many. This experiment therefore does not support an end-to-end token-efficiency claim for the extracted canvas on one-query-per-history LongMemEval. Adding the four fact methods' logical ingestion charges would overcount shared physical expenditure.

**Extraction quality and actual request logs.** The 50 LongMemEval histories contain 24,744,275 source characters. Ingestion produced 111,047 parsed facts and 635 unresolved verbatim passages. Those passages cover 315,309 characters (1.27% of total source characters). The mean per-history fallback fraction is 1.28%. Failed quality checks trigger bounded repairs/splitting, then verbatim source retention; network and budget failures remain errors. Unresolved passages cannot participate in semantic update resolution, and their use varies by retrieved context.

Across logged held-out LongMemEval generation invocations in v6 and v7, there were 25,058 physical API attempts, 20,205,043 returned input tokens, 20,611,650 returned output tokens and 11.67 summed active invocation hours. This excludes development and wall-clock gaps between manually resumed invocations. Fireworks produced all 250 judgments using 91 physical requests and 159 cache hits. Dollar charges have not been computed from these logs. The v7 FactConsolidation evaluation is an identical cached replay of the v6 held-out results and must be counted only once.

**Representative LongMemEval failures.** Three questions were correct for C1 and incorrect for C2. In a meal-preparation preference question, C1 suggested a personalized quinoa-based meal while C2 abstained. In a rewards-threshold update question, C1 returned the reference value of 120 while C2 returned 300. These numbers belong to the benchmark history and are not guidance about a real rewards program. In a market-earnings question, C1 and Raw RAG returned the reference value of $420 while C2 abstained. These examples are diagnostic evidence for investigating retrieval and version-key behavior; the numerical results alone do not identify the cause of each failure.

**Claims supported by the runs.** Explicit state selection helped this controlled FactConsolidation context relative to append-only fact retrieval and Raw RAG. C2 offered a smaller reader context than Raw RAG on both datasets. The historical archive has not demonstrated a reliable accuracy advantage over the overwrite control. On LongMemEval, C1 had the highest observed accuracy, and ingestion overhead outweighed reader-token reductions. General improvements in factual accuracy, historical reasoning or total cost are not established by these experiments.

The main limitations are one FactConsolidation context, 50 LongMemEval histories, one served reader/extractor model, one judge, one replicate, approximate memory packing, conservative relation normalization, a limited temporal planner and hybrid fallback ingestion. Substring scoring should be audited for answers containing both old and new values. None of these final results should be tuned and rerun on the same held-out answers as if they remained untouched tests.

**Next work.** Preserve the frozen runs. Audit representative wins and losses using source passages, extracted keys, retained versions, retrieved contexts and judge labels. Inspect the reward-threshold and missing-evidence cases, and distinguish unsupported extraction, key mismatch, retrieval omission, incorrect temporal planning, reader error and judge disagreement. Report category sample sizes and paired uncertainty. Integrate the teammate's lifetime results only under explicitly matched question/model/scoring settings. Use the completed tables for the poster and ACL report, including limitations, ethical considerations and team contributions.

**Artifacts.** Main tables are `runs/research-sail-v7/test-facts/table.json` and `table.csv`, and `runs/research-sail-v7/test-lme/table.json` and `table.csv`. Each run retains its `manifest.json`, `results.jsonl`, `stores/` and invocation logs. LongMemEval additionally retains `judgments.jsonl` and the judge manifest. These local run artifacts are excluded from Git by repository rules; share appropriate copies with teammates and course staff alongside the report.
