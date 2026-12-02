# Step 1: lifetime predictors on the teammate's hidden-update facts

Tuned age threshold: 14.2 days (dev balanced accuracy 79.2). Memora word-prior shift 3.75; shift tuned on dev: word prior +1.00, zero-shot +1.70 (ln units). Memora kind lifetimes (days): {"todo_list": 0.0, "food_expenses": null, "document": 1.5, "preference": 0.0, "goal": 6.5, "step_tracker": null, "calendar_event": 4.5}.
Kind read by the model, all 44 facts: {"preference": 23, "document": 7, "calendar_event": 7, "todo_list": 1, "goal": 5, "food_expenses": 1}. Verb found in the UDS table: 25 of 44.
## Dev (12 facts; tuned values were fitted here, so the tuned rows are optimistic)

12 facts, 24 items (hidden = ended, still_true = holds). Balanced accuracy %, bootstrap 95% over facts (2000 resamples, seed 1768).

| predictor | balanced accuracy | vs 50 | vs tuned threshold |
|---|---|---|---|
| tuned age threshold (dev) | 79.2 [66.7, 91.7] | +29.2 | - |
| word prior (Memora shift) | 54.2 [50.0, 62.5] | +4.2 | -25.0 [-37.5, -12.5] |
| zero-shot duration (shift 0) | 54.2 [50.0, 62.5] | +4.2 | -25.0 [-37.5, -12.5] |
| per-kind (Memora lifetimes) | 54.2 [50.0, 62.5] | +4.2 | -25.0 [-37.5, -12.5] |
| word prior (shift tuned on 12 dev) | 62.5 [50.0, 75.0] | +12.5 | -16.7 [-29.2, -4.2] |
| zero-shot duration (shift tuned on 12 dev) | 58.3 [50.0, 70.8] | +8.3 | -20.8 [-37.5, -8.3] |
| never ends | 50.0 [50.0, 50.0] | +0.0 | -29.2 [-41.7, -16.7] |
| always ends | 50.0 [50.0, 50.0] | +0.0 | -29.2 [-41.7, -16.7] |
