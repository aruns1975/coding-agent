#!/usr/bin/env bash
# Continue a run that stopped on an error (agent failure, crash, Ctrl-C) from its last checkpoint.
#   resume.sh <JIRA-ID>
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -eq 1 ]] || { sed -n '2,3p' "$0" >&2; exit 2; }
wf resume "$@"
