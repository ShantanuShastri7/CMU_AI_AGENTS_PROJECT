"""Generate a readable Markdown companion using Pandoc; no model calls."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
(root/'build').mkdir(exist_ok=True)
# Pandoc understands the document macros but need not parse ACL's TeX layout
# internals when making a non-paginated reading copy.
source = (root/'main.tex').read_text().replace(r'\usepackage[preprint]{acl}', '')
with tempfile.TemporaryDirectory(prefix='reading-copy-', dir=root/'build') as tmp:
    inp = Path(tmp)/'input.tex'
    inp.write_text(source)
    subprocess.run(['pandoc', str(inp), '--from=latex', '--to=gfm', '--citeproc',
                    '--bibliography=references.bib', '--standalone',
                    '--metadata=reference-section-title:References',
                    '--template=scripts/reading-copy.template.md',
                    '--output=report-draft.md'], cwd=root, check=True)
out = root/'report-draft.md'
text = out.read_text()
for name in ['paired_differences', 'amortization', 'freshness_tradeoffs']:
    text = text.replace(f'<embed src="figures/{name}.pdf" />',
                        f'<img src="figures/{name}.png" alt="{name.replace("_", " ")}" />')
text = text.replace('<span style="color: blue!65!black">', '<span>')
out.write_text(text)
print('Generated report-draft.md reading copy.')
