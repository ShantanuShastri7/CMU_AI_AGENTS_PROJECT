# LongMemEval-S, 40 histories (our extractor and judge prompts; exploratory)

Accuracy %, one question per history, DeepSeek V4 Flash reader and judge, 2,048-token memory. Not the team's pipeline and not the official judge.

| condition | accuracy | knowledge-update | multi-session | single-session-assistant | single-session-preference | single-session-user | temporal-reasoning |
|---|---|---|---|---|---|---|---|
| C0 | 40.0 | 50.0 | 50.0 | 25.0 | 0.0 | 75.0 | 0.0 |
| C3 | 40.0 | 50.0 | 50.0 | 25.0 | 0.0 | 75.0 | 0.0 |
| C3+word-prior end | 30.0 | 40.0 | 50.0 | 25.0 | 0.0 | 25.0 | 0.0 |
| C3+per-kind end | 15.0 | 25.0 | 0.0 | 0.0 | 0.0 | 25.0 | 0.0 |

Differences in points, bootstrap 95% interval over the 40 questions (2,000 resamples, seed 1768):

- C3+word-prior end-C3: -10.0 [-22.5, +0.0]
- C3+per-kind end-C3: -25.0 [-40.0, -10.0]
- C3+per-kind end-C3+word-prior end: -15.0 [-27.5, -5.0]
- C3+word-prior end-C0: -10.0 [-22.5, +0.0]
- C3+per-kind end-C0: -25.0 [-40.0, -12.5]
- C3-C0: +0.0 [-7.5, +7.5]
