#!/usr/bin/env bash
# Stops the application gracefully (SIGTERM, then SIGKILL after 30s).
source "$(dirname "$0")/../lib/env.sh"
pid=$(app_pid || true)
if [[ -z "$pid" ]]; then echo "not running"; rm -f "$PID_FILE"; exit 0; fi
kill -TERM "$pid"
for _ in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
if kill -0 "$pid" 2>/dev/null; then echo "still running after 30s, killing"; kill -KILL "$pid"; fi
rm -f "$PID_FILE"
echo "stopped (pid $pid)"
