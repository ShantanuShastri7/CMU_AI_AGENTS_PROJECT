#!/usr/bin/env bash
# Push the already-created snapshot commit from its portable bundle.
# Run explicitly from a terminal that can reach/authenticate to GitHub.
set -euo pipefail
CANVAS_PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CANVAS_BUNDLE="$CANVAS_PROJECT_ROOT/publication-artifacts/CMU_AI_AGENTS_PROJECT-submission.bundle"
CANVAS_PUBLISH_BRANCH="submission/integrated-memory-2026-12-01"
if [[ ! -f "$CANVAS_BUNDLE" ]]; then
  printf '%s\n' "Missing local publication bundle: $CANVAS_BUNDLE" >&2
  exit 1
fi
CANVAS_PUBLISH_DIR="$(mktemp -d "${TMPDIR:-/tmp}/cmu-project-publish.XXXXXX")"
git clone --branch "$CANVAS_PUBLISH_BRANCH" "$CANVAS_BUNDLE" "$CANVAS_PUBLISH_DIR/repository"
git -C "$CANVAS_PUBLISH_DIR/repository" remote set-url origin \
  https://github.com/ShantanuShastri7/CMU_AI_AGENTS_PROJECT.git
git -C "$CANVAS_PUBLISH_DIR/repository" push --set-upstream origin "$CANVAS_PUBLISH_BRANCH"
printf 'Pushed snapshot branch %s. Local checkout: %s/repository\n' "$CANVAS_PUBLISH_BRANCH" "$CANVAS_PUBLISH_DIR"
printf '%s\n' 'Existing main and teammate branches were not force-pushed or replaced.'
