"""Check the standalone paper source and bundled evidence without API calls."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
tex_files = sorted(ROOT.glob('*.tex')) + sorted((ROOT/'sections').glob('*.tex')) + sorted((ROOT/'tables').glob('*.tex'))
text = '\n'.join(p.read_text() for p in tex_files)
errors = []
for name in re.findall(r'\\input\{([^}]+)\}', text):
    if not (ROOT/(name+'.tex')).is_file():
        errors.append(f'Missing input: {name}')
for name in re.findall(r'\\includegraphics(?:\[[^]]*\])?\{([^}]+)\}', text):
    if not (ROOT/name).is_file():
        errors.append(f'Missing figure: {name}')
labels = re.findall(r'\\label\{([^}]+)\}', text)
if len(labels) != len(set(labels)):
    errors.append('Duplicate LaTeX label')
for label in re.findall(r'\\(?:eqref|ref)\{([^}]+)\}', text):
    if label not in labels:
        errors.append(f'Undefined label: {label}')
bib_keys = set(re.findall(r'@\w+\{([^,]+),', (ROOT/'references.bib').read_text()))
for group in re.findall(r'\\cite\w*(?:\[[^]]*\])*\{([^}]+)\}', text):
    for key in group.split(','):
        if key.strip() not in bib_keys:
            errors.append(f'Unknown citation: {key}')
for item in json.loads((ROOT/'acl_style_provenance.json').read_text())['files']:
    actual = hashlib.sha256((ROOT/item['file']).read_bytes()).hexdigest()
    if actual != item['sha256']:
        errors.append(f'ACL style checksum changed: {item["file"]}')
for item in json.loads((ROOT/'sources/PROVENANCE.json').read_text()):
    actual=hashlib.sha256((ROOT/'sources'/item['file']).read_bytes()).hexdigest()
    if actual!=item['sha256']:
        errors.append(f'Teammate handoff checksum changed: {item["file"]}')
team=json.loads((ROOT/'data/team_results.json').read_text())
for branch in ['lifetime','retention','reader']:
    if not (ROOT/team[branch]['source']).is_file():
        errors.append(f'Missing attributed team source: {branch}')
data = json.loads((ROOT/'data/verified_stats.json').read_text())
for key, expected in [('test-facts',500), ('test-lme',250)]:
    s = data[key]['summary']
    if not (s['all_planned_scored'] and s['all_planned_successful'] and s['scored_records'] == expected):
        errors.append(f'Incomplete evidence: {key}')
for dataset, count in [('facts-dev',10),('facts-test',100),('lme-dev',6),('lme-test',50)]:
    s = json.loads((ROOT/f'data/selections/{dataset}.json').read_text())
    if len(s['question_ids']) != count:
        errors.append(f'Unexpected selection size: {dataset}')
    if s['dataset_sha256'] != data['selections'][dataset]['dataset_sha256']:
        errors.append(f'Selection dataset mismatch: {dataset}')
required = ['Abstract','Introduction','Related Work','Data','Method','Results','Discussion',
            'Conclusion and Future Work','Limitations','Ethical Considerations','Team Member Contributions']
for section in required:
    needle = r'\begin{abstract}' if section == 'Abstract' else '{'+section+'}'
    if needle not in text:
        errors.append(f'Missing required section: {section}')
if errors:
    raise SystemExit('\n'.join(errors))
print(f'Source checks passed: {len(tex_files)} TeX files; {len(bib_keys)} references; 750 scored held-out records.')
print('This check does not compile LaTeX or verify report pagination/layout.')
