#!/usr/bin/env bash
# Build ECE424_L02_Artifacts.zip from a committed revision (default: HEAD).
# Usage: scripts/make_artifact_zip.sh [REV] [OUT_DIR]
# Contents: `git archive REV` (code, configs, data, evidence, tests, report source and PDF,
# requirements-lock.txt) plus the raw call logs of the final, synthetic-resume ATS and multilingual runs from log/,
# which git ignores. Logs of the real-resume runs (*_ats_hf_*) are left out: their prompts contain the resumes, and
# that dataset lists no license.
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
  [[ "$f" == *_ats_hf_* ]] && continue  # real resumes: do not redistribute
  cp -R "$f" "$ROOT/log/"
done
if find "$ROOT" -name '*_ats_hf_*.txt' | grep -q .; then
  echo "error: real-resume logs ended up in the artifact" >&2
  exit 1
fi

{
  echo "ECE 424 Fall 2026, team L02: Daniel Báez (dmb574), Michael Cardenas (mac934)"
  echo "Repository: https://github.com/d-baez/prompt-injection-proj"
  echo "Commit: $SHA"
  echo "Tags at this commit: ${TAGS:-none}"
  echo "Built: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "Start with README.md (section 'Final submission package') and evidence/FINAL_EVIDENCE.md."
  echo "Omitted: raw logs of the real-resume runs (log/*_ats_hf_*), because their prompts contain resumes from a" \
    "dataset with no listed license. Their scored responses are in evidence/ats_*/ats_hf/."
} > "$ROOT/ARTIFACT_VERSION.txt"

rm -f "$OUT_ABS/$NAME.zip"
(cd "$STAGE" && zip -qr -X "$OUT_ABS/$NAME.zip" "$NAME" -x '*.DS_Store' '*__pycache__*')
cp "$ROOT/Evaluating Defenses Against Prompt Injection Attacks tex paper/final_report.pdf" "$OUT_ABS/ECE424_L02_FinalReport.pdf"
(cd "$OUT_ABS" && shasum -a 256 "$NAME.zip" ECE424_L02_FinalReport.pdf && du -h "$NAME.zip" ECE424_L02_FinalReport.pdf)
