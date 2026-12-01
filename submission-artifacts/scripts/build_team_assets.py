"""Generate tables/figure from the attributed team handoff transcription."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

root = Path(__file__).resolve().parents[1]
d = json.loads((root/'data/team_results.json').read_text())

def table(name, columns, heading, rows, caption, label, wide=False):
    env='table*' if wide else 'table'
    text=(f'\\begin{{{env}}}[t]\n\\centering\\small\n\\setlength{{\\tabcolsep}}{{3.5pt}}\n'
          f'\\begin{{tabular}}{{{columns}}}\n\\toprule\n'+heading+r' \\'+'\n\\midrule\n'
          +'\n'.join(' & '.join(map(str,row))+r' \\' for row in rows)
          +'\n\\bottomrule\n\\end{tabular}\n'
          +f'\\caption{{{caption}}}\n\\label{{{label}}}\n\\end{{{env}}}\n')
    (root/'tables'/name).write_text(text)

table('lifetime.tex','lrr','Condition & DeepSeek & GLM',
      [[r['label'],f"{r['deepseek']:.1f}",f"{r['glm']:.1f}"] for r in d['lifetime']['rows']],
      r'Memora masked-pair test balanced accuracy (\%), $n=1{,}700$ pairs. Lifetimes are frozen from development. Reader settings differ; these are not the versioning benchmark subsets.',
      'tab:lifetime')
table('retention.tex','rrrr',r'Cap (B) & Active & Upc.+active & $\Delta$ [95\% CI]',
      [[r['budget'],r['active'],r['upcoming_active'],f"+{r['delta']} [{r['ci'][0]:+d}, {r['ci'][1]:+d}]"] for r in d['retention']['contrasts']],
      r'Full-timeline success (\%) on 100 trip timelines, active-only versus upcoming-plus-active retention. Differences are paired percentage points; both intervals include zero.',
      'tab:retention')
table('retention_full.tex','llrrrrr',
      'Cap (B) & Policy & Timeline & During & History & Durable & Stale /120',
      [[r['budget'],r['policy'],r['timeline'],r['during'],r['historical'],r['durable'],r['stale']] for r in d['retention']['rows']],
      r'Retention held-out results. Scores are percentages except stale-call counts. Each configuration uses 100 timelines and 500 probes; every condition retains C2 version selection.',
      'tab:retention-full',wide=True)
table('transfer.tex','lrrrr','Lifetime on C3 & Stale & Doubt & Stated & Pair',
      [[r['label'],*[f"{r[k]:.1f}" for k in ['stale','doubt','stated','pair']]] for r in d['lifetime']['transfer']['rows']],
      r'Lifetime transfer on 32 hidden-update test facts (\%). Lower stale answers can accompany greater false doubt and worse stated-update accuracy. This uses the lifetime branch extractor/judge.',
      'tab:transfer')
table('freshness.tex','lrr','Reader version & Stale & Ask',
      [[r['label'],r['stale_n'],r['ask_n']] for r in d['reader']['rows']],
      r'Reader phase 3 counts. The needed stay is shown by design. ``Ask'' counts unnecessary clarification on annotated still-valid probes; the two metrics have different denominators.',
      'tab:freshness')
table('pipeline.tex','lrrr','Config. & Timeline & History & Stale /360',
      [[r['label'],f"{100*r['timeline']/300:.1f}",f"{100*r['historical']/300:.1f}",r['stale']] for r in d['reader']['pipeline']['rows']],
      r'Pipeline phase 4: full-timeline success and historical recall (\%) on 300 new trip timelines, full archive. Extraction/retrieval gains come with historical and cancellation harms.',
      'tab:pipeline')

plt.rcParams.update({'font.family':'DejaVu Serif','font.size':8,'pdf.fonttype':42})
rows=d['reader']['rows'][:4]
labels=[r['label'].replace(' + ',' +\n') for r in rows]
fig,axs=plt.subplots(1,2,figsize=(6.35,2.25))
for ax, numerator, denominator, title, ceiling in [
    (axs[0],'stale_n','stale_d','Stale tool calls',65),
    (axs[1],'ask_n','ask_d','Unnecessary clarification',2.7)]:
    values=[100*r[numerator]/r[denominator] for r in rows]
    bars=ax.bar(np.arange(4),values,color=['#596776','#ac6238','#367c74','#326a9a'],width=.65)
    for bar,value in zip(bars,values):
        ax.text(bar.get_x()+bar.get_width()/2,value+ceiling*.025,f'{value:.1f}',ha='center',fontsize=8)
    ax.set_xticks(np.arange(4),labels)
    ax.set_ylim(0,ceiling)
    ax.set_title(title)
    ax.set_ylabel('Percent (lower is better)')
    ax.spines[['top','right']].set_visible(False)
    ax.grid(axis='y',color='.92',zorder=0)
    ax.set_axisbelow(True)
fig.tight_layout(pad=.8,w_pad=2)
for suffix in ['pdf','png']:
    fig.savefig(root/'figures'/f'freshness_tradeoffs.{suffix}',dpi=200)
plt.close(fig)
print('Generated six attributed team tables and the reader trade-off figure.')
