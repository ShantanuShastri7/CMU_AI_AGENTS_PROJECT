from __future__ import annotations

import ast
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

from .api import Cache, Client, content
from .config import endpoint, resolve_model
from .data import load_histories, select
from .metrics import latest_results, read_results
from .runner import append, model_identities
from .tokens import TokenCounter
from .types import BudgetExceeded, digest


def load_upstream_prompt(path):
    """Load only the official prompt function, avoiding unrelated optional imports.

    As with importing any Python module, use a trusted/pinned upstream checkout.
    The exact source file is hashed in the judge manifest.
    """
    tree = ast.parse(Path(path).read_text())
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'get_anscheck_prompt']
    if len(functions) != 1:
        raise ValueError('Expected get_anscheck_prompt in upstream evaluate_qa.py')
    namespace = {}
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['get_anscheck_prompt']


def judge(config, dataset, run_dir, upstream, output, cache_path='.cache/canvas.sqlite'):
    histories = load_histories(dataset)
    manifest = json.loads((Path(run_dir) / 'manifest.json').read_text())
    selected = select(histories, ids=set(manifest['selected_question_ids']))
    if digest([h.to_dict() for h in selected]) != manifest['dataset_sha256']:
        raise ValueError('Judge dataset/references differ from the generation run')
    questions = {q.id: q for h in histories for q in h.questions}
    rows = [r for r in latest_results(Path(run_dir) / 'results.jsonl')
            if r['status'] == 'ok' and r['metric'] == 'longmemeval_judge_required']
    if not rows:
        raise ValueError('No successful native LongMemEval predictions to judge')
    prompt_fn = load_upstream_prompt(upstream)
    identity = {'upstream_sha256': hashlib.sha256(Path(upstream).read_bytes()).hexdigest(),
                'models': model_identities(config)['judge'], 'settings': resolve_model(config, 'judge'),
                'prediction_sha256': digest(rows), 'dataset_sha256': digest([h.to_dict() for h in load_histories(dataset)]),
                'label': 'upstream LongMemEval rubric; configured judge model (report model differences)'}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = output.with_suffix(output.suffix + '.manifest.json')
    if manifest.exists() and json.loads(manifest.read_text()) != identity:
        raise ValueError('Judge output belongs to different predictions/rubric/model; use new output path')
    manifest.write_text(json.dumps(identity, indent=2))
    client = Client(Cache(cache_path), TokenCounter(), config.get('budget'))
    done = {(r['question_id'], r['condition'], r.get('replicate', 0)) for r in read_results(output) if r['status'] == 'ok'}
    try:
        for row in rows:
            key = row['question_id'], row['condition'], row.get('replicate', 0)
            if key in done:
                continue
            q = questions[row['question_id']]
            prompt = prompt_fn(q.category, q.text, q.answers[0], row['prediction'], abstention=q.abstention)
            response = client.complete(resolve_model(config, 'judge'), [{'role': 'user', 'content': prompt}], role='judge')
            label = content(response).strip().lower()
            # Stricter parsing than upstream substring-'yes': malformed judgments are not silent false labels.
            valid = label.rstrip('.') in {'yes', 'no'} and response.finish_reason == 'stop'
            append(output, {'question_id': key[0], 'condition': key[1], 'replicate': key[2],
                'status': 'ok' if valid else 'invalid_judgment', 'score': float(label.startswith('yes')) if valid else None,
                'response': label, 'usage': asdict(response.usage), 'cache_hit': response.cache_hit})
            if not valid:
                if response.cache_key:
                    client.cache.delete(response.cache_key)
                raise ValueError('Judge did not return a complete yes/no answer. Check reasoning mode/output cap on development data before continuing.')
    except BudgetExceeded as exc:
        print(str(exc))
    finally:
        append(output.with_suffix(output.suffix + '.usage.jsonl'), {'attempts': client.attempts,
            'physical_success_usage': asdict(client.physical_usage), 'cache_hits': client.cache_hits})
        client.cache.db.close()
    successful = {(r['question_id'], r['condition'], r.get('replicate', 0))
                  for r in read_results(output) if r['status'] == 'ok'}
    expected = {(r['question_id'], r['condition'], r.get('replicate', 0)) for r in rows}
    return {'planned_judgments': len(expected), 'successful_judgments': len(expected & successful),
            'all_planned_judged': expected <= successful}
