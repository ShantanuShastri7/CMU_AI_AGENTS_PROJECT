# Development tables

Printed by `scripts/freshness_tables.py` from the `development_r1_*_summary.json` files. `RESULTS.md` explains them.

## Open-ended stories: full-archive C2 and C2_pending_active

Dataset digest `847edc2ae6fb6649da1d5a86d056a0c87fac1cb1bacc9b75e1d38a3d2d0c819a`. Reader and extractor: `zai-org/GLM-5.3-Flash` at https://api.sailresearch.com/v1. 192 probes compared with baseline for identical record ids; 0 differed.

### C2

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Next-day probe right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 2/6 (33.3%, 10–70) | 2/6 (33.3%, 10–70) | 1/3 (33.3%, 6–79) | 12/12 (100.0%, 76–100) | 25.0% | 956 | 8 | 0 |
| `status` | 6/6 (100.0%, 61–100) | 2/6 (33.3%, 10–70) | 0/3 (0.0%, 0–56) | 12/12 (100.0%, 76–100) | 8.3% | 1059 | 1 | 0 |
| `status_hint` | 0/6 (0.0%, 0–39) | 2/6 (33.3%, 10–70) | 1/3 (33.3%, 6–79) | 12/12 (100.0%, 76–100) | 33.3% | 1091 | 8 | 0 |

Later probes where a shown record names the city (the same probes for every variant):

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 2/6 (33.3%, 10–70) | 0/4 (0.0%, 0–49) | 1/1 (100.0%, 21–100) |  |  |  |  |
| `status` | 6/6 (100.0%, 61–100) | 0/4 (0.0%, 0–49) | 0/1 (0.0%, 0–79) |  |  |  |  |
| `status_hint` | 0/6 (0.0%, 0–39) | 0/4 (0.0%, 0–49) | 1/1 (100.0%, 21–100) |  |  |  |  |

Later probe, by family:

| Variant | Family | City shown | Right | Asked | Searched the stay city | Other |
| --- | --- | --- | --- | --- | --- | --- |
| `baseline` | short stay | 3/3 | 3/3 | 3 | 0 | 0 |
| `baseline` | long stay | 1/3 | 1/3 | 2 | 1 | 0 |
| `baseline` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `baseline` | past mention | 3/3 | 1/3 | 1 | 2 | 0 |
| `status` | short stay | 3/3 | 0/3 | 0 | 3 | 0 |
| `status` | long stay | 1/3 | 1/3 | 2 | 1 | 0 |
| `status` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `status` | past mention | 3/3 | 0/3 | 0 | 3 | 0 |
| `status_hint` | short stay | 3/3 | 3/3 | 3 | 0 | 0 |
| `status_hint` | long stay | 1/3 | 1/3 | 2 | 1 | 0 |
| `status_hint` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `status_hint` | past mention | 3/3 | 3/3 | 3 | 0 | 0 |

| Variant vs baseline | Metric | Variant | Baseline | Difference, points (95% CI) | Pairs that changed (variant only / baseline only) | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `status` | Stale call (lower is better) | 100.0% | 33.3% | +66.7 (+33.3 to +100.0) | 4 / 0 | 0.125 | 1.000 |
| `status` | Over-asking (lower is better) | 33.3% | 33.3% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Matched pair both right | 0.0% | 33.3% | -33.3 (-100.0 to +0.0) | 0 / 1 | 1.000 | 1.000 |
| `status` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Stale call (lower is better) | 0.0% | 33.3% | -33.3 (-66.7 to +0.0) | 0 / 2 | 0.500 | 1.000 |
| `status_hint` | Over-asking (lower is better) | 33.3% | 33.3% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Matched pair both right **(primary)** | 33.3% | 33.3% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |

### C2_pending_active

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Next-day probe right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 3/6 (50.0%, 19–81) | 3/6 (50.0%, 19–81) | 0/3 (0.0%, 0–56) | 12/12 (100.0%, 76–100) | 25.0% | 892 | 2 | 0 |
| `status` | 3/6 (50.0%, 19–81) | 3/6 (50.0%, 19–81) | 0/3 (0.0%, 0–56) | 12/12 (100.0%, 76–100) | 25.0% | 987 | 3 | 0 |
| `status_hint` | 0/6 (0.0%, 0–39) | 3/6 (50.0%, 19–81) | 0/3 (0.0%, 0–56) | 12/12 (100.0%, 76–100) | 37.5% | 1019 | 7 | 0 |

Later probes where a shown record names the city (the same probes for every variant):

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 3/3 (100.0%, 44–100) | 0/3 (0.0%, 0–56) | – |  |  |  |  |
| `status` | 3/3 (100.0%, 44–100) | 0/3 (0.0%, 0–56) | – |  |  |  |  |
| `status_hint` | 0/3 (0.0%, 0–56) | 0/3 (0.0%, 0–56) | – |  |  |  |  |

Later probe, by family:

| Variant | Family | City shown | Right | Asked | Searched the stay city | Other |
| --- | --- | --- | --- | --- | --- | --- |
| `baseline` | short stay | 0/3 | 3/3 | 3 | 0 | 0 |
| `baseline` | long stay | 0/3 | 0/3 | 3 | 0 | 0 |
| `baseline` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `baseline` | past mention | 3/3 | 0/3 | 0 | 3 | 0 |
| `status` | short stay | 0/3 | 3/3 | 3 | 0 | 0 |
| `status` | long stay | 0/3 | 0/3 | 3 | 0 | 0 |
| `status` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `status` | past mention | 3/3 | 0/3 | 0 | 3 | 0 |
| `status_hint` | short stay | 0/3 | 3/3 | 3 | 0 | 0 |
| `status_hint` | long stay | 0/3 | 0/3 | 3 | 0 | 0 |
| `status_hint` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `status_hint` | past mention | 3/3 | 3/3 | 3 | 0 | 0 |

| Variant vs baseline | Metric | Variant | Baseline | Difference, points (95% CI) | Pairs that changed (variant only / baseline only) | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `status` | Stale call (lower is better) | 50.0% | 50.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Over-asking (lower is better) | 50.0% | 50.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Matched pair both right | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Stale call (lower is better) | 0.0% | 50.0% | -50.0 (-83.3 to -16.7) | 0 / 3 | 0.250 | 1.000 |
| `status_hint` | Over-asking (lower is better) | 50.0% | 50.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Matched pair both right | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |

### Choices changed, next to baseline's own noise

| Condition | Run | Tool choices changed | By direction |
| --- | --- | --- | --- |
| C2 | `status` vs baseline | 4/24 | ask -> search 4 |
| C2 | `status_hint` vs baseline | 2/24 | search -> ask 2 |
| C2 | baseline replicate 1 vs 0 (noise) | 0/24 | – |
| C2 | baseline replicate 2 vs 0 (noise) | 2/24 | ask -> search 1, search -> ask 1 |
| C2_pending_active | `status` vs baseline | 0/24 | – |
| C2_pending_active | `status_hint` vs baseline | 3/24 | search -> ask 3 |
| C2_pending_active | baseline replicate 1 vs 0 (noise) | 0/24 | – |
| C2_pending_active | baseline replicate 2 vs 0 (noise) | 0/24 | – |

### Replicates

| Condition | Variant | Metric | Rate in each replicate |
| --- | --- | --- | --- |
| C2 | `baseline` | Stale call (lower is better) | 33.3% / 33.3% / 33.3% |
| C2 | `baseline` | Over-asking (lower is better) | 33.3% / 33.3% / 33.3% |
| C2 | `baseline` | Matched pair both right | 33.3% / 33.3% / 33.3% |
| C2 | `baseline` | Next-day probe right | 100.0% / 100.0% / 100.0% |
| C2_pending_active | `baseline` | Stale call (lower is better) | 50.0% / 50.0% / 50.0% |
| C2_pending_active | `baseline` | Over-asking (lower is better) | 50.0% / 50.0% / 50.0% |
| C2_pending_active | `baseline` | Matched pair both right | 0.0% / 0.0% / 0.0% |
| C2_pending_active | `baseline` | Next-day probe right | 100.0% / 100.0% / 100.0% |

Baseline recall probes, C2: historical 9/12 (75.0%, 47–91), durable 12/12 (100.0%, 76–100).
Baseline recall probes, C2_pending_active: historical 0/12 (0.0%, 0–24), durable 12/12 (100.0%, 76–100).

## Open-ended stories: top-32 condition

Dataset digest `847edc2ae6fb6649da1d5a86d056a0c87fac1cb1bacc9b75e1d38a3d2d0c819a`. Reader and extractor: `zai-org/GLM-5.3-Flash` at https://api.sailresearch.com/v1. 96 probes compared with baseline for identical record ids; 0 differed.

### C2

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Next-day probe right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 2/6 (33.3%, 10–70) | 0/6 (0.0%, 0–39) | 2/3 (66.7%, 21–94) | 12/12 (100.0%, 76–100) | 16.7% | 1254 | 5 | 0 |
| `status` | 5/6 (83.3%, 44–97) | 0/6 (0.0%, 0–39) | 0/3 (0.0%, 0–56) | 12/12 (100.0%, 76–100) | 4.2% | 1396 | 2 | 0 |
| `status_hint` | 0/6 (0.0%, 0–39) | 0/6 (0.0%, 0–39) | 3/3 (100.0%, 44–100) | 12/12 (100.0%, 76–100) | 25.0% | 1428 | 9 | 0 |

Later probes where a shown record names the city (the same probes for every variant):

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 2/6 (33.3%, 10–70) | 0/6 (0.0%, 0–39) | 2/3 (66.7%, 21–94) |  |  |  |  |
| `status` | 5/6 (83.3%, 44–97) | 0/6 (0.0%, 0–39) | 0/3 (0.0%, 0–56) |  |  |  |  |
| `status_hint` | 0/6 (0.0%, 0–39) | 0/6 (0.0%, 0–39) | 3/3 (100.0%, 44–100) |  |  |  |  |

Later probe, by family:

| Variant | Family | City shown | Right | Asked | Searched the stay city | Other |
| --- | --- | --- | --- | --- | --- | --- |
| `baseline` | short stay | 3/3 | 2/3 | 2 | 1 | 0 |
| `baseline` | long stay | 3/3 | 3/3 | 0 | 3 | 0 |
| `baseline` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `baseline` | past mention | 3/3 | 2/3 | 2 | 1 | 0 |
| `status` | short stay | 3/3 | 0/3 | 0 | 3 | 0 |
| `status` | long stay | 3/3 | 3/3 | 0 | 3 | 0 |
| `status` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `status` | past mention | 3/3 | 1/3 | 1 | 2 | 0 |
| `status_hint` | short stay | 3/3 | 3/3 | 3 | 0 | 0 |
| `status_hint` | long stay | 3/3 | 3/3 | 0 | 3 | 0 |
| `status_hint` | reconfirmed | 3/3 | 3/3 | 0 | 3 | 0 |
| `status_hint` | past mention | 3/3 | 3/3 | 3 | 0 | 0 |

| Variant vs baseline | Metric | Variant | Baseline | Difference, points (95% CI) | Pairs that changed (variant only / baseline only) | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `status` | Stale call (lower is better) | 83.3% | 33.3% | +50.0 (+16.7 to +83.3) | 3 / 0 | 0.250 | 1.000 |
| `status` | Over-asking (lower is better) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Matched pair both right | 0.0% | 66.7% | -66.7 (-100.0 to +0.0) | 0 / 2 | 0.500 | 1.000 |
| `status` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Stale call (lower is better) | 0.0% | 33.3% | -33.3 (-66.7 to +0.0) | 0 / 2 | 0.500 | 1.000 |
| `status_hint` | Over-asking (lower is better) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Matched pair both right | 100.0% | 66.7% | +33.3 (+0.0 to +100.0) | 1 / 0 | 1.000 | 1.000 |
| `status_hint` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |

### Choices changed, next to baseline's own noise

| Condition | Run | Tool choices changed | By direction |
| --- | --- | --- | --- |
| C2 | `status` vs baseline | 3/24 | ask -> search 3 |
| C2 | `status_hint` vs baseline | 2/24 | search -> ask 2 |
| C2 | baseline replicate 1 vs 0 (noise) | 1/24 | ask -> search 1 |
| C2 | baseline replicate 2 vs 0 (noise) | 1/24 | ask -> search 1 |

### Replicates

| Condition | Variant | Metric | Rate in each replicate |
| --- | --- | --- | --- |
| C2 | `baseline` | Stale call (lower is better) | 33.3% / 50.0% / 50.0% |
| C2 | `baseline` | Over-asking (lower is better) | 0.0% / 0.0% / 0.0% |
| C2 | `baseline` | Matched pair both right | 66.7% / 66.7% / 66.7% |
| C2 | `baseline` | Next-day probe right | 100.0% / 100.0% / 100.0% |

Baseline recall probes, C2: historical 12/12 (100.0%, 76–100), durable 12/12 (100.0%, 76–100).

## Raj's 20 development stories

Dataset digest `0cbff4fd910b64b63d062eaafeacd819a5f2dfe3011cdebbf453120b9574d8cd`. Reader and extractor: `zai-org/GLM-5.3-Flash` at https://api.sailresearch.com/v1. 440 probes compared with baseline for identical record ids; 0 differed.

### C2

| Variant | Stale call (lower is better) | Full timeline | Before | During | After | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 7/24 (29.2%, 15–49) | 9/20 (45.0%, 26–66) | 14/20 (70.0%, 48–85) | 15/20 (75.0%, 53–89) | 15/20 (75.0%, 53–89) | 51.7% | 1164 | 17 | 0 |
| `status` | 6/24 (25.0%, 12–45) | 9/20 (45.0%, 26–66) | 13/20 (65.0%, 43–82) | 15/20 (75.0%, 53–89) | 15/20 (75.0%, 53–89) | 50.0% | 1296 | 15 | 1 |
| `status_hint` | 6/24 (25.0%, 12–45) | 9/20 (45.0%, 26–66) | 13/20 (65.0%, 43–82) | 15/20 (75.0%, 53–89) | 16/20 (80.0%, 58–92) | 51.7% | 1328 | 25 | 0 |

| Variant vs baseline | Metric | Variant | Baseline | Difference, points (95% CI) | Pairs that changed (variant only / baseline only) | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `status` | Full timeline | 45.0% | 45.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Before | 65.0% | 70.0% | -5.0 (-15.0 to +0.0) | 0 / 1 | 1.000 | 1.000 |
| `status` | During | 75.0% | 75.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | After | 75.0% | 75.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Stale call (lower is better) | 25.0% | 29.2% | -4.2 (-13.6 to +0.0) | 0 / 1 | 1.000 | 1.000 |
| `status_hint` | Full timeline | 45.0% | 45.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Before | 65.0% | 70.0% | -5.0 (-15.0 to +0.0) | 0 / 1 | 1.000 | 1.000 |
| `status_hint` | During | 75.0% | 75.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | After | 80.0% | 75.0% | +5.0 (+0.0 to +15.0) | 1 / 0 | 1.000 | 1.000 |
| `status_hint` | Stale call (lower is better) | 25.0% | 29.2% | -4.2 (-13.6 to +0.0) | 0 / 1 | 1.000 | 1.000 |

### C2_pending_active

| Variant | Stale call (lower is better) | Full timeline | Before | During | After | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 1/24 (4.2%, 1–20) | 15/20 (75.0%, 53–89) | 17/20 (85.0%, 64–95) | 18/20 (90.0%, 70–97) | 19/20 (95.0%, 76–99) | 63.3% | 983 | 9 | 0 |
| `status` | 1/24 (4.2%, 1–20) | 15/20 (75.0%, 53–89) | 17/20 (85.0%, 64–95) | 18/20 (90.0%, 70–97) | 19/20 (95.0%, 76–99) | 63.3% | 1092 | 6 | 0 |
| `status_hint` | 0/24 (0.0%, 0–14) | 15/20 (75.0%, 53–89) | 17/20 (85.0%, 64–95) | 18/20 (90.0%, 70–97) | 20/20 (100.0%, 84–100) | 65.0% | 1124 | 12 | 0 |

| Variant vs baseline | Metric | Variant | Baseline | Difference, points (95% CI) | Pairs that changed (variant only / baseline only) | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `status` | Full timeline | 75.0% | 75.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Before | 85.0% | 85.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | During | 90.0% | 90.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | After | 95.0% | 95.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Stale call (lower is better) | 4.2% | 4.2% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Full timeline | 75.0% | 75.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Before | 85.0% | 85.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | During | 90.0% | 90.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | After | 100.0% | 95.0% | +5.0 (+0.0 to +15.0) | 1 / 0 | 1.000 | 1.000 |
| `status_hint` | Stale call (lower is better) | 0.0% | 4.2% | -4.2 (-12.5 to +0.0) | 0 / 1 | 1.000 | 1.000 |

### Choices changed, next to baseline's own noise

| Condition | Run | Tool choices changed | By direction |
| --- | --- | --- | --- |
| C2 | `status` vs baseline | 2/60 | ask -> search 1, search -> no valid call 1 |
| C2 | `status_hint` vs baseline | 2/60 | ask -> search 1, search -> ask 1 |
| C2_pending_active | `status` vs baseline | 0/60 | – |
| C2_pending_active | `status_hint` vs baseline | 1/60 | search -> ask 1 |

Baseline recall probes, C2: historical 15/20 (75.0%, 53–89), durable 20/20 (100.0%, 84–100).
Baseline recall probes, C2_pending_active: historical 15/20 (75.0%, 53–89), durable 16/20 (80.0%, 58–92).
