#!/usr/bin/env bash
# Shows container state and health, and which database changesets are pending.
source "$(dirname "$0")/../lib/env.sh"
"${COMPOSE[@]}" ps
if "${COMPOSE[@]}" ps --status running --services | grep -qx postgres; then
  echo "--- pending owner changesets"
  "${COMPOSE[@]}" run --rm --no-deps db-migrate --search-path=/liquibase/changelog \
    --changelog-file=owner/changelog.yaml --url="jdbc:postgresql://postgres:5432/${DB_NAME}" \
    --username="${DB_MIGRATION_USERNAME}" --password="${DB_MIGRATION_PASSWORD}" \
    --liquibase-schema-name="${DB_SCHEMA}" status --verbose 2>/dev/null | grep -Ev '^\s*$' || true
fi
