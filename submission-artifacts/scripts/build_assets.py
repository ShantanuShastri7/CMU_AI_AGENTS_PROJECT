"""Build paper tables/figures from the bundled verified snapshot. No API calls.

Run with a Python environment containing matplotlib:
    python scripts/build_assets.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
D = json.loads((ROOT/'data/verified_stats.json').read_text())
for name in ['test-facts', 'test-lme']:
    assert D[name]['summary']['all_planned_scored']
    assert D[name]['summary']['all_planned_successful']
F = {g['condition']: g for g in D['test-facts']['summary']['groups'] if g['category'] == 'ALL'}
L = {g['condition']: g for g in D['test-lme']['summary']['groups'] if g['category'] == 'ALL'}
ORDER = ['raw_rag', 'C0', 'C1', 'C2', 'C3']
LABEL = {'raw_rag': 'Raw RAG', 'C0': 'C0', 'C1': 'C1', 'C2': 'C2', 'C3': 'C3'}
(ROOT/'tables').mkdir(exist_ok=True)
(ROOT/'figures').mkdir(exist_ok=True)


def write(name, text):
    (ROOT/'tables'/name).write_text(text)


write('data.tex', r'''\begin{table}[t]
\centering\small
\begin{tabular}{lrrr}
\toprule
Dataset & Dev. & Test & Test contexts \\
\midrule
FactConsol. & 10 & 100 & 1 \\
LongMemEval-S & 6 & 50 & 50 \\
\bottomrule
\end{tabular}
\caption{Selected question counts. FactConsolidation source labels share
one exact context; LongMemEval excludes development histories.}
\label{tab:data}
\end{table}
''')
policies = [
    ('C0', 'Relevance-only facts; no supersession labels or filtering.'),
    ('C1', 'Current snapshot; discarded versions excluded from ranking and reads.'),
    ('C2', 'Archived keys; applicable state, or historical records for history reads.'),
    ('C3', 'Same archived candidates as C2; version chains with statuses.'),
    ('Raw RAG', 'BM25 source passages with no LLM fact extraction.'),
]
write('policies.tex', r'''\begin{table}[t]
\centering\small
\begin{tabular}{p{0.14\linewidth}p{0.72\linewidth}}
\toprule
Policy & View supplied to the reader \\
\midrule
''' + '\n'.join(f'{name} & {text} \\\\' for name, text in policies) + r'''
\bottomrule
\end{tabular}
\caption{Evaluated memory policies; extraction is shared by C0--C3.}
\label{tab:policies}
\end{table}
''')
rows = []
for c in ORDER:
    name = LABEL[c]
    a = f"{F[c]['accuracy_scored_only']*100:.0f}"
    b = f"{L[c]['accuracy_scored_only']*100:.0f}"
    if c == 'C2':
        name = r'\textbf{C2}'
        a = r'\textbf{'+a+'}'
    if c == 'C1':
        b = r'\textbf{'+b+'}'
    rows.append(f'{name} & {a} & {b} \\\\')
write('accuracy.tex', r'''\begin{table}[t]
\centering\small
\begin{tabular}{lrr}
\toprule
Policy & FactConsol. & LongMemEval \\
 & $n=100$ & $n=50$ \\
\midrule
''' + '\n'.join(rows) + r'''
\bottomrule
\end{tabular}
\caption{Held-out accuracy (\%). FactConsolidation uses substring matching;
LongMemEval uses model judging. Bold identifies each dataset's highest
observed score. All 750 answer records were scored.}
\label{tab:accuracy}
\end{table}
''')
rows = []
for c in ORDER:
    values = []
    for g in [F[c], L[c]]:
        values += [f"{g['mean_reader_input_tokens']:,.1f}",
                   f"{g['mean_amortized_system_input_tokens']+g['mean_amortized_system_output_tokens']:,.1f}"]
    rows.append(LABEL[c]+' & '+' & '.join(values)+r' \\')
write('tokens.tex', r'''\begin{table*}[t]
\centering\small
\begin{tabular}{lrrrr}
\toprule
 & \multicolumn{2}{c}{FactConsolidation} & \multicolumn{2}{c}{LongMemEval-S} \\
\cmidrule(lr){2-3}\cmidrule(lr){4-5}
Policy & Reader input & Total logical tokens & Reader input & Total logical tokens \\
\midrule
''' + '\n'.join(rows) + r'''
\bottomrule
\end{tabular}
\caption{Mean tokens per question. Total logical tokens include ingestion,
planning and reader input plus output; judge costs are separate. Ingestion
is shared physically across fact policies and charged logically to each.}
\label{tab:tokens}
\end{table*}
''')
cats = {(g['condition'], g['category']): g for g in D['test-lme']['summary']['groups'] if g['category'] != 'ALL'}
short = {'knowledge-update': 'Knowledge update', 'multi-session': 'Multi-session',
         'single-session-assistant': 'Session assistant', 'single-session-preference': 'Session preference',
         'single-session-user': 'Session user', 'temporal-reasoning': 'Temporal reasoning'}
rows = []
for cat in sorted(short):
    n = cats['C2', cat]['scored']
    values = [str(round(cats[c, cat]['accuracy_scored_only']*n)) for c in ORDER]
    rows.append(short[cat]+' & '+str(n)+' & '+' & '.join(values)+r' \\')
write('categories.tex', r'''\begin{table*}[t]
\centering\small
\begin{tabular}{lrrrrrr}
\toprule
Category & $n$ & Raw RAG & C0 & C1 & C2 & C3 \\
\midrule
''' + '\n'.join(rows) + r'''
\bottomrule
\end{tabular}
\caption{LongMemEval correct-answer counts by category. Category samples are small.}
\label{tab:categories}
\end{table*}
''')
rows = []
for r in D['test-lme']['contrasts']:
    ci = r['cluster_bootstrap_95_ci']
    rows.append(f"C2--{LABEL[r['right']]} & {100*r['mean_difference']:+.0f} & [{100*ci[0]:+.0f}, {100*ci[1]:+.0f}] & {r['wins']}/{r['losses']}/{r['ties']} \\\\")
write('contrasts.tex', r'''\begin{table}[t]
\centering\small
\begin{tabular}{lrrr}
\toprule
Contrast & Diff. & 95\% CI & W/L/T \\
\midrule
''' + '\n'.join(rows) + r'''
\bottomrule
\end{tabular}
\caption{Paired LongMemEval contrasts in percentage points. W/L/T counts
C2 wins, losses and ties against the indicated control.}
\label{tab:contrasts}
\end{table}
''')

plt.rcParams.update({'font.family': 'DejaVu Serif', 'font.size': 9,
                     'axes.labelsize': 9, 'axes.titlesize': 10,
                     'xtick.labelsize': 8, 'ytick.labelsize': 9,
                     'pdf.fonttype': 42, 'ps.fonttype': 42})
comparisons = D['test-lme']['contrasts']
fig, ax = plt.subplots(figsize=(3.2, 2.0))
y = np.arange(len(comparisons))
means = np.array([r['mean_difference']*100 for r in comparisons])
lo = np.array([r['cluster_bootstrap_95_ci'][0]*100 for r in comparisons])
hi = np.array([r['cluster_bootstrap_95_ci'][1]*100 for r in comparisons])
ax.axvline(0, color='0.5', lw=.9, linestyle='--', zorder=1)
ax.errorbar(means, y, xerr=np.vstack([means-lo, hi-means]), fmt='o', color='#21618c',
            ecolor='#21618c', capsize=3, markersize=4, lw=1.3, zorder=2)
ax.set_yticks(y, ['C2 - '+LABEL[r['right']] for r in comparisons])
ax.invert_yaxis()
ax.set_xlim(-16, 14)
ax.set_xticks([-15, -10, -5, 0, 5, 10])
ax.set_xlabel('Accuracy difference\n(percentage points)', fontsize=8)
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='x', color='0.92', lw=.6)
fig.tight_layout(pad=.6)
for suffix in ['pdf', 'png']:
    fig.savefig(ROOT/'figures'/('paired_differences.'+suffix), dpi=200)
plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(6.35, 2.25))
for ax, key, title, g, observed in zip(axes, ['test-facts', 'test-lme'],
        ['FactConsolidation', 'LongMemEval-S'], [F, L], [100, 1]):
    streams = D[key]['summary']['unique_ingestion_streams']
    u = D[key]['unique_stream_ingest_usage']
    ingest = (u['input_tokens']+u['output_tokens'])/streams
    reader = g['C2']['mean_reader_input_tokens']+g['C2']['mean_reader_output_tokens']
    raw = g['raw_rag']['mean_reader_input_tokens']+g['raw_rag']['mean_reader_output_tokens']
    q = np.geomspace(1, 10000, 200)
    ax.loglog(q, ingest/q+reader, color='#21618c', label='C2: ingestion + read', lw=1.6)
    ax.axhline(raw, color='#a95a00', label='Raw RAG', lw=1.4, linestyle='--')
    ax.scatter([observed], [ingest/observed+reader], s=24, c='#21618c', zorder=3)
    ax.axvline(observed, color='0.75', lw=.8, linestyle=':')
    ax.annotate(f'Evaluated Q = {observed}', (observed, ingest/observed+reader),
                xytext=(6, 8 if observed == 100 else -18), textcoords='offset points', fontsize=8)
    ax.set_title(title)
    ax.set_xlabel('Queries sharing one ingestion stream, Q')
    ax.set_ylabel('Total tokens per query' if key == 'test-facts' else '')
    ax.set_xlim(.9, 11000)
    ax.grid(which='major', color='0.91', lw=.6)
    ax.spines[['top', 'right']].set_visible(False)
axes[0].legend(fontsize=7, loc='upper right', frameon=False)
fig.tight_layout(pad=.7, w_pad=1.5)
for suffix in ['pdf', 'png']:
    fig.savefig(ROOT/'figures'/('amortization.'+suffix), dpi=200)
plt.close(fig)
print('Generated six verified tables and two vector figures, with PNG previews.')
