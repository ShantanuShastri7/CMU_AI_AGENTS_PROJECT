# Tokens kept per policy at equal accuracy (dev, silent endings)

Stores of ≥20 statements (144 stores, 3051 statements, mean 23.4 Qwen3 tokens each). Tokens = mean tokens in context per snapshot (one store at one probe). **Equal accuracy** = the cheapest setting of the policy whose balanced accuracy is within the margin of the tuned one-lifetime policy, resample by resample. Median [95% interval] over 2000 resamples of stores (paired). Ratio < 1 means fewer tokens than one tuned lifetime. n/a: the policy reaches that accuracy in under half the resamples (it never matches one lifetime), so no token count exists; read its tuned point instead.

## Reading 1: relevance threshold (every trusted statement is in the context); accuracy margin 0 pt

| Policy | Tokens at equal accuracy | Ratio vs one lifetime | Unreachable % | Tuned point: bal. acc. % | Tuned point: tokens |
|---|---|---|---|---|---|
| fixed | 224 [211, 237] | 1.00 [1.00, 1.00] | 0.0 | 68.1 | 225 |
| lexical | 176 [161, 194] | 0.79 [0.73, 0.85] | 0.0 | 69.7 | 240 |
| type | 223 [204, 244] | 0.99 [0.95, 1.06] | 24.8 | 68.2 | 230 |
| human_other | 149 [136, 162] | 0.66 [0.62, 0.71] | 0.0 | 72.9 | 227 |
| qwen3_8b | n/a | n/a | 100.0 | 63.0 | 359 |
| qwen3_32b | n/a | n/a | 99.9 | 66.7 | 296 |
| sail_dsv4flash | n/a | n/a | 100.0 | 66.1 | 240 |

## Reading 1: relevance threshold (every trusted statement is in the context); accuracy margin 1 pt

| Policy | Tokens at equal accuracy | Ratio vs one lifetime | Unreachable % | Tuned point: bal. acc. % | Tuned point: tokens |
|---|---|---|---|---|---|
| fixed | 181 [167, 196] | 1.00 [1.00, 1.00] | 0.0 | 68.1 | 225 |
| lexical | 158 [146, 173] | 0.88 [0.82, 0.95] | 0.0 | 69.7 | 240 |
| type | 180 [166, 195] | 1.00 [0.96, 1.05] | 0.0 | 68.2 | 230 |
| human_other | 136 [125, 149] | 0.75 [0.70, 0.82] | 0.0 | 72.9 | 227 |
| qwen3_8b | n/a | n/a | 100.0 | 63.0 | 359 |
| qwen3_32b | n/a | n/a | 80.8 | 66.7 | 296 |
| sail_dsv4flash | n/a | n/a | 97.2 | 66.1 | 240 |

## Reading 2: fixed top-k (k=5, most recently seen trusted statements); accuracy margin 0 pt

| Policy | Tokens at equal accuracy | Ratio vs one lifetime | Unreachable % | Tuned point: bal. acc. % | Tuned point: tokens |
|---|---|---|---|---|---|
| fixed | 117 [111, 122] | 1.00 [1.00, 1.00] | 0.0 | 68.1 | 117 |
| lexical | 115 [109, 120] | 0.98 [0.96, 1.00] | 0.0 | 69.7 | 117 |
| type | 116 [111, 122] | 1.00 [1.00, 1.00] | 24.8 | 68.2 | 117 |
| human_other | 110 [103, 116] | 0.94 [0.90, 0.98] | 0.0 | 72.9 | 118 |
| qwen3_8b | n/a | n/a | 100.0 | 63.0 | 123 |
| qwen3_32b | n/a | n/a | 99.9 | 66.7 | 121 |
| sail_dsv4flash | n/a | n/a | 100.0 | 66.1 | 122 |

## Reading 2: fixed top-k (k=5, most recently seen trusted statements); accuracy margin 1 pt

| Policy | Tokens at equal accuracy | Ratio vs one lifetime | Unreachable % | Tuned point: bal. acc. % | Tuned point: tokens |
|---|---|---|---|---|---|
| fixed | 114 [109, 120] | 1.00 [1.00, 1.00] | 0.0 | 68.1 | 117 |
| lexical | 112 [106, 118] | 0.98 [0.95, 1.00] | 0.0 | 69.7 | 117 |
| type | 114 [109, 120] | 1.00 [0.99, 1.01] | 0.0 | 68.2 | 117 |
| human_other | 106 [99, 113] | 0.93 [0.88, 0.96] | 0.0 | 72.9 | 118 |
| qwen3_8b | n/a | n/a | 100.0 | 63.0 | 123 |
| qwen3_32b | n/a | n/a | 80.8 | 66.7 | 121 |
| sail_dsv4flash | n/a | n/a | 97.2 | 66.1 | 122 |

## Reference policies (no tuning)

| Policy | Bal. acc. % | Tokens (threshold) | Tokens (top-k) |
|---|---|---|---|
| never | 50.0 | 497 | 117 |
| always | 50.0 | 0 | 0 |
