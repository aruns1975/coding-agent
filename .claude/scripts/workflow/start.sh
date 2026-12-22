#!/usr/bin/env bash
# Start the gated workflow for a Jira ticket. Runs until the first pause (questions or approval).
#   start.sh <JIRA-ID> <requirement-file | "requirement text"> [--slug <branch-desc>] [--restart]
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -ge 2 ]] || { sed -n '2,3p' "$0" >&2; exit 2; }
jira=$1 requirement=$2
shift 2
if [[ -f "$requirement" ]]; then
  wf start "$jira" --requirement-file "$requirement" "$@"
else
  wf start "$jira" --requirement "$requirement" "$@"
fi
