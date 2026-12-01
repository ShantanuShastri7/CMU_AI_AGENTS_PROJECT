# Integration verification — 1 December 2026

- All three teammate source markdowns are preserved unchanged with SHA-256 provenance.
- The integrated source contains every required course section, all four authors, nine bibliography entries, and attributed branch results.
- Source checks pass for 26 TeX files: included files, figure paths, citation keys, labels, official ACL checksums, teammate handoff checksums and complete versioning coverage.
- The original memory implementation is unchanged. Its fingerprint still matches both final run manifests: `89131e16e1d16e7877e42aaf226307a22c80ab78d431781c4d9b1466f96bf368`.
- The existing 98 offline unit tests pass.
- The portable handoff was restored into an empty temporary directory, including original prepared datasets, frozen selections, predictions, judgments, evaluator and 104 fact-store/audit files.
- Recounting that restored package reproduces FactConsolidation correct counts `25/15/44/45/41` and LongMemEval `16/17/19/16/16`, in Raw RAG/C0/C1/C2/C3 order. All original answer records remain scored.
- Rebuilding retrieval directly from the saved fact stores matches **all 750 serialized views exactly**: 500 FactConsolidation, 250 LongMemEval. No extraction or reader calls are needed for this check.
- The three scientific figure previews were visually inspected; the new reader trade-off figure uses explicit different denominators/scales. Tables are generated from the audited versioning snapshot or attributed teammate transcription.
- No new paid inference, lifetime predictions, or combined experiments were launched.

## Unresolved external checks

The installed Tectonic runtime crashes during macOS system-configuration initialization. The report PDF, line wrapping, bibliography rendering and final main-text page count therefore remain unverified. The Overleaf source ZIP is the compilation deliverable; review its output before submission. The nine-page limit has not been claimed as verified.

Only the supplied teammate handoff documents are available locally for the other branches. Their numbers were integrated and checked against those documents, not independently reproduced from missing raw results. The report states that evidence boundary.

GitHub access and publication status are recorded separately in the local `publication-artifacts/PUBLICATION_STATUS.md`. A local commit is not proof of a remote push.
