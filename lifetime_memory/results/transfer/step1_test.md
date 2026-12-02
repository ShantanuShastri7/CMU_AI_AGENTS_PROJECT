# Step 1: lifetime predictors on the teammate's hidden-update facts

Tuned age threshold: 14.2 days (dev balanced accuracy 79.2). Memora word-prior shift 3.75; shift tuned on dev: word prior +1.00, zero-shot +1.70 (ln units). Memora kind lifetimes (days): {"todo_list": 0.0, "food_expenses": null, "document": 1.5, "preference": 0.0, "goal": 6.5, "step_tracker": null, "calendar_event": 4.5}.
Kind read by the model, all 44 facts: {"preference": 23, "document": 7, "calendar_event": 7, "todo_list": 1, "goal": 5, "food_expenses": 1}. Verb found in the UDS table: 25 of 44.
## Test (32 facts, scored once)

32 facts, 64 items (hidden = ended, still_true = holds). Balanced accuracy %, bootstrap 95% over facts (2000 resamples, seed 1768).

| predictor | balanced accuracy | vs 50 | vs tuned threshold |
|---|---|---|---|
| tuned age threshold (dev) | 65.6 [57.8, 73.4] | +15.6 | - |
| word prior (Memora shift) | 62.5 [54.7, 70.3] | +12.5 | -3.1 [-10.9, +6.2] |
| zero-shot duration (shift 0) | 50.0 [50.0, 50.0] | +0.0 | -15.6 [-23.4, -7.8] |
| per-kind (Memora lifetimes) | 54.7 [50.0, 60.9] | +4.7 | -10.9 [-18.8, -3.1] |
| word prior (shift tuned on 12 dev) | 57.8 [51.6, 64.1] | +7.8 | -7.8 [-15.6, +0.0] |
| zero-shot duration (shift tuned on 12 dev) | 50.0 [50.0, 50.0] | +0.0 | -15.6 [-23.4, -7.8] |
| never ends | 50.0 [50.0, 50.0] | +0.0 | -15.6 [-23.4, -7.8] |
| always ends | 50.0 [50.0, 50.0] | +0.0 | -15.6 [-23.4, -7.8] |

Reference, labelled as the teammate's reading: age over 7 days = ended, a cut-off they report as best on test (not tuned on dev): 71.9.
