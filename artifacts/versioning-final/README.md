# Frozen versioning handoff for lifetime integration

This package supplies the final versioning code's evidence and the five items requested by Mingxi. It is local, credential-free, and requires **no inference to inspect, restore, or recount**.

The exact experimental code fingerprint is `89131e16e1d16e7877e42aaf226307a22c80ab78d431781c4d9b1466f96bf368`. The current `memory_canvas/*.py` files match both final run manifests. The publication branch is `submission/integrated-memory-2026-12-01`; its Git commit is recorded in `publication-artifacts/PUBLICATION_STATUS.md` after commit creation. A fingerprint identifies source content; it is not a Git commit.

## Files requested

| Request | File in this package | Restored project path |
|---|---|---|
| Final harness | Repository `scripts/research.sh`, `memory_canvas/`, `configs/`, tests | Same paths in the snapshot branch |
| Frozen 100-question selection | `selections/facts-test.json` | `data/prepared/selections/facts-test.json` |
| Frozen 50-history selection | `selections/lme-test.json` | `data/prepared/selections/lme-test.json` |
| Prepared FactConsolidation | `prepared/fact6k.jsonl.gz` | `data/prepared/fact6k.jsonl` |
| Original LongMemEval judgments | `test-lme/judgments.jsonl` and its manifest | `runs/research-sail-v7/test-lme/judgments.jsonl` |
| FactConsolidation summary | `test-facts/table.json` | `runs/research-sail-v7/test-facts/table.json` |

Also included: both development selections; the exact complete prepared LongMemEval file (compressed, preserving selection hashes); all original test predictions and manifests; original logical summaries; invocation ledgers; the upstream judge source and license; and 104 store/audit files in `fact-stores.tar.gz`. The package omits provider credentials and the SQLite request cache.

Prepared data comes from the pinned public benchmark revisions documented in the report. These copies preserve the original bytes and source metadata; they are not new annotations. `FILE_MANIFEST.json` records file and restoration hashes.

## Restore and match the baseline first

From the repository root, with Python 3.11+:

```bash
python3 scripts/restore_versioning_handoff.py
python3 scripts/restore_versioning_handoff.py --restore
python3 -m memory_canvas summarize \
  --run-dir runs/research-sail-v7/test-facts \
  --output /private/tmp/versioning-facts-recount.json
python3 -m memory_canvas summarize \
  --run-dir runs/research-sail-v7/test-lme \
  --judge-file runs/research-sail-v7/test-lme/judgments.jsonl \
  --output /private/tmp/versioning-lme-recount.json

# Free: rebuild every original memory view from the saved fact stores.
python3 scripts/verify_versioning_views.py
```

`python3` can be replaced with `.venv/bin/python`. Restoration refuses to overwrite any different existing destination. Use `--dest-root /private/tmp/versioning-handoff-check` to restore into an empty directory instead. The original prepared LongMemEval file has 500 histories; the **frozen selection chooses 50**. Keeping the complete prepared file preserves the selection's dataset fingerprint. Do not replace it with a 50-history JSONL and expect the original hash checks to pass.

| Condition | FactConsolidation correct /100 | LongMemEval correct /50 |
|---|---:|---:|
| raw_rag | 25 | 16 |
| C0 | 15 | 17 |
| C1 | 44 | 19 |
| C2 | 45 | 16 |
| C3 | 41 | 16 |

These commands recount saved outputs; they do not show that a new stochastic generation matches. `VIEW_REPLAY_CHECK.json` records the completed offline verification: **500/500 FactConsolidation and 250/250 LongMemEval serialized views match exactly**, with zero model calls. `scripts/verify_versioning_views.py` repeats that check. This verifies the saved-store integration point before adding a lifetime adapter.

## Reuse the extracted stores explicitly

**The existing `run` command always goes through `extract()` for pending fact answers. Merely copying `stores/` does not seed its extraction cache.** Do not launch `test-lme` expecting saved stores alone to avoid extraction. The request-cache database is deliberately not shared.

For the lifetime adapter, deserialize a store's `facts` into `Fact` objects and pass them directly to `FactCanvas`. Use the matching prepared `History`, the saved query plan, and the same token counter/top-k/memory allowance. This is the safe integration point before retrieval:

```python
import json
from memory_canvas.types import Fact, QueryPlan
from memory_canvas.memory import FactCanvas
from memory_canvas.tokens import TokenCounter

saved = json.loads(store_path.read_text())
facts = [Fact(**item) for item in saved['facts']]
# overlay_predicted_lifetime is your separately frozen adapter, not a
# function supplied by the baseline harness. Preserve the original facts.
canvas = FactCanvas(history, facts, TokenCounter(), memory_tokens=2048, top_k=8)
view = canvas.retrieve(question.text, QueryPlan(**saved_plan), 'C2', question.date)
```

For the actual overlay, keep `observed_at`, IDs, quote, ordering, source-stated intervals and retractions immutable. Store predicted expiry and its predictor version as separate provenance. Use a copy of the fact list. Never replace a known source end date with a predicted one; explicitly define what happens to `add` events and unresolved source excerpts. A hard-expiry adapter may supply predicted `valid_to` only where justified by the declared protocol; a soft adapter should leave applicability unchanged. Use new output roots for every variant and do not append altered predictions to frozen baselines.

FactConsolidation's source has **no calendar dates**. Do not invent dates or convert ordinals into days. A lifetime-in-days method should be inactive there: compare views locally as an invariance/negative control and reuse identical payloads rather than call a model again. On dated LongMemEval, report current and history queries separately and check historical/newest-update harm as well as overall accuracy. C1 has already discarded old versions; C2/C3 preserve their distinct semantics.

## Reader and judge settings

The final extractor/reader is Sail `deepseek/deepseek-v4-flash-0731` at `https://api.sailresearch.com/v1`, temperature 0, reasoning off, reader cap 1,024; extraction cap 2,048. The final judge is Fireworks `accounts/fireworks/models/glm-5p3`, low reasoning, cap 4,096, using the bundled upstream LongMemEval rubric. This is **not** the GLM Flash reader used in other branches.

Use **your own** course account/key. The course email forbids sharing credits/keys. You do not need Shantanu's key to read the supplied judgments. Original judgments apply only to original predictions; new answers need new judgments under the fixed judge configuration.

For new variant outputs in a compatible harness run directory, configure `FIREWORKS_API_KEY` privately and set `FIREWORKS_MODEL=accounts/fireworks/models/glm-5p3`, then use:

```bash
# Free configuration check:
CANVAS_JUDGE_ENV_FILE=.env bash scripts/research.sh doctor-judge

# PAID, only after producing the new variant's compatible manifest/results:
python3 -m memory_canvas judge \
  --config configs/research_judge_fireworks.toml --env-file .env \
  --data data/prepared/lme-s.jsonl \
  --run-dir runs/YOUR_NEW_VARIANT/test-lme \
  --upstream-evaluator vendor/LongMemEval/src/evaluation/evaluate_qa.py \
  --output runs/YOUR_NEW_VARIANT/test-lme/judgments.jsonl
```

`YOUR_NEW_VARIANT` is a placeholder, not an existing completed run. Do not re-judge or modify the original frozen output root. If your adapter uses a different schema, export a compatible manifest/results pair before using this judge CLI.
