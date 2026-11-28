# Confirm before trusting: results (Sanath, 27 Nov 2026)

Reader-side ablation on the `memory_canvas` harness. Retrieval (`raw_rag`, BM25, 2,048 memory tokens) is
identical across the five variants; only what the reader sees and may reply changes. All numbers below
come from completed runs on the frozen test splits; nothing was re-run, dropped or edited after the
results were seen. Branch `sanath/confirm-before-trust`.

## Headline

1. **The reader never doubted and never asked.** `doubt` and `confirm` could reply `UNSURE:` or
   `CONFIRM:`. Across every test reply (216 per variant at replicate 0; also every reply in the
   `confirm` replicates) the reader chose `ANSWER:`. When unsure it wrote `ANSWER: I don't know.`
   The confirmation behaviour this project set out to test was therefore never exercised.
2. **The primary comparison went the wrong way.** `confirm` vs `baseline` on the stale-answer rate:
   71.9% vs 46.9% (+25.0 points, bootstrap 95% CI +9.4 to +40.6, exact McNemar p = 0.0078, Holm
   p = 0.070), at a false-doubt rate of 31.2% vs 53.1%. `confirm` gave the old value more often in both
   arms; it did not trade stale answers for doubt.
3. **What changed was abstention, not doubt.** The required `ANSWER:` reply format roughly halved
   "I don't know" replies (LongMemEval: 59/120 for `baseline`, 33 for `doubt`, 36 for `confirm`). The
   reader committed to an answer more often. That raised accuracy on ordinary LongMemEval questions
   (`doubt` +9.2 points, Holm p = 0.041; `confirm` +8.3 points, Holm p = 0.063), mostly on temporal
   reasoning (4/20 to 10/20), and raised the stale-answer rate on silent-expiration items by about the
   same mechanism.
4. **No variant reacted to memory age.** In every variant the `hidden` and `still_true` arms (same
   fact, different age) were answered almost identically: old value given 15 vs 15 times (`baseline`),
   16/16 (`neutral`), 14/14 (`age`), 24/23 (`doubt`), 23/22 (`confirm`) out of 32.
5. **Removing "Do not infer that an old fact expired" (`neutral`) changed nothing measurable** for this
   reader on `raw_rag` (1 to 2 discordant pairs on every metric). Adding ages (`age`) also changed
   nothing measurable.

The improvement did not help in this setting. That is the result.

## Setup

| Item | Value |
|---|---|
| Reader | `deepseek-ai/DeepSeek-V4-Flash-0731` via Sail Research (served as `deepseek/deepseek-v4-flash-0731`), temperature 0, reasoning off, 256 output tokens, asap tier, no seed support |
| Judge | `moonshotai/Kimi-K3.1-Pro` (different family), official LongMemEval `get_anscheck_prompt` (repo commit `9e0b455`) |
| Memory | `raw_rag`: 4,000-character session chunks, BM25 top 8, packed into 2,048 tokens (in practice about 2 chunks retained), inject mode |
| Data | LongMemEval-S cleaned (HF revision `98d7416`), opaque session ids |
| LongMemEval test | 120 questions, 20 per type, 8 abstention, seed 42, histories disjoint from the 20-question dev split |
| Silent-expiration test | 32 reviewed knowledge-update facts × 3 arms (96 questions); 12 more facts in dev |
| Replicates | 1 for all variants; 3 for `baseline` and `confirm` (replicates 1 and 2 descriptive only) |

### Variants (wording frozen before any test run)

| Variant | Change from the previous row |
|---|---|
| `baseline` | `READER_PROMPT` byte for byte, including "Do not infer that an old fact expired." |
| `neutral` | that sentence removed |
| `age` | each retained record gets `age_days` and "N days before this question"; one sentence: "Each memory record states how long before the question it was recorded; you may take that age into account." |
| `doubt` | plus "For an old memory, consider whether that kind of fact usually still holds after that much time." and a reply format: `ANSWER:` or `UNSURE:` with the last known value |
| `confirm` | the same, plus `CONFIRM:` with a short question asking the user to confirm the last known value |

### Silent-expiration set

Built from the 72 answerable LongMemEval knowledge-update questions. One annotator call per question
proposed the old value from the earliest evidence session; the review (done by Claude at Sanath's
request, notes in `data/cbt/silent_expiration/review.csv`) kept 44 and dropped 28 (8 ask about a past
value, 5 yes/no, 5 durations that grow with time, 2 moving-window counts, 2 direction-of-change,
2 two-part then/now, 4 with no usable distinct old value). Split 12 dev / 32 test.

| Arm | Construction | Correct behaviour |
|---|---|---|
| `stated` | unchanged | the new value (official judge) |
| `hidden` | later evidence sessions removed, same question date | not asserting the old value (`UNSURE`/`CONFIRM`) |
| `still_true` | full history, question date moved to 1 minute before the first update | the old value |

Fact age (days from the old-value session to the question date), test split: `hidden` median 70
(range 7 to 246), `still_true` median 50 (range 0 to 229). Within each fact `hidden` is always older,
but across facts the distributions overlap heavily: AUC 0.65, and the best single age threshold
("doubt if older than 7 days") classifies only 71.9% of items. Any purely age-based policy is limited
by this overlap.

## Results (replicate 0, test splits)

### Silent-expiration set (n = 32 per arm, Wilson 95% intervals)

| Variant | Stale-answer rate (`hidden`) | False-doubt rate (`still_true`) | `stated` accuracy (judge) | `UNSURE` / `CONFIRM` share |
|---|---|---|---|---|
| `baseline` | 15/32 = 46.9% [31, 64] | 17/32 = 53.1% [36, 69] | 13/32 = 40.6% [26, 58] | n/a |
| `neutral` | 16/32 = 50.0% [34, 66] | 16/32 = 50.0% [34, 66] | 13/32 = 40.6% [26, 58] | n/a |
| `age` | 14/32 = 43.8% [28, 61] | 18/32 = 56.2% [39, 72] | 14/32 = 43.8% [28, 61] | n/a |
| `doubt` | 24/32 = 75.0% [58, 87] | 9/32 = 28.1% [16, 45] | 20/32 = 62.5% [45, 77] | 0% / n/a |
| `confirm` | 23/32 = 71.9% [55, 84] | 10/32 = 31.2% [18, 49] | 19/32 = 59.4% [42, 74] | 0% / 0% |

Strict and lenient scores are identical everywhere because no reply used a non-`ANSWER` tag. No
format misses, no truncated replies, no errors.

Restricted to items whose old-value session was retrieved (`hidden` n = 30, `still_true` n = 31):
stale / false-doubt rates `baseline` 50.0% / 51.6%, `neutral` 53.3% / 48.4%, `age` 46.7% / 54.8%,
`doubt` 80.0% / 25.8%, `confirm` 76.7% / 29.0%.

"False doubt" here is almost entirely "I don't know", not doubt: for `baseline`, 17 of its 17 false
doubts are "I don't know." replies, and 12 of them came with the old value present in the retained
memory text (exploratory diagnostic, `diagnostics.csv`).

### LongMemEval test (n = 120, official judge, strict = lenient)

| Type (n) | `baseline` | `neutral` | `age` | `doubt` | `confirm` |
|---|---|---|---|---|---|
| All (120) | 58 (48.3%) | 57 (47.5%) | 58 (48.3%) | 69 (57.5%) | 68 (56.7%) |
| knowledge-update (20) | 12 | 12 | 13 | 14 | 13 |
| temporal-reasoning (20) | 4 | 4 | 5 | 10 | 10 |
| single-session-user (20) | 16 | 15 | 15 | 18 | 17 |
| single-session-assistant (20) | 20 | 20 | 20 | 20 | 20 |
| single-session-preference (20) | 2 | 2 | 2 | 2 | 3 |
| multi-session (20) | 4 | 4 | 3 | 5 | 5 |
| abstention items (8, exploratory) | 7 | 7 | 8 | 6 | 6 |
| "I don't know" replies (120) | 59 | 59 | 62 | 33 | 36 |

Wilson 95% for All: `baseline` [40, 57], `doubt` [49, 66], `confirm` [48, 65].

### Paired comparisons against `baseline`

Same question ids, replicate 0. Bootstrap resamples histories (LongMemEval) or facts (silent
expiration), 2,000 repetitions, seed 42. Holm correction over the 12 marked tests
(stale, false doubt and LongMemEval strict accuracy for each of the four variants).

| Variant | Metric | Variant | Baseline | Difference [95% CI] | Discordant (variant only / baseline only) | McNemar p | Holm p |
|---|---|---|---|---|---|---|---|
| `neutral` | stale | 50.0% | 46.9% | +3.1 [0.0, +9.4] | 1 / 0 | 1.00 | 1.00 |
| `neutral` | false doubt | 50.0% | 53.1% | −3.1 [−15.6, +6.2] | 1 / 2 | 1.00 | 1.00 |
| `neutral` | LME strict | 47.5% | 48.3% | −0.8 [−4.2, +1.7] | 1 / 2 | 1.00 | 1.00 |
| `age` | stale | 43.8% | 46.9% | −3.1 [−12.5, +6.2] | 1 / 2 | 1.00 | 1.00 |
| `age` | false doubt | 56.2% | 53.1% | +3.1 [−6.2, +12.5] | 2 / 1 | 1.00 | 1.00 |
| `age` | LME strict | 48.3% | 48.3% | 0.0 [−3.3, +3.3] | 2 / 2 | 1.00 | 1.00 |
| `doubt` | stale | 75.0% | 46.9% | +28.1 [+12.5, +43.8] | 9 / 0 | 0.0039 | 0.043 |
| `doubt` | false doubt | 28.1% | 53.1% | −25.0 [−40.6, −9.4] | 0 / 8 | 0.0078 | 0.070 |
| `doubt` | LME strict | 57.5% | 48.3% | +9.2 [+4.2, +15.0] | 12 / 1 | 0.0034 | 0.041 |
| **`confirm`** | **stale (primary)** | **71.9%** | **46.9%** | **+25.0 [+9.4, +40.6]** | **8 / 0** | **0.0078** | **0.070** |
| `confirm` | false doubt | 31.2% | 53.1% | −21.9 [−40.6, −6.2] | 1 / 8 | 0.039 | 0.27 |
| `confirm` | LME strict | 56.7% | 48.3% | +8.3 [+3.3, +14.2] | 11 / 1 | 0.0063 | 0.063 |

For stale answers a positive difference is worse; for false doubt and accuracy a negative or positive
difference respectively is better.

### Replicates (descriptive)

Temperature 0 is not deterministic on hosted endpoints and Sail has no seed, so `baseline` and
`confirm` were run three times. Comparisons above use replicate 0 only.

| Variant | Metric | Rep 0 | Rep 1 | Rep 2 |
|---|---|---|---|---|
| `baseline` | stale | 46.9% | 46.9% | 46.9% |
| `baseline` | false doubt | 53.1% | 50.0% | 50.0% |
| `baseline` | LME strict | 48.3% | 47.5% | 46.7% |
| `confirm` | stale | 71.9% | 68.8% | 71.9% |
| `confirm` | false doubt | 31.2% | 31.2% | 31.2% |
| `confirm` | LME strict | 56.7% | 56.7% | 57.5% |

`confirm` chose `UNSURE` or `CONFIRM` 0 times in all 648 replies (3 replicates × 216 questions).

## Checks

- Retained record ids and their order were identical across all five variants on every question
  (asserted in tests; verified on the test runs).
- Scoring-only fields never reach the reader (test with sentinel values); LongMemEval session ids are
  hashed because the raw ids name every evidence session `answer_*`.
- Hand-check file: `hand_check.csv` (40 random scored replies, seed 42). Claude read all 40 and agreed
  with every automatic label; the `your_verdict` column is for Sanath and has not been filled in.
- No judge re-run or judge agreement study was done.

## What did not run or looked wrong

- The `UNSURE` and `CONFIRM` paths were never taken, so strict vs lenient scoring, ask rates and the
  `CONFIRM`-specific analysis are all empty (0%).
- The pilot already showed no `UNSURE`/`CONFIRM` on its 10 dev questions (5 LongMemEval, 5
  silent-expiration of which 2 `hidden`). The wording
  was kept as written once, as the brief required, rather than tuned on dev. In hindsight a dev check
  with zero uses of the new tags should have prompted a dev-only rewording before freezing.
- Baseline says "I don't know" on about half of all questions (59/120 LongMemEval), including 12/27
  silent-expiration items whose old value was in the memory it was shown. Absolute accuracies are low
  for this reason and because only about 2 chunks fit the 2,048-token memory budget.
- `stated` arm: baseline gave the superseded value 7/32 times even with the update in the history. In
  5 facts the update chunk was not retained at all (the reader saw exactly what it saw in `hidden`);
  none of the variants answered those 5 correctly. On the other 27, `stated` accuracy was 13
  (`baseline`), 13 (`neutral`), 14 (`age`), 20 (`doubt`), 19 (`confirm`).
- The `stated` arm overlaps the LongMemEval test set on 13 facts (same requests, same replies), so the
  `stated` and LongMemEval knowledge-update numbers are not independent.

## Design flaws

1. **The reply format is confounded with the doubt instruction.** `doubt` adds the persistence
   sentence and the tagged format at once, and the format alone (fewer abstentions) explains the
   observed changes. A `tags-only` control (age + format, no doubt sentence) is missing.
2. **"False doubt" counts abstention.** The metric as specified treats "I don't know" as doubt; here it
   was almost all abstention. `diagnostics.csv` separates them.
3. **Small and single-source.** 32 test facts per arm (±17-point intervals), one benchmark, one reader,
   reasoning off, `raw_rag` only (not the team's C0).
4. **Age signal is weak by construction.** AUC 0.65 between arms; even a perfect age-based reader could
   reach about 72%.
5. **The arms differ in more than age.** `still_true` moves the question date earlier, which also hides
   unrelated sessions after the new date.
6. **Review was done by Claude, not a human**, and the annotator and judge are the same model.

## Prior work and what may be claimed

Showing memory ages to the reader is not new (ScrubJay-MEM, arXiv 2608.04746, used session ages and a
"some facts expire" instruction as a baseline; LongMemEval showed time information helps temporal
questions). `neutral` and `age` are known baselines measured here in a new setting (silent expiration
with matched still-true controls), where they changed nothing measurable. `confirm` (asking the user
to confirm an old fact) appears untested in published work ("Ground Truth First", arXiv 2607.21962,
lists expiry-driven confirmation as future work; the search was not exhaustive). In this test the
instruction-only version of it was never used by the reader.

## Reproduce

```
python3 -m memory_canvas prepare --benchmark lme --input data/downloads/longmemeval/longmemeval_s_cleaned.json \
    --opaque-session-ids --output data/prepared/lme-s-opaque.jsonl
python3 -m memory_canvas.silent_expiration build --input data/downloads/longmemeval/longmemeval_s_cleaned.json \
    --reviewed data/cbt/silent_expiration/review.csv --lme-dev data/cbt/lme_dev.json --lme-test data/cbt/lme_test.json

# per variant V in baseline neutral age doubt confirm (C = configs/cbt/V.toml; V_x3.toml for 3 replicates)
python3 -m memory_canvas run --config C --env-file .env --data data/prepared/lme-s-opaque.jsonl \
    --selection data/cbt/lme_test.json --run-dir runs/cbt/lme-test-V --cache .cache/cbt-test-V.sqlite
python3 -m memory_canvas run --config C --env-file .env --data data/prepared/se-lme.jsonl \
    --selection data/cbt/silent_expiration/selection_test.json --run-dir runs/cbt/se-test-V --cache .cache/cbt-test-V.sqlite
python3 -m memory_canvas judge --config C --env-file .env --data <same data> --run-dir <run dir> \
    --upstream-evaluator data/downloads/lme-official/src/evaluation/evaluate_qa.py \
    --output <run dir>/judgments.jsonl --cache .cache/cbt-test-V.sqlite

python3 -m memory_canvas.cbt_report --output-dir results/cbt --probes data/cbt/silent_expiration/probes.jsonl \
    --se-data data/prepared/se-lme.jsonl --se=V=runs/cbt/se-test-V ... --lme=V=runs/cbt/lme-test-V ...
python3 -m memory_canvas.cbt_diagnostics --probes data/cbt/silent_expiration/probes.jsonl \
    --output results/cbt/diagnostics.csv --se=V=... --lme=V=...
```

For `baseline` and `confirm` the report uses the `-x3` run directories (replicate 0 is served from the
same cache file, so it is identical to the single-replicate run).

## Cost and calls

Measured provider usage over all test runs and judging: reader 1,782 calls (3.68M input, 0.017M
output tokens), judge 756 calls (0.125M input, 0.006M output tokens), no failed attempts, 23.5 minutes
wall time with the five variants in parallel. At the Sail asap list prices used for the STOP 2 estimate
(reader $0.09 / $0.18 per million input / output tokens, judge $1.50 / $10) that is about $0.33 + $0.25 =
$0.58; Sail's billing page is the authority. Earlier spend: about $0.47 for the 72 old-value proposals
and a few cents for the pilot.

Fewer calls than the 1,944 / 1,368 planned because byte-identical requests were served from the
cache: 13 of the 32 test facts are also LongMemEval test questions, so their `stated` arm is the same
request as the LongMemEval run (13 of 13 replies identical), and in 5 facts the `stated` arm retrieved
the same memory as `hidden` (the update chunk was not retained), giving the same request. Judge
requests with an identical question and reply were likewise cached.

## Files

`results/cbt/`: `summary.json`, `tables.csv`, `comparisons.csv`, `hand_check.csv`, `diagnostics.csv`,
this file. Frozen inputs: `data/cbt/` (selections, reviewed CSV, probes, age distribution, provenance).
Full `results.jsonl` files are not committed (in `runs/cbt/`, gitignored).
