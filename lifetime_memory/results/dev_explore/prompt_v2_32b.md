| Kind of fact | n | One lifetime (bal. acc. %) | lexical vs one lifetime | human_other vs one lifetime | qwen3_32b_v1 vs one lifetime | qwen3_32b_act vs one lifetime | qwen3_32b_content vs one lifetime |
|---|---|---|---|---|---|---|---|
| All dev | 3051 | 68.1 | +1.5 [+1.0, +2.1] | +4.8 [+4.0, +5.6] | -1.4 [-2.3, -0.5] | -0.7 [-1.5, -0.0] | -7.3 [-8.2, -6.3] |
| State (not an event) | 1290 | 66.9 | +1.3 [+0.3, +2.2] | +4.1 [+2.9, +5.3] | -1.7 [-3.1, -0.3] | -0.1 [-1.3, +0.9] | -8.1 [-9.4, -6.8] |
| Event | 1739 | 69.2 | +1.5 [+0.7, +2.3] | +4.9 [+4.0, +5.9] | -1.7 [-2.9, -0.4] | -1.4 [-2.4, -0.4] | -7.4 [-8.6, -6.1] |
| About something specific | 1961 | 68.5 | +1.6 [+0.8, +2.3] | +5.0 [+4.0, +5.9] | -0.9 [-2.1, +0.2] | -0.9 [-1.8, +0.0] | -6.9 [-8.1, -5.8] |
| General or habitual | 1061 | 67.4 | +1.5 [+0.6, +2.6] | +4.1 [+2.8, +5.4] | -2.5 [-4.0, -0.9] | -0.5 [-1.9, +0.8] | -8.3 [-9.7, -6.8] |
| Specific state that actually holds (construct subset) | 590 | 67.3 | +1.6 [+0.3, +3.1] | +4.5 [+2.8, +6.3] | -0.4 [-2.4, +1.6] | -0.2 [-2.1, +1.6] | -6.6 [-8.5, -4.5] |
| Specific event | 1184 | 69.5 | +1.3 [+0.4, +2.3] | +5.0 [+3.7, +6.3] | -1.3 [-2.8, +0.2] | -1.7 [-2.9, -0.5] | -7.0 [-8.4, -5.5] |

Tuned on all dev: one lifetime 64877 s; shifts lexical +2.00, type +1.25, human_other +0.75, qwen3_32b_v1 -0.75, qwen3_32b_act +9.00, qwen3_32b_content -5.75
