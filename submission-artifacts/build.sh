#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build

if command -v latexmk >/dev/null 2>&1; then
  latexmk -pdf -interaction=nonstopmode -halt-on-error \
    -outdir=build -jobname=report-draft main.tex
  cp build/report-draft.pdf report-draft.pdf
elif command -v tectonic >/dev/null 2>&1; then
  tectonic --keep-logs --keep-intermediates --outdir build main.tex
  cp build/main.pdf report-draft.pdf
else
  echo "Install a TeX distribution with latexmk, or Tectonic; alternatively upload report-source.zip to Overleaf." >&2
  exit 1
fi
echo "Built $(pwd)/report-draft.pdf"
echo "Review the PDF and verify that main text through Team Member Contributions is at most 9 pages."
