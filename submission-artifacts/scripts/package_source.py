"""Create a standalone writing/Overleaf ZIP; exclude build/runtime artifacts."""
from pathlib import Path
import hashlib
import json
import zipfile

root=Path(__file__).resolve().parents[1]
files=[]
for p in root.rglob('*'):
    if not p.is_file():continue
    rel=p.relative_to(root)
    if any(part in {'build','__pycache__','archive'} for part in rel.parts):continue
    if p.name in {'report-source.zip','SOURCE_MANIFEST.json'}:continue
    if p.suffix not in {'.tex','.sty','.bst','.bib','.md','.py','.sh','.json','.png','.pdf'} and p.name!='.gitignore':continue
    files.append(p)
manifest={'description':'Integrated team ACL source; teammate values retain author-handoff provenance.',
          'files':[{'path':str(p.relative_to(root)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(files)]}
(root/'SOURCE_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
files.append(root/'SOURCE_MANIFEST.json')
with zipfile.ZipFile(root/'report-source.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
    for p in sorted(files):archive.write(p,p.relative_to(root))
with zipfile.ZipFile(root/'report-source.zip') as archive:
    assert archive.testzip() is None
    assert 'main.tex' in archive.namelist()
print(f'Packaged {len(files)} files, {(root/"report-source.zip").stat().st_size:,} bytes.')
