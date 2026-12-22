#!/usr/bin/env bash
# Show what a run is waiting for (also rewrites .workflow/<JIRA>/pending.md), or list all runs.
#   status.sh [JIRA-ID]
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
wf status "$@"
