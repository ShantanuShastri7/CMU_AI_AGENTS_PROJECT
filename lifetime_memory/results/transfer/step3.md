# Four-way table, Memora masked dev pairs (provisional reader DeepSeek V4 Flash)

800 of 1687 dev pairs, a seeded sample (seed 1768), the same pairs for every row. Balanced accuracy %, persona-cluster 95% interval (5 clusters).

| condition | balanced accuracy | masked answered no | control answered yes | unparsed or missing | difference to C0 | difference to C3 |
|---|---|---|---|---|---|---|
| C0 (append-only, no end date) | 56.2 [55.0, 57.0] | 26.8 | 85.8 | 0 | - | - |
| versioning only (C3) | 53.5 [52.9, 54.2] | 17.1 | 89.9 | 0 | -2.7 [-3.8, -1.7] | - |
| both: C3 + end (kind_model) | 87.6 [86.1, 88.6] | 98.9 | 76.2 | 9 | +31.3 [+30.6, +31.9] | +34.1 [+32.8, +35.2] |
| lifetime only: C0 + end (kind_model) | 74.2 [71.5, 76.6] | 65.1 | 83.2 | 6 | +17.9 [+15.9, +19.8] | +20.7 [+17.7, +23.2] |
| both: C3 + end (word_prior) | 68.1 [66.0, 70.1] | 79.8 | 56.5 | 9 | +11.9 [+9.8, +13.7] | +14.6 [+12.2, +16.9] |
| lifetime only: C0 + end (word_prior) | 69.6 [68.1, 70.9] | 86.5 | 52.6 | 9 | +13.3 [+12.5, +14.3] | +16.1 [+14.4, +17.6] |

## Age and category classifier baselines (no reader; leave-one-persona-out)

| rule | pairs | balanced accuracy | persona-cluster 95% |
|---|---|---|---|
| one tuned age threshold | all dev (1687) | 52.0 | [51.3, 52.8] |
| one tuned age threshold | the 800-pair sample (800) | 52.8 | [52.0, 53.4] |
| per-category age threshold (Memora's category) | all dev (1687) | 93.7 | [93.3, 94.0] |
| per-category age threshold (Memora's category) | the 800-pair sample (800) | 93.0 | [91.7, 94.0] |
| per-class age threshold (activity/preference/goal) | all dev (1687) | 64.9 | [64.2, 65.5] |
| per-class age threshold (activity/preference/goal) | the 800-pair sample (800) | 65.3 | [63.6, 66.8] |

Split: five dev personas, each held out once. Where the category lifetimes were estimated: on the other four personas' dev pairs, never on test. The reader rows use lifetimes fitted the same way (per-kind) or the UDS-Time word prior with a shift fitted on dev personas (word prior).
