"""Verify/restore the final evidence without downloading data or calling models."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--restore',action='store_true',help='Restore into --dest-root; existing different files are refused.')
    ap.add_argument('--dest-root',type=Path,default=ROOT)
    args=ap.parse_args()
    src=ROOT/'artifacts/versioning-final'
    manifest=json.loads((src/'FILE_MANIFEST.json').read_text())
    for item in manifest['files']:
        p=src/item['file']
        if p.stat().st_size!=item['size'] or sha(p)!=item['sha256']:
            raise SystemExit(f'Archive hash mismatch: {item["file"]}')
    print(f'Package hashes verified: {len(manifest["files"])} files. No model calls.')
    if not args.restore:return
    dest=args.dest_root.resolve()
    dest.mkdir(parents=True,exist_ok=True)
    def target(name):
        p=(dest/name).resolve()
        if not p.is_relative_to(dest):raise ValueError('Unsafe restoration path')
        return p
    # Preflight every existing destination before writing anything.
    for item in manifest['restore_files']+manifest['store_files']:
        p=target(item['restore_to'])
        if p.exists() and sha(p)!=item['sha256']:
            raise SystemExit(f'Refusing to overwrite different file: {p}; use an empty --dest-root.')
    def install(stream,name,expected):
        p=target(name)
        if p.exists():return
        p.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
            tmp=Path(f.name)
            try:
                shutil.copyfileobj(stream,f)
                f.flush()
                if sha(tmp)!=expected:raise ValueError(f'Restored hash mismatch: {name}')
                tmp.replace(p)
            finally:
                tmp.unlink(missing_ok=True)
    for item in manifest['restore_files']:
        p=src/item['file']
        opener=gzip.open if item['encoding']=='gzip' else open
        with opener(p,'rb') as f:install(f,item['restore_to'],item['sha256'])
    expected={x['restore_to']:x['sha256'] for x in manifest['store_files']}
    with tarfile.open(src/manifest['store_archive'],'r:gz') as archive:
        members=archive.getmembers()
        if {m.name for m in members}!=set(expected):raise ValueError('Unexpected store archive members')
        for member in members:
            if not member.isfile():raise ValueError('Only regular fact-store files are permitted')
            with archive.extractfile(member) as f:install(f,member.name,expected[member.name])
    print(f'Restored frozen data, selections, predictions, judgments, evaluator, and {len(expected)} stores/audits to {dest}.')
    print('Saved stores are an offline FactCanvas input; the standard run command does NOT load them as an extraction cache.')

if __name__=='__main__':main()
