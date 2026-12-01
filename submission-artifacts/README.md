# Integrated team report

The report now integrates all four supplied studies: Shantanu's version selection, Prithiraj's storage retention, Mingxi's predicted lifetimes, and Sanath's reader freshness/pipeline analysis. It reports matched comparisons within each study and does not manufacture an all-component result.

## Read or compile

- `report-draft.md`: generated reading copy, including tables and figures.
- `main.tex`: authoritative ACL LaTeX source; editable prose is under `sections/`.
- `report-source.zip`: standalone Overleaf package; select `main.tex`, pdfLaTeX.
- `COMBINED_ABLATION_PLAN.md`: optional new runs, separated from completed results.
- `../artifacts/versioning-final/TEAMMATE_REPLY.md`: response and requested files for Mingxi.
- `../publication-artifacts/PUBLICATION_STATUS.md`: actual local commit/push outcome (created after committing).

From the project root, compile with:

```bash
bash submission-artifacts/build.sh
```

The script uses latexmk/pdfLaTeX or Tectonic and writes `report-draft.pdf` only after a successful compile. No model calls are made. The installed Tectonic failed again in this assistant environment with a macOS system-configuration/reqwest panic. No report PDF or final page count has been verified here. Use Overleaf or a normal local TeX environment and inspect the rendered result. The course requires 6–9 main-text pages, at most 9; references and appendix are excluded. Do not alter ACL margins or font sizes to force a page count.

## Completed integration

All required course sections are present: abstract, introduction, related work, data, method, results, discussion, conclusion/future work, limitations, ethics and team contributions. All four authors are named; author order and contribution wording should be approved by the team.

The main results include the versioning controls, uncertain 3–4 point retention gains, the two-reader lifetime factorial, lifetime transfer harms, reader cue ablations, and pipeline gains alongside historical/cancellation failures. The appendix provides detailed protocols, further tables, development context, token/time accounting and provenance. There is no pooled cross-study leaderboard.

The original versioning-only package is preserved in `archive/versioning-only-2026-11-29.zip`.

## Evidence and source status

- `data/verified_stats.json`: locally audited versioning snapshot, preserving all 750 scored held-out records.
- `data/team_results.json`: attributed transcription from the teammate handoffs, not an independent recount.
- `sources/`: the three unchanged supplied reports with SHA-256 provenance. Their raw outputs/code are not all present in this workspace; the report states that limitation.
- `data/selections/`: the frozen versioning dev/test selections.
- `../artifacts/versioning-final/`: portable prepared data, stores, predictions, judgments and manifests, separately packaged because they are not needed to compile the paper.

Primary-source bibliography entries are in `references.bib`. The official [ACL style repository](https://github.com/acl-org/acl-style-files) supplies `acl.sty` and `acl_natbib.bst`; unchanged file checksums and retrieval details are in `acl_style_provenance.json`. The paper uses 11-point article text and ACL preprint mode for a named, paginated course report.

## Refresh assets and checks

Use a Python environment containing matplotlib and NumPy for plots. Pandoc is needed only to regenerate the Markdown reading copy. Prebuilt assets are included for Overleaf.

```bash
python submission-artifacts/scripts/build_assets.py
python submission-artifacts/scripts/build_team_assets.py
python submission-artifacts/scripts/check_source.py
python submission-artifacts/scripts/build_reading_copy.py
```

These commands are local and do not run inference. The source checker verifies inputs, citations, labels, source checksums and baseline coverage; it does not replace TeX compilation or visual inspection. Generated tables should be updated through their data snapshots/scripts, not edited independently.

Follow `INTEGRATION_CHECKLIST.md` before submission. The optional combined ablations are not required to state the completed results honestly.
