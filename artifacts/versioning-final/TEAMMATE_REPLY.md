# Reply to Mingxi

Yes—I've assembled the exact final harness and all five requested artifacts in `artifacts/versioning-final/` on the prepared branch `submission/integrated-memory-2026-12-01`. **Check `publication-artifacts/PUBLICATION_STATUS.md` for the actual commit and whether the push succeeded; don't assume the branch is already on GitHub.**

1. The branch snapshot includes `scripts/research.sh` and the final code. Its experimental source fingerprint matches both final run manifests: `89131e16e1d16e7877e42aaf226307a22c80ab78d431781c4d9b1466f96bf368`.
2. The frozen selections are `artifacts/versioning-final/selections/facts-test.json` (100 questions) and `lme-test.json` (50 histories). Dev selections are included too; please use the files rather than regenerating from seeds.
3. The prepared FactConsolidation file is `prepared/fact6k.jsonl.gz`. I also included the exact prepared LongMemEval file so the dataset hashes match.
4. The original LongMemEval labels are `test-lme/judgments.jsonl`, alongside original predictions, judge manifest and rubric. You can use these without a key to match my baseline. New predictions need new judging; please use your own course Fireworks key with `accounts/fireworks/models/glm-5p3`, not GLM Flash. I can't share my course key/credit entitlement.
5. The requested summary is `test-facts/table.json`. Expected correct counts in Raw RAG/C0/C1/C2/C3 order are **25/15/44/45/41 out of 100**. LongMemEval is **16/17/19/16/16 out of 50**.

I included the saved fact stores and audits so your adapter can add end-date metadata after extraction, before `FactCanvas` retrieval. Please load these explicitly: the ordinary `run` CLI does not automatically read `stores/` as its extraction cache. That avoids repeating the expensive ingestion. The package README has a local restore command and a small loading example.

One protocol point: FactConsolidation is undated, so a days-based lifetime should leave it unchanged rather than invent dates. On LongMemEval, let's preserve source-stated dates, keep predicted expiry provenance separate, and report stated/current/historical harm alongside accuracy. Please write variants to new output roots and keep the original C1–C3 results frozen.
