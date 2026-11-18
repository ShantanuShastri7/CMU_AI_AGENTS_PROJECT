"""Build the pre-read PDF from its Markdown source using Pandoc and Tectonic."""

from pathlib import Path
import argparse
import re
import subprocess

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", nargs="?", default="llm_agents_project_preread.md")
args = parser.parse_args()
source = (ROOT / args.source).resolve()
metadata = dict(re.findall(r'(?m)^(title|subtitle|date):\s*"(.*)"$', source.read_text()))
BUILD = ROOT / ".preread_build"
BUILD.mkdir(exist_ok=True)
STEM = source.stem

body = subprocess.check_output(
    ["pandoc", str(source), "-t", "latex", "--wrap=none"],
    text=True,
)

# Use core LaTeX tabular so the PDF builds with the locally cached TeX bundle.
table_number = 0
def table_start(match):
    global table_number
    count = match.group(0).count(r"\real{")
    if count == 0:
        simple = re.search(r"@\{\}([lcr]+)@\{\}", match.group(0))
        count = len(simple.group(1))
    layouts = [
        [0.25, 0.25, 0.25, 0.25],
        [0.28, 0.52, 0.20],
        [0.26, 0.10, 0.64],
        [0.14, 0.43, 0.43],
    ]
    if STEM == "llm_agents_two_ideas_preread":
        layouts = [
            [0.25, 0.37, 0.38],
            [0.10, 0.24, 0.66],
            [0.23, 0.20, 0.32, 0.25],
            [0.14, 0.66, 0.20],
        ]
    widths = layouts[table_number]
    if len(widths) != count:
        raise ValueError(f"Table {table_number + 1} has an unexpected column count")
    table_number += 1
    subtract = 8 * (count - 1) / count
    columns = "".join(
        rf"p{{\dimexpr {width:.6f}\linewidth-{subtract:.4f}pt\relax}}"
        for width in widths
    )
    return rf"\begin{{center}}\small\begin{{tabular}}{{@{{}}{columns}@{{}}}}\toprule"

body = re.sub(
    r"\\begin\{longtable\}\[\]\{.*?\\toprule\\noalign\{\}",
    table_start,
    body,
    flags=re.S,
)
body = body.replace(r"\endhead", "")
body = body.replace(r"\bottomrule\noalign{}" + "\n" + r"\endlastfoot", "")
body = body.replace(r"\end{longtable}", r"\bottomrule\end{tabular}\end{center}")
body = body.replace(r"\midrule\noalign{}", r"\midrule")
body = body.replace("×", r"$\times$")

def ragged_cells(match):
    rows = match.group(1).strip().split(r"\\")
    output = []
    for row in rows:
        if row.strip():
            cells = row.strip().split(" & ")
            output.append(" & ".join(r"\tabcell{" + c + "}" for c in cells) + r"\\[2pt]")
    return r"\midrule" + "\n" + "\n".join(output) + "\n" + r"\bottomrule"

body = re.sub(r"\\midrule(.*?)\\bottomrule", ragged_cells, body, flags=re.S)

# Every major section starts on a fresh page; the opening brief follows the title.
first_section = True
def section_break(match):
    global first_section
    if first_section:
        first_section = False
        return match.group(0)
    return r"\clearpage" + "\n" + match.group(0)

body = re.sub(r"\\section\{", section_break, body)

header = r"""\documentclass[10pt,letterpaper]{article}
\DeclareFontFamily{TU}{preread}{}
\DeclareFontShape{TU}{preread}{m}{n}{<-> "[Preread-Regular.ttf]:mapping=tex-text"}{}
\DeclareFontShape{TU}{preread}{bx}{n}{<-> "[Preread-Bold.ttf]:mapping=tex-text"}{}
\DeclareFontShape{TU}{preread}{m}{it}{<-> "[Preread-Italic.ttf]:mapping=tex-text"}{}
\DeclareFontShape{TU}{preread}{bx}{it}{<-> "[Preread-BoldItalic.ttf]:mapping=tex-text"}{}
\renewcommand{\familydefault}{preread}
\DeclareMathSizes{9}{10}{7}{5}
\DeclareMathSizes{10.5}{10}{7}{5}
\usepackage[margin=0.66in,footskip=0.30in]{geometry}
\usepackage{enumitem}
\usepackage{booktabs}
\usepackage{titlesec}
\usepackage[hidelinks]{hyperref}
\hypersetup{pdftitle={__TITLE__},
pdfsubject={Team discussion pre-read and Project Hours preparation, November 2026},
pdfauthor={Project team discussion draft}}
\setlength{\parindent}{0pt}
\setlength{\parskip}{5pt}
\setlength{\tabcolsep}{4pt}
\renewcommand{\arraystretch}{1.22}
\newcommand{\tabcell}[1]{\begin{minipage}[t]{\linewidth}\raggedright #1\end{minipage}}
\setlist[itemize]{leftmargin=1.25em,itemsep=3pt,topsep=3pt,parsep=0pt}
\setlist[enumerate]{leftmargin=1.4em,itemsep=4pt,topsep=3pt,parsep=0pt}
\providecommand{\tightlist}{\setlength{\itemsep}{3pt}\setlength{\parskip}{0pt}}
\setcounter{secnumdepth}{0}
\titleformat{\section}{\Large\bfseries}{}{0pt}{}
\titleformat{\subsection}{\normalsize\bfseries}{}{0pt}{}
\titlespacing*{\section}{0pt}{0pt}{9pt}
\titlespacing*{\subsection}{0pt}{9pt}{4pt}
\emergencystretch=2em
\widowpenalty=10000
\clubpenalty=10000
\begin{document}
\fontsize{10.5}{12.8}\selectfont
{\fontsize{24}{27}\selectfont\bfseries __DISPLAY_TITLE__\par}
\vspace{3pt}
{\large __SUBTITLE__\par}
{__DATE__\hfill Discussion draft\par}
\vspace{6pt}\hrule\vspace{12pt}
"""

def escape_tex(value):
    replacements = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%",
                    "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}"}
    return "".join(replacements.get(char, char) for char in value)

title = escape_tex(metadata["title"])
display_title = title.replace(" for ", r"\\for ", 1)
header = (header.replace("__TITLE__", title)
          .replace("__DISPLAY_TITLE__", display_title)
          .replace("__SUBTITLE__", escape_tex(metadata["subtitle"]))
          .replace("__DATE__", escape_tex(metadata["date"])))

tex = BUILD / f"{STEM}.tex"
tex.write_text(header + body + "\n\\end{document}\n", encoding="utf-8")
# A local bundle avoids Tectonic's network initialization in restricted sessions.
cache = Path.home() / "Library/Caches/Tectonic/bundles/data"
bundles = sorted(p for p in cache.iterdir() if p.is_dir())
bundle = BUILD / "texbundle"
bundle.mkdir(exist_ok=True)
for source in bundles:
    for item in source.iterdir():
        destination = bundle / item.name
        if item.is_file() and not destination.exists():
            destination.symlink_to(item)
(bundle / "SHA256SUM").write_text(bundles[0].name + "\n")
for alias, filename in {
    "Regular": "Arial.ttf", "Bold": "Arial Bold.ttf",
    "Italic": "Arial Italic.ttf", "BoldItalic": "Arial Bold Italic.ttf",
}.items():
    destination = bundle / f"Preread-{alias}.ttf"
    if not destination.exists():
        destination.symlink_to(Path("/System/Library/Fonts/Supplemental") / filename)
subprocess.run(
    ["tectonic", "--only-cached", "--bundle", str(bundle),
     "--keep-logs", "--outdir", str(BUILD), str(tex)],
    check=True,
)
(ROOT / f"{STEM}.pdf").write_bytes((BUILD / f"{STEM}.pdf").read_bytes())
print(f"Created {ROOT / f'{STEM}.pdf'}")
