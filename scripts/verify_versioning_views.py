"""Rebuild saved benchmark memory views from fact stores; never calls a model."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from memory_canvas.data import load_histories
from memory_canvas.memory import FactCanvas
from memory_canvas.metrics import latest_results
from memory_canvas.runner import code_fingerprint
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import Fact, QueryPlan, digest

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data-root',type=Path,default=Path(__file__).resolve().parents[1])
    ap.add_argument('--output',type=Path)
    args=ap.parse_args()
    report={'model_calls':0,'code_sha256':code_fingerprint(),'datasets':{}}
    for label,prepared in [('test-facts','fact6k'),('test-lme','lme-s')]:
        run=args.data_root/'runs/research-sail-v7'/label
        manifest=json.loads((run/'manifest.json').read_text())
        if report['code_sha256']!=manifest['code_sha256']:
            raise SystemExit('Memory implementation differs from the frozen run.')
        rows=latest_results(run/'results.jsonl')
        selected={r['history_id'] for r in rows}
        histories={h.id:h for h in load_histories(args.data_root/f'data/prepared/{prepared}.jsonl') if h.id in selected}
        views={}
        for hid,h in histories.items():
            saved=json.loads((run/'stores'/f'{digest(hid)[:24]}.json').read_text())
            facts=[Fact(**item) for item in saved['facts']]
            views[hid]=FactCanvas(h,facts,TokenCounter(),2048,8,4000)
        count=0
        for row in rows:
            h=histories[row['history_id']]
            q=next(q for q in h.questions if q.id==row['question_id'])
            plan=QueryPlan(**row['plan'])
            actual=views[h.id].retrieve(plan.terms or q.text,plan,row['condition'],q.date).text
            if row['retrieved_contexts']!=[actual]:
                raise SystemExit(f'View mismatch: {label} {q.id} {row["condition"]}')
            count+=1
        if count!=manifest['planned_records']:raise SystemExit('Incomplete view replay coverage')
        report['datasets'][label]={'matched_views':count,'histories':len(histories)}
        print(f'{label}: {count}/{count} exact serialized memory views match.',flush=True)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
    print('Replay complete. No reader, extractor, predictor, or judge calls.')

if __name__=='__main__':main()
