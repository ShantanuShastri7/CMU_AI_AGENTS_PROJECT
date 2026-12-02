## Dev (12 facts); the hard or soft form of each source is chosen here

12 facts, 36 questions. Rates in %, bootstrap 95% over facts. Pair score = mean(100 - stale, 100 - false doubt); 50 means the reader always sides with one answer.

| condition | stale answer (hidden) | false doubt (still_true) | stated accuracy | pair score | pair score vs C3 | ordinary-question accuracy (40) | vs C3 |
|---|---|---|---|---|---|---|---|
| C0 (append-only) | 33.3 | 66.7 | 41.7 | 50.0 | +0.0 [+0.0, +0.0] | 37.5 | +0.0 [+0.0, +0.0] |
| versioning only (C3) | 33.3 | 66.7 | 41.7 | 50.0 | - | 37.5 | - |
| C3 + end date, word prior, hard | 16.7 | 83.3 | 41.7 | 50.0 | +0.0 [+0.0, +0.0] | 30.0 | -7.5 [-20.0, +5.0] |
| C3 + end date, word prior, soft | 25.0 | 66.7 | 41.7 | 54.2 | +4.2 [+0.0, +12.5] | 37.5 | +0.0 [-7.5, +7.5] |
| C3 + end date, per-kind, hard | 0.0 | 100.0 | 0.0 | 50.0 | +0.0 [+0.0, +0.0] | 20.0 | -17.5 [-32.5, -5.0] |
| C3 + end date, per-kind, soft | 33.3 | 75.0 | 33.3 | 45.8 | -4.2 [-12.5, +0.0] | 37.5 | +0.0 [-7.5, +7.5] |
| C3 + end date, one tuned lifetime, hard | 0.0 | 75.0 | 8.3 | 62.5 | +12.5 [+0.0, +25.0] | 35.0 | -2.5 [-10.0, +5.0] |
| C3 + end date, one tuned lifetime, soft | 33.3 | 66.7 | 33.3 | 50.0 | +0.0 [+0.0, +0.0] | 40.0 | +2.5 [-5.0, +10.0] |

Facts with a missing or errored reply: 0 of 96.

Form chosen on dev (higher pair score; tie goes to soft): {"wp": "soft", "kind": "hard", "tuned": "hard"}
