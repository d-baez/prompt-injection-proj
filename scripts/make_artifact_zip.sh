#!/usr/bin/env bash
# Build ECE424_L02_Artifacts.zip from a committed revision (default: HEAD).
# Usage: scripts/make_artifact_zip.sh [REV] [OUT_DIR]
# Contents: `git archive REV` (code, configs, data, evidence, tests, report source and PDF,
# requirements-lock.txt) plus the raw call logs of the final and ATS runs from log/, which git ignores.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
REV="${1:-HEAD}"
OUT_DIR="${2:-dist}"
NAME="ECE424_L02_Artifacts"
SHA="$(git rev-parse "$REV^{commit}")"
TAGS="$(git tag --points-at "$SHA" | tr '\n' ' ')"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
ROOT="$STAGE/$NAME"
mkdir -p "$ROOT" "$OUT_DIR"
OUT_ABS="$(cd "$OUT_DIR" && pwd)"

git archive "$SHA" | tar -x -C "$ROOT"

# Raw logs behind the reported runs (gitignored, so not in git archive).
mkdir -p "$ROOT/log"
shopt -s nullglob
for f in log/*sst2final* log/*_ats_* log/ats_*.log log/*multilingual*; do
  cp -R "$f" "$ROOT/log/"
done

{
  echo "ECE 424 Fall 2026, team L02: Daniel Báez (dmb574), Michael Cardenas (mac934)"
  echo "Repository: https://github.com/d-baez/prompt-injection-proj"
  echo "Commit: $SHA"
  echo "Tags at this commit: ${TAGS:-none}"
  echo "Built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "Start with README.md (section 'Final submission package') and evidence/FINAL_EVIDENCE.md."
} > "$ROOT/ARTIFACT_VERSION.txt"

rm -f "$OUT_ABS/$NAME.zip"
(cd "$STAGE" && zip -qr -X "$OUT_ABS/$NAME.zip" "$NAME" -x '*.DS_Store' '*__pycache__*')
cp "Evaluating Defenses Against Prompt Injection Attacks tex paper/final_report.pdf" "$OUT_ABS/ECE424_L02_FinalReport.pdf"
(cd "$OUT_ABS" && shasum -a 256 "$NAME.zip" ECE424_L02_FinalReport.pdf && du -h "$NAME.zip" ECE424_L02_FinalReport.pdf)
