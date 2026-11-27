# Data provenance for the confirm-before-trust runs

- Source: Hugging Face `xiaowu0162/longmemeval-cleaned`, revision `98d7416c24c778c2fee6e6f3006e7a073259d48f`,
  file `longmemeval_s_cleaned.json`, sha256 `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`.
  Downloaded to `data/downloads/longmemeval/` (gitignored).
- Judge rubric: `github.com/xiaowu0162/LongMemEval` at commit `9e0b455f4ef0e2ab8f2e582289761153549043fc`,
  `src/evaluation/evaluate_qa.py` (cloned to `data/downloads/lme-official/`, gitignored).
- Prepared with opaque session ids (raw LongMemEval ids name every evidence session `answer_*`):

      python3 -m memory_canvas prepare --benchmark lme --input data/downloads/longmemeval/longmemeval_s_cleaned.json \
          --opaque-session-ids --output data/prepared/lme-s-opaque.jsonl
      python3 -m memory_canvas sample --data data/prepared/lme-s-opaque.jsonl --count 20 --output data/cbt/lme_dev.json
      python3 -m memory_canvas sample --data data/prepared/lme-s-opaque.jsonl --count 120 \
          --exclude data/cbt/lme_dev.json --output data/cbt/lme_test.json

- `lme_dev.json`: 20 questions (3-4 per type). `lme_test.json`: 120 questions, 20 per type, 8 abstention,
  disjoint histories from dev. Seed 42.

## Models (Sail Research, `https://api.sailresearch.com/v1`, Chat Completions)

- Reader: requested `deepseek-ai/DeepSeek-V4-Flash-0731`, served as `deepseek/deepseek-v4-flash-0731`;
  `reasoning_effort = "none"` (0 reasoning tokens observed), `service_tier = "asap"`, temperature 0,
  `max_completion_tokens = 256`. Sail does not support `seed`.
- Judge and old-value annotator: `moonshotai/Kimi-K3.1-Pro` (served under the same id), reasoning off,
  asap tier; judge cap 16 tokens, annotator cap 400.
- Checked 27 Nov 2026 with one trivial call per role.

## Pilot (development data only, 27 Nov 2026)

- `pilot_lme.json`: 5 LongMemEval dev questions, one per type. `silent_expiration/pilot.json`: 5
  silent-expiration dev questions (one probe in all three arms, a second in hidden and still_true).
- 50 reader calls and 30 judge calls; no format misses, no truncation; retained ids identical across
  variants on every question. Prompt wording unchanged from the first draft and frozen after the pilot.
