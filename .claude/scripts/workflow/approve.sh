#!/usr/bin/env bash
# Approve the waiting phase and run the next one. --commit commits the phase's changes as
# "<JIRA-ID>: <phase title>".
#   approve.sh <JIRA-ID> [--commit] [--note "..."]
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -ge 1 ]] || { sed -n '2,4p' "$0" >&2; exit 2; }
wf approve "$@"
