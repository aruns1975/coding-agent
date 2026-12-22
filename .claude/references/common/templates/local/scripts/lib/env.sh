# scripts/lib/env.sh — sourced by every script (C-LOCAL-06). Exports .env and .env_secret and sets shared paths.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

[[ -f .env ]] || { echo "error: .env is missing" >&2; exit 1; }
[[ -f .env_secret ]] || { echo "error: .env_secret is missing — run: cp .env_secret.example .env_secret, then set the values" >&2; exit 1; }
set -a
# shellcheck disable=SC1091
source .env
# shellcheck disable=SC1091
source .env_secret
set +a

COMPOSE=(docker compose --project-directory "$ROOT/local" -f "$ROOT/local/docker-compose.yml"
         --env-file "$ROOT/.env" --env-file "$ROOT/.env_secret")
RUN_DIR="$ROOT/.run"
PID_FILE="$RUN_DIR/app.pid"
LOG_FILE="$RUN_DIR/app.log"
mkdir -p "$RUN_DIR"

if [[ -f pom.xml ]]; then
  APP_KIND=java
  HEALTH_URL="http://localhost:${MANAGEMENT_PORT}/actuator/health"
elif [[ -f pyproject.toml ]]; then
  APP_KIND=python
  HEALTH_URL="http://localhost:${SERVER_PORT}/health/live"
else
  echo "error: no pom.xml or pyproject.toml in $ROOT" >&2; exit 1
fi

# Prints the app's PID if it is running, otherwise nothing.
app_pid() {
  if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then cat "$PID_FILE"; fi
}

# Waits until url answers 2xx, up to $2 seconds. Returns non-zero on timeout.
wait_for_http() {
  local url=$1 timeout=${2:-60} waited=0
  until curl -fsS -o /dev/null "$url"; do
    (( waited >= timeout )) && return 1
    sleep 1; waited=$((waited + 1))
  done
}
