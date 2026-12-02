# Canvas conditions and source-text baselines, Memora masked dev (provisional reader: DeepSeek V4 Flash)

Dev pairs: 1687 (one masked and one matched control each). Balanced accuracy %, persona-cluster 95% interval (5 clusters).

| condition | balanced accuracy | masked answered no | control answered yes | tokens per question | unanswered |
|---|---|---|---|---|---|
| no memory (question and date only) | 0.0 [0.0, 0.0] | 0.0 | 0.0 | 229 | 3374 |
| recent source text (2,048-token cap) | 46.7 [45.9, 47.4] | 77.2 | 16.1 | 2015 | 201 |
| source-text retrieval (BM25 chunks, 2,048-token cap) | 55.7 [54.7, 57.0] | 36.4 | 75.0 | 1946 | 44 |
| C0 append-only facts | 56.1 [55.1, 57.4] | 26.3 | 85.8 | 1578 | 0 |
| C1 current snapshot | 43.2 [42.3, 44.0] | 0.3 | 86.0 | 1270 | 1 |
| C2 archive of versions | 44.7 [43.7, 45.6] | 0.7 | 88.7 | 845 | 6 |
| C3 version chains with status | 53.4 [52.6, 54.3] | 16.8 | 90.1 | 1682 | 0 |
| C3 + end date from per-kind lifetime (kind read by a model) | 88.5 [87.9, 89.1] | 99.1 | 77.9 | 1697 | 17 |
| C3 + end date from the word prior | 68.9 [67.0, 70.6] | 80.1 | 57.6 | 1709 | 11 |
| C3 + end date from the real replacement date (ceiling) | 94.8 [94.3, 95.2] | 98.9 | 90.6 | 1695 | 17 |

## Differences (points)

- no_memory-C0: -56.1 [-57.4, -55.1]
- recent-no_memory: +46.7 [+45.9, +47.4]
- recent-C0: -9.4 [-10.2, -8.7]
- raw_rag-no_memory: +55.7 [+54.7, +57.0]
- raw_rag-C0: -0.4 [-0.6, -0.2]
- C0-no_memory: +56.1 [+55.1, +57.4]
- C1-no_memory: +43.2 [+42.3, +44.0]
- C1-C0: -12.9 [-14.0, -11.8]
- C2-no_memory: +44.7 [+43.7, +45.6]
- C2-C0: -11.4 [-12.4, -10.3]
- C3-no_memory: +53.4 [+52.6, +54.3]
- C3-C0: -2.6 [-4.0, -1.2]
- life_kind_model-no_memory: +88.5 [+87.9, +89.1]
- life_kind_model-C0: +32.4 [+31.5, +33.1]
- life_kind_model-C3: +35.1 [+34.0, +36.0]
- life_word_prior-no_memory: +68.9 [+67.0, +70.6]
- life_word_prior-C0: +12.8 [+11.6, +14.2]
- life_word_prior-C3: +15.4 [+13.4, +16.9]
- life_oracle-no_memory: +94.8 [+94.3, +95.2]
- life_oracle-C0: +38.7 [+37.3, +39.6]
- life_oracle-C3: +41.3 [+40.3, +42.3]
