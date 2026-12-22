#!/usr/bin/env bash
# Restarts local infrastructure (keeps data unless --purge is given).
"$(dirname "$0")/stop.sh" "$@"
"$(dirname "$0")/start.sh"
