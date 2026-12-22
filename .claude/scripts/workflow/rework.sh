#!/usr/bin/env bash
# Send the waiting phase back with feedback, or an earlier phase with --to. From the review gate
# the default target is coding.
#   rework.sh <JIRA-ID> "what to change" [--to requirement|architecture|integration_tests|coding|review]
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -ge 2 ]] || { sed -n '2,4p' "$0" >&2; exit 2; }
wf rework "$@"
