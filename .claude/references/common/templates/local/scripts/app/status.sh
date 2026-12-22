#!/usr/bin/env bash
# Shows whether the application is running and healthy.
source "$(dirname "$0")/../lib/env.sh"
pid=$(app_pid || true)
if [[ -z "$pid" ]]; then echo "app: not running"; exit 3; fi
if body=$(curl -fsS "$HEALTH_URL" 2>/dev/null); then
  echo "app: running (pid $pid) — healthy — $HEALTH_URL $body"
else
  echo "app: running (pid $pid) — NOT healthy — $HEALTH_URL — logs: $LOG_FILE"; exit 1
fi
