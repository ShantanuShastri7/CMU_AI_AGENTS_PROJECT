# Lifetime memory: code, results and how to rerun

This folder holds the code and saved results for the lifetime part of the project: how long a remembered fact stays valid, measured on Memora and LongMemEval-S, and the end-date test on the versioned-memory harness (Run D). `LIFETIME_MEMORY_TEAM_HANDOFF.md` is the write-up; this file says how to run things. Nothing outside this folder is modified.

## Layout

| Path | Contents |
|---|---|
| `vh/` | Package: UDS-Time data, word-prior predictor, stream, masked update pairs, scoring |
| `scripts/` | Entry points. `run_d_*` is the end-date test on the harness; `test_four_way*`, `transfer_*`, `lme_ours_*`, `score_masked.py` are the other studies |
| `tests/` | Unit tests for `vh/` |
| `results/` | Saved tables and summaries (files under 1 MB, one folder per study). `results/run_d/` is complete except caches |
| `docs/freeze/manifest.txt` | File hashes checked by `scripts/freeze_check.py` |
| `reproduce.sh` | Rebuilds the dev tables from raw inputs; `--dry-run` prints the commands |
| `.env.example` | Names of the environment variables the scripts read |

## Setup

```bash
cd lifetime_memory
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env     # then fill in the keys; .env is git-ignored
.venv/bin/python -m unittest discover -s tests
```

`.env` holds `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_MAX_RETRIES` (course model credit, used by the reader calls) and `FIREWORKS_API_KEY` (the judge). The scripts never print them.

## Run D: end date on the versioned-memory harness

Run D reads the repo root (one level up), which supplies `memory_canvas/` and `configs/`. It also needs two inputs that the repo ignores, so they are not in git: `data/prepared/lme-s.jsonl` and the saved stores and plans in `runs/research-sail-v7/`. Place them at the repo root first.

```bash
.venv/bin/python -I -B scripts/run_d_adapter.py zero-check    # FactConsolidation stores: the adapter changes 0 facts (none has observed_at)
bash scripts/run_d_headverb.sh gate                           # 30-fact check of the head-verb reader
bash scripts/run_d_headverb.sh read                           # head verbs for all free-text quotes (cached in results/run_d/headverbs.json)
bash scripts/run_d_predict.sh none,set,setadd                 # answers: replay, end date on set facts, on set and add facts
bash scripts/run_d_judge.sh                                   # judge the answers, then print the table
.venv/bin/python -I -B scripts/run_d_table.py                 # table only, from the saved judgments (no key needed)
```

Expected output: `results/run_d/<variant>/test-lme/{results,judgments}.jsonl`, `results/run_d/table.md` and `table.json` (accuracy, harmed, fixed and net per question, with bootstrap intervals), `results/run_d/coverage.json`. The saved judgments reproduce `table.md` with no key: run the last command.

Calls cost course credit: the head-verb reads and answers use the Sail reader, the judge uses Fireworks `accounts/fireworks/models/glm-5p3`. Replies are cached, so a rerun with the saved caches costs nothing; the caches are not in this folder, so a fresh clone repeats the calls (about 0.6 USD in total for Run D).

## Other studies

`reproduce.sh` header lists the downloads each step needs (UDS-Time and EWT are fetched; Memora and LongMemEval-S are cloned or downloaded by hand into `~/work-data/11768/`). Scripts that read `~/work-data/11768/memora`, `.../lme` or `.../teammate-repo` expect those folders at that location; `teammate-repo` is a clone of the harness, and the repo root can stand in for it.

The `config_*.toml` files under `results/` are the settings each saved run used. Their `extends` line points at the harness base config and at `results/canvas_dev/base_common.toml` by relative path.
