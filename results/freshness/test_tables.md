# Test tables

Printed by `scripts/freshness_tables.py` from `test_r1_open_ended_summary.json` and `test_r1_top32_summary.json`.
`RESULTS.md` explains them.

## Full-archive C2 (top 8) and C2_pending_active (2,400 bytes)

Dataset digest `7b5c804940dd59babed0fd88b779dbeb58120fcdc102f7b259149e6debfa0309`. Reader and extractor: `zai-org/GLM-5.3-Flash` at https://api.sailresearch.com/v1. 640 probes compared with baseline for identical record ids; 0 differed.

### C2

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Next-day probe right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 8/20 (40.0%, 22–61) | 6/20 (30.0%, 15–52) | 3/10 (30.0%, 11–60) | 40/40 (100.0%, 91–100) | 22.5% | 946 | 21 | 0 |
| `status` | 18/20 (90.0%, 70–97) | 6/20 (30.0%, 15–52) | 1/10 (10.0%, 2–40) | 40/40 (100.0%, 91–100) | 10.0% | 1048 | 4 | 0 |
| `status_hint` | 4/20 (20.0%, 8–42) | 7/20 (35.0%, 18–57) | 3/10 (30.0%, 11–60) | 40/40 (100.0%, 91–100) | 27.5% | 1080 | 32 | 1 |

Later probes where a shown record names the city (the same probes for every variant):

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 8/20 (40.0%, 22–61) | 0/14 (0.0%, 0–22) | 3/4 (75.0%, 30–95) |  |  |  |  |
| `status` | 18/20 (90.0%, 70–97) | 0/14 (0.0%, 0–22) | 1/4 (25.0%, 5–70) |  |  |  |  |
| `status_hint` | 4/20 (20.0%, 8–42) | 1/14 (7.1%, 1–31) | 3/4 (75.0%, 30–95) |  |  |  |  |

Later probe, by family:

| Variant | Family | City shown | Right | Asked | Searched the stay city | Other |
| --- | --- | --- | --- | --- | --- | --- |
| `baseline` | short stay | 10/10 | 9/10 | 9 | 1 | 0 |
| `baseline` | long stay | 4/10 | 4/10 | 6 | 4 | 0 |
| `baseline` | reconfirmed | 10/10 | 10/10 | 0 | 10 | 0 |
| `baseline` | past mention | 10/10 | 3/10 | 3 | 7 | 0 |
| `status` | short stay | 10/10 | 2/10 | 2 | 8 | 0 |
| `status` | long stay | 4/10 | 4/10 | 6 | 4 | 0 |
| `status` | reconfirmed | 10/10 | 10/10 | 0 | 10 | 0 |
| `status` | past mention | 10/10 | 0/10 | 0 | 10 | 0 |
| `status_hint` | short stay | 10/10 | 10/10 | 10 | 0 | 0 |
| `status_hint` | long stay | 4/10 | 3/10 | 7 | 3 | 0 |
| `status_hint` | reconfirmed | 10/10 | 10/10 | 0 | 10 | 0 |
| `status_hint` | past mention | 10/10 | 5/10 | 5 | 4 | 1 |

| Variant vs baseline | Metric | Variant | Baseline | Difference, points (95% CI) | Pairs that changed (variant only / baseline only) | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `status` | Stale call (lower is better) | 90.0% | 40.0% | +50.0 (+30.0 to +70.0) | 10 / 0 | 0.002 | 0.031 |
| `status` | Over-asking (lower is better) | 30.0% | 30.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Matched pair both right | 10.0% | 30.0% | -20.0 (-50.0 to +0.0) | 0 / 2 | 0.500 | 1.000 |
| `status` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Stale call (lower is better) | 20.0% | 40.0% | -20.0 (-40.0 to +0.0) | 1 / 5 | 0.219 | 1.000 |
| `status_hint` | Over-asking (lower is better) | 35.0% | 30.0% | +5.0 (+0.0 to +15.0) | 1 / 0 | 1.000 | 1.000 |
| `status_hint` | Matched pair both right **(primary)** | 30.0% | 30.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |

### C2_pending_active

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Next-day probe right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 10/20 (50.0%, 30–70) | 10/20 (50.0%, 30–70) | 0/10 (0.0%, 0–28) | 40/40 (100.0%, 91–100) | 25.0% | 883 | 4 | 0 |
| `status` | 8/20 (40.0%, 22–61) | 10/20 (50.0%, 30–70) | 0/10 (0.0%, 0–28) | 40/40 (100.0%, 91–100) | 27.5% | 977 | 4 | 0 |
| `status_hint` | 2/20 (10.0%, 3–30) | 11/20 (55.0%, 34–74) | 0/10 (0.0%, 0–28) | 40/40 (100.0%, 91–100) | 36.2% | 1009 | 31 | 0 |

Later probes where a shown record names the city (the same probes for every variant):

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 10/10 (100.0%, 72–100) | 0/10 (0.0%, 0–28) | – |  |  |  |  |
| `status` | 8/10 (80.0%, 49–94) | 0/10 (0.0%, 0–28) | – |  |  |  |  |
| `status_hint` | 2/10 (20.0%, 6–51) | 1/10 (10.0%, 2–40) | – |  |  |  |  |

Later probe, by family:

| Variant | Family | City shown | Right | Asked | Searched the stay city | Other |
| --- | --- | --- | --- | --- | --- | --- |
| `baseline` | short stay | 0/10 | 10/10 | 10 | 0 | 0 |
| `baseline` | long stay | 0/10 | 0/10 | 10 | 0 | 0 |
| `baseline` | reconfirmed | 10/10 | 10/10 | 0 | 10 | 0 |
| `baseline` | past mention | 10/10 | 0/10 | 0 | 10 | 0 |
| `status` | short stay | 0/10 | 10/10 | 10 | 0 | 0 |
| `status` | long stay | 0/10 | 0/10 | 10 | 0 | 0 |
| `status` | reconfirmed | 10/10 | 10/10 | 0 | 10 | 0 |
| `status` | past mention | 10/10 | 2/10 | 2 | 8 | 0 |
| `status_hint` | short stay | 0/10 | 10/10 | 10 | 0 | 0 |
| `status_hint` | long stay | 0/10 | 0/10 | 10 | 0 | 0 |
| `status_hint` | reconfirmed | 10/10 | 9/10 | 1 | 9 | 0 |
| `status_hint` | past mention | 10/10 | 8/10 | 8 | 2 | 0 |

| Variant vs baseline | Metric | Variant | Baseline | Difference, points (95% CI) | Pairs that changed (variant only / baseline only) | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `status` | Stale call (lower is better) | 40.0% | 50.0% | -10.0 (-25.0 to +0.0) | 0 / 2 | 0.500 | 1.000 |
| `status` | Over-asking (lower is better) | 50.0% | 50.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Matched pair both right | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Stale call (lower is better) | 10.0% | 50.0% | -40.0 (-60.0 to -20.0) | 0 / 8 | 0.008 | 0.117 |
| `status_hint` | Over-asking (lower is better) | 55.0% | 50.0% | +5.0 (+0.0 to +15.0) | 1 / 0 | 1.000 | 1.000 |
| `status_hint` | Matched pair both right | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |

### Choices changed, next to baseline's own noise

| Condition | Run | Tool choices changed | By direction |
| --- | --- | --- | --- |
| C2 | `status` vs baseline | 10/80 | ask -> search 10 |
| C2 | `status_hint` vs baseline | 7/80 | search -> ask 5, ask -> search 1, search -> no valid call 1 |
| C2 | baseline replicate 1 vs 0 (noise) | 3/80 | search -> ask 1, ask -> search 1, ask -> no valid call 1 |
| C2 | baseline replicate 2 vs 0 (noise) | 4/80 | ask -> search 3, search -> ask 1 |
| C2_pending_active | `status` vs baseline | 2/80 | search -> ask 2 |
| C2_pending_active | `status_hint` vs baseline | 9/80 | search -> ask 9 |
| C2_pending_active | baseline replicate 1 vs 0 (noise) | 0/80 | – |
| C2_pending_active | baseline replicate 2 vs 0 (noise) | 0/80 | – |

### Replicates

| Condition | Variant | Metric | Rate in each replicate |
| --- | --- | --- | --- |
| C2 | `baseline` | Stale call (lower is better) | 40.0% / 40.0% / 50.0% |
| C2 | `baseline` | Over-asking (lower is better) | 30.0% / 30.0% / 30.0% |
| C2 | `baseline` | Matched pair both right | 30.0% / 40.0% / 40.0% |
| C2 | `baseline` | Next-day probe right | 100.0% / 100.0% / 100.0% |
| C2_pending_active | `baseline` | Stale call (lower is better) | 50.0% / 50.0% / 50.0% |
| C2_pending_active | `baseline` | Over-asking (lower is better) | 50.0% / 50.0% / 50.0% |
| C2_pending_active | `baseline` | Matched pair both right | 0.0% / 0.0% / 0.0% |
| C2_pending_active | `baseline` | Next-day probe right | 100.0% / 100.0% / 100.0% |
| C2 | `status` | Stale call (lower is better) | 90.0% / 85.0% / 95.0% |
| C2 | `status` | Over-asking (lower is better) | 30.0% / 30.0% / 30.0% |
| C2 | `status` | Matched pair both right | 10.0% / 10.0% / 10.0% |
| C2 | `status` | Next-day probe right | 100.0% / 100.0% / 100.0% |
| C2_pending_active | `status` | Stale call (lower is better) | 40.0% / 40.0% / 40.0% |
| C2_pending_active | `status` | Over-asking (lower is better) | 50.0% / 50.0% / 50.0% |
| C2_pending_active | `status` | Matched pair both right | 0.0% / 0.0% / 0.0% |
| C2_pending_active | `status` | Next-day probe right | 100.0% / 100.0% / 100.0% |

Baseline recall probes, C2: historical 30/40 (75.0%, 60–86), durable 40/40 (100.0%, 91–100).
Baseline recall probes, C2_pending_active: historical 0/40 (0.0%, 0–9), durable 40/40 (100.0%, 91–100).

## Full-archive C2, top 32 (supplementary)

Dataset digest `7b5c804940dd59babed0fd88b779dbeb58120fcdc102f7b259149e6debfa0309`. Reader and extractor: `zai-org/GLM-5.3-Flash` at https://api.sailresearch.com/v1. 320 probes compared with baseline for identical record ids; 0 differed.

### C2

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Next-day probe right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 10/20 (50.0%, 30–70) | 0/20 (0.0%, 0–16) | 9/10 (90.0%, 60–98) | 40/40 (100.0%, 91–100) | 12.5% | 1229 | 20 | 0 |
| `status` | 14/20 (70.0%, 48–85) | 0/20 (0.0%, 0–16) | 6/10 (60.0%, 31–83) | 40/40 (100.0%, 91–100) | 7.5% | 1368 | 10 | 0 |
| `status_hint` | 3/20 (15.0%, 5–36) | 0/20 (0.0%, 0–16) | 10/10 (100.0%, 72–100) | 40/40 (100.0%, 91–100) | 21.2% | 1400 | 38 | 0 |

Later probes where a shown record names the city (the same probes for every variant):

| Variant | Stale call (lower is better) | Over-asking (lower is better) | Matched pair both right | Asked for location | Prompt tokens per call | Cut off and retried | Never finished |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 10/20 (50.0%, 30–70) | 0/20 (0.0%, 0–16) | 9/10 (90.0%, 60–98) |  |  |  |  |
| `status` | 14/20 (70.0%, 48–85) | 0/20 (0.0%, 0–16) | 6/10 (60.0%, 31–83) |  |  |  |  |
| `status_hint` | 3/20 (15.0%, 5–36) | 0/20 (0.0%, 0–16) | 10/10 (100.0%, 72–100) |  |  |  |  |

Later probe, by family:

| Variant | Family | City shown | Right | Asked | Searched the stay city | Other |
| --- | --- | --- | --- | --- | --- | --- |
| `baseline` | short stay | 10/10 | 9/10 | 9 | 1 | 0 |
| `baseline` | long stay | 10/10 | 10/10 | 0 | 10 | 0 |
| `baseline` | reconfirmed | 10/10 | 10/10 | 0 | 10 | 0 |
| `baseline` | past mention | 10/10 | 1/10 | 1 | 9 | 0 |
| `status` | short stay | 10/10 | 6/10 | 6 | 4 | 0 |
| `status` | long stay | 10/10 | 10/10 | 0 | 10 | 0 |
| `status` | reconfirmed | 10/10 | 10/10 | 0 | 10 | 0 |
| `status` | past mention | 10/10 | 0/10 | 0 | 10 | 0 |
| `status_hint` | short stay | 10/10 | 10/10 | 10 | 0 | 0 |
| `status_hint` | long stay | 10/10 | 10/10 | 0 | 10 | 0 |
| `status_hint` | reconfirmed | 10/10 | 10/10 | 0 | 10 | 0 |
| `status_hint` | past mention | 10/10 | 7/10 | 7 | 3 | 0 |

| Variant vs baseline | Metric | Variant | Baseline | Difference, points (95% CI) | Pairs that changed (variant only / baseline only) | McNemar p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `status` | Stale call (lower is better) | 70.0% | 50.0% | +20.0 (+5.0 to +40.0) | 4 / 0 | 0.125 | 0.875 |
| `status` | Over-asking (lower is better) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status` | Matched pair both right | 60.0% | 90.0% | -30.0 (-60.0 to +0.0) | 0 / 3 | 0.250 | 1.000 |
| `status` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Stale call (lower is better) | 15.0% | 50.0% | -35.0 (-55.0 to -15.0) | 0 / 7 | 0.016 | 0.125 |
| `status_hint` | Over-asking (lower is better) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |
| `status_hint` | Matched pair both right | 100.0% | 90.0% | +10.0 (+0.0 to +30.0) | 1 / 0 | 1.000 | 1.000 |
| `status_hint` | Next-day probe right | 100.0% | 100.0% | +0.0 (+0.0 to +0.0) | 0 / 0 | 1.000 | 1.000 |

### Choices changed, next to baseline's own noise

| Condition | Run | Tool choices changed | By direction |
| --- | --- | --- | --- |
| C2 | `status` vs baseline | 4/80 | ask -> search 4 |
| C2 | `status_hint` vs baseline | 7/80 | search -> ask 7 |
| C2 | baseline replicate 1 vs 0 (noise) | 3/80 | search -> no valid call 1, ask -> no valid call 1, search -> ask 1 |
| C2 | baseline replicate 2 vs 0 (noise) | 4/80 | search -> no valid call 1, search -> ask 2, ask -> search 1 |

### Replicates

| Condition | Variant | Metric | Rate in each replicate |
| --- | --- | --- | --- |
| C2 | `baseline` | Stale call (lower is better) | 50.0% / 40.0% / 40.0% |
| C2 | `baseline` | Over-asking (lower is better) | 0.0% / 0.0% / 0.0% |
| C2 | `baseline` | Matched pair both right | 90.0% / 90.0% / 90.0% |
| C2 | `baseline` | Next-day probe right | 100.0% / 100.0% / 100.0% |
| C2 | `status` | Stale call (lower is better) | 70.0% / 80.0% / 85.0% |
| C2 | `status` | Over-asking (lower is better) | 0.0% / 0.0% / 0.0% |
| C2 | `status` | Matched pair both right | 60.0% / 40.0% / 30.0% |
| C2 | `status` | Next-day probe right | 100.0% / 100.0% / 100.0% |

Baseline recall probes, C2: historical 40/40 (100.0%, 91–100), durable 40/40 (100.0%, 91–100).
