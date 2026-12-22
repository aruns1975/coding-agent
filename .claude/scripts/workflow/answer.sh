#!/usr/bin/env bash
# Answer the open questions; the phase reruns with the answers.
#   answer.sh <JIRA-ID> [--file .workflow/<JIRA>/answers.md] [--set "Q-01=answer"]... [--accept-defaults]
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -ge 2 ]] || { sed -n '2,3p' "$0" >&2; exit 2; }
wf answer "$@"
