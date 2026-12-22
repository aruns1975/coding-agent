#!/usr/bin/env bash
# Shared by the workflow scripts: runs the sdlc-workflow CLI (.claude/workflow) against the
# repository the caller is in. Run state lives in <repo>/.workflow/ (git-ignored).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKFLOW_PROJECT="$(cd "$HERE/../../workflow" && pwd)"
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "✗ run this from inside the service's git repository" >&2; exit 2; }
command -v uv >/dev/null || { echo "✗ uv is required (https://docs.astral.sh/uv/)" >&2; exit 2; }

wf() {
  uv run --quiet --project "$WORKFLOW_PROJECT" sdlc-workflow --repo "$ROOT" "$@"
}
