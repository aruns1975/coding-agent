#!/usr/bin/env bash
# Builds and starts the application on the host against the local infrastructure. Logs: .run/app.log
source "$(dirname "$0")/../lib/env.sh"
if pid=$(app_pid) && [[ -n "$pid" ]]; then echo "already running (pid $pid)"; exit 0; fi

case "$APP_KIND" in
  java)
    ./mvnw -q -DskipTests package
    jar=$(ls target/*.jar | grep -v -- '-plain\|-sources\|-javadoc' | head -1)
    nohup java -jar "$jar" >"$LOG_FILE" 2>&1 &
    ;;
  python)
    uv sync --locked --quiet
    nohup .venv/bin/python -m uvicorn "{{package}}.main:app" --host 127.0.0.1 --port "$SERVER_PORT" >"$LOG_FILE" 2>&1 &
    ;;
esac
echo $! >"$PID_FILE"

if wait_for_http "$HEALTH_URL" 90; then
  echo "started (pid $(cat "$PID_FILE")) — health: $HEALTH_URL — logs: $LOG_FILE"
else
  echo "error: not healthy after 90s — last log lines:" >&2; tail -n 30 "$LOG_FILE" >&2; exit 1
fi
