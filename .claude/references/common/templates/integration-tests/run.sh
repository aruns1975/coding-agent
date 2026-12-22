#!/usr/bin/env bash
# integration-tests/run.sh — runs the Cucumber suite against a running service (C-IT-07).
#   integration-tests/run.sh                 everything except @wip and @manual
#   integration-tests/run.sh "@smoke"        a tag expression
# Locally: start the service first (scripts/infra/start.sh && scripts/app/start.sh).
set -euo pipefail
cd "$(dirname "$0")"
set -a
[[ -f .env.it ]] && source .env.it
[[ -f .env.it_secret ]] && source .env.it_secret
set +a
tags="${1:-not @wip and not @manual}"
./mvnw -B -ntp verify -Dcucumber.filter.tags="$tags"
echo "report: $(pwd)/target/cucumber-report.html"
