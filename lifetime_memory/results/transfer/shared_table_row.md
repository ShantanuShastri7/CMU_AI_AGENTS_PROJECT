# Our row of the shared table (test arms of the teammate's hidden-update set, 32 facts, 96 questions)

Same three arms (stated, hidden, still_true), same four rates. Rates in %, Wilson 95% interval over 32 facts. Memory: our own extractor's facts, reader DeepSeek V4 Flash, 2,048-token cap, our per-type judge (not the official one). Ordinary-question accuracy is on 40 LongMemEval-S questions (not the team's 120). C0 here is the harness's append-only fact list, not the team's raw-session `baseline`; rows from the team must be rerun on the same reader to be comparable.

| row | stale-answer rate (hidden), lower is better | false-doubt rate (still_true), lower is better | accuracy on stated | accuracy on ordinary LongMemEval-S (40) |
|---|---|---|---|---|
| C0 (append-only) - baseline | 65.6 [48, 80] | 34.4 [20, 52] | 53.1 [36, 69] | 37.5 |
| Versioning only (C3) | 65.6 [48, 80] | 34.4 [20, 52] | 59.4 [42, 74] | 37.5 |
| Predicted end date: word prior, soft form (chosen on dev) | 62.5 [45, 77] | 34.4 [20, 52] | 50.0 [34, 66] | 37.5 |
| Predicted end date: per-kind lifetime, hard form (chosen on dev) | 9.4 [3, 24] | 84.4 [68, 93] | 12.5 [5, 28] | 20.0 |
| Reference, not predicted: one tuned lifetime, hard form (chosen on dev) | 18.8 [9, 35] | 59.4 [42, 74] | 25.0 [13, 42] | 35.0 |

Both forms of every source are in `step2_test.md`. Source: `results/transfer/step2.json`, `step2_dev.md`. Form chosen on the 12 dev facts, test scored once.
