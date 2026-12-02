## Test (32 facts), scored once

32 facts, 96 questions. Rates in %, bootstrap 95% over facts. Pair score = mean(100 - stale, 100 - false doubt); 50 means the reader always sides with one answer.

| condition | stale answer (hidden) | false doubt (still_true) | stated accuracy | pair score | pair score vs C3 | ordinary-question accuracy (40) | vs C3 |
|---|---|---|---|---|---|---|---|
| C0 (append-only) | 65.6 | 34.4 | 53.1 | 50.0 | +0.0 [+0.0, +0.0] | | |
| versioning only (C3) | 65.6 | 34.4 | 59.4 | 50.0 | - | | |
| C3 + end date, word prior, hard | 34.4 | 56.2 | 31.2 | 54.7 | +4.7 [-1.6, +10.9] | | |
| C3 + end date, word prior, soft | 62.5 | 34.4 | 50.0 | 51.6 | +1.6 [+0.0, +4.7] | | |
| C3 + end date, per-kind, hard | 9.4 | 84.4 | 12.5 | 53.1 | +3.1 [-3.1, +9.4] | | |
| C3 + end date, per-kind, soft | 59.4 | 37.5 | 53.1 | 51.6 | +1.6 [+0.0, +4.7] | | |
| C3 + end date, one tuned lifetime, hard | 18.8 | 59.4 | 25.0 | 60.9 | +10.9 [+4.7, +18.8] | | |
| C3 + end date, one tuned lifetime, soft | 53.1 | 40.6 | 53.1 | 53.1 | +3.1 [+0.0, +7.8] | | |

Facts with a missing or errored reply: 0 of 256.

Form chosen on dev (higher pair score; tie goes to soft): {"wp": "soft", "kind": "hard", "tuned": "hard"}
