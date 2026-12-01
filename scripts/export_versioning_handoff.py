"""Export frozen versioning evidence and prepared data. Local I/O only."""
from pathlib import Path
import gzip
import hashlib
import json
import shutil
import tarfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'artifacts/versioning-final'

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def fingerprint():
    files = {p.name:p.read_text() for p in sorted((ROOT/'memory_canvas').glob('*.py'))}
    return hashlib.sha256(json.dumps(files,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    mapping = []
    def copy(source, dest, restore_to=None):
        src, dst=ROOT/source, OUT/dest
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,dst)
        if restore_to:
            mapping.append({'file':dest,'restore_to':restore_to,'sha256':sha(src),'encoding':'plain'})
    for name in ['fact6k','lme-s']:
        src=ROOT/f'data/prepared/{name}.jsonl'
        dst=OUT/f'prepared/{name}.jsonl.gz'
        dst.parent.mkdir(parents=True,exist_ok=True)
        with src.open('rb') as fin,dst.open('wb') as raw:
            with gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0,compresslevel=6) as fout:
                shutil.copyfileobj(fin,fout)
        mapping.append({'file':str(dst.relative_to(OUT)),'restore_to':str(src.relative_to(ROOT)),
                        'sha256':sha(src),'encoding':'gzip'})
        copy(f'data/prepared/{name}.jsonl.manifest.json',f'prepared/{name}.jsonl.manifest.json',
             f'data/prepared/{name}.jsonl.manifest.json')
    for name in ['facts-dev','facts-test','lme-dev','lme-test']:
        rel=f'selections/{name}.json'
        copy('data/prepared/'+rel,rel,'data/prepared/'+rel)
    frozen=fingerprint()
    for phase in ['test-facts','test-lme']:
        src=ROOT/'runs/research-sail-v7'/phase
        recorded=json.loads((src/'manifest.json').read_text())['code_sha256']
        if frozen != recorded:
            raise SystemExit('Code differs from frozen final runs; do not export as final code.')
        for name in ['results.jsonl','manifest.json','table.json','summary.json','invocations.jsonl',
                     'judgments.jsonl','judgments.jsonl.manifest.json','judgments.jsonl.usage.jsonl']:
            if (src/name).exists():
                rel=f'{phase}/{name}'
                copy(f'runs/research-sail-v7/{rel}',rel,f'runs/research-sail-v7/{rel}')
    store_targets=[]
    with tarfile.open(OUT/'fact-stores.tar.gz','w:gz') as archive:
        for phase in ['test-facts','test-lme']:
            for src in sorted((ROOT/'runs/research-sail-v7'/phase/'stores').glob('*.json')):
                target=str(src.relative_to(ROOT))
                archive.add(src,arcname=target,recursive=False)
                store_targets.append({'restore_to':target,'sha256':sha(src)})
    copy('vendor/LongMemEval/src/evaluation/evaluate_qa.py','upstream/evaluate_qa.py',
         'vendor/LongMemEval/src/evaluation/evaluate_qa.py')
    copy('vendor/LongMemEval/LICENSE','upstream/LICENSE','vendor/LongMemEval/LICENSE')
    for phase in ['test-facts','test-lme']:
        copy(f'runs/research-sail-v6/{phase}/invocations.jsonl',f'ledgers/v6-{phase}-invocations.jsonl')
    files=[{'file':str(p.relative_to(OUT)),'size':p.stat().st_size,'sha256':sha(p)}
           for p in sorted(OUT.rglob('*')) if p.is_file() and p.name not in {'FILE_MANIFEST.json','README.md','TEAMMATE_REPLY.md'}]
    manifest={'code_sha256':frozen,'run_root':'runs/research-sail-v7','files':files,
              'restore_files':mapping,'store_archive':'fact-stores.tar.gz','store_files':store_targets,
              'note':'No API credentials or request cache. Original predictions/judgments apply only to original conditions.'}
    (OUT/'FILE_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(f'Exported {len(files)} files and {len(store_targets)} stores/audits; {sum(f["size"] for f in files)/1e6:.2f} MB.')

if __name__=='__main__':
    main()
