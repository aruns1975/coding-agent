#!/usr/bin/env bash
# Stop the run at the current pause. Nothing is reverted.
#   abort.sh <JIRA-ID> ["reason"]
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -ge 1 ]] || { sed -n '2,3p' "$0" >&2; exit 2; }
wf abort "$@"
