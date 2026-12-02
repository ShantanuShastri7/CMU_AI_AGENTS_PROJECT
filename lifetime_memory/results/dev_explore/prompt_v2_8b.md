| Kind of fact | n | One lifetime (bal. acc. %) | lexical vs one lifetime | human_other vs one lifetime | qwen3_8b_v1 vs one lifetime | qwen3_8b_act vs one lifetime | qwen3_8b_content vs one lifetime |
|---|---|---|---|---|---|---|---|
| All dev | 3051 | 68.1 | +1.5 [+1.0, +2.1] | +4.8 [+4.0, +5.6] | -5.2 [-6.1, -4.4] | -1.3 [-1.9, -0.7] | -11.8 [-12.5, -11.1] |
| State (not an event) | 1290 | 66.9 | +1.3 [+0.3, +2.2] | +4.1 [+2.9, +5.3] | -5.0 [-6.4, -3.6] | -1.0 [-2.0, -0.1] | -11.3 [-12.4, -10.1] |
| Event | 1739 | 69.2 | +1.5 [+0.7, +2.3] | +4.9 [+4.0, +5.9] | -5.6 [-6.8, -4.4] | -1.5 [-2.4, -0.7] | -12.5 [-13.4, -11.4] |
| About something specific | 1961 | 68.5 | +1.6 [+0.8, +2.3] | +5.0 [+4.0, +5.9] | -4.6 [-5.7, -3.5] | -1.6 [-2.4, -0.9] | -11.2 [-12.2, -10.2] |
| General or habitual | 1061 | 67.4 | +1.5 [+0.6, +2.6] | +4.1 [+2.8, +5.4] | -6.6 [-8.1, -5.0] | -0.8 [-1.9, +0.1] | -13.0 [-14.1, -11.8] |
| Specific state that actually holds (construct subset) | 590 | 67.3 | +1.6 [+0.3, +3.1] | +4.5 [+2.8, +6.3] | -3.2 [-5.1, -1.0] | -1.6 [-3.1, -0.3] | -10.5 [-12.2, -8.8] |
| Specific event | 1184 | 69.5 | +1.3 [+0.4, +2.3] | +5.0 [+3.7, +6.3] | -5.3 [-6.7, -3.7] | -1.7 [-2.7, -0.7] | -11.9 [-13.2, -10.7] |

Tuned on all dev: one lifetime 64877 s; shifts lexical +2.00, type +1.25, human_other +0.75, qwen3_8b_v1 -0.75, qwen3_8b_act +10.75, qwen3_8b_content -4.50
