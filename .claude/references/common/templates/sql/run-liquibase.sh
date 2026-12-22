#!/usr/bin/env bash
# packaging/sql/run-liquibase.sh — runs Liquibase (Docker) against a database.
#   packaging/sql/run-liquibase.sh admin [command]   admin/changelog.yaml — roles, schema, membership; privileged user; needs MIGRATION_USER, APP_USER
#   packaging/sql/run-liquibase.sh owner [command]   owner/changelog.yaml — application schema; migration user (member of owner_role)
# command defaults to "update"; use "update-sql" for a dry run, "status --verbose" to see what is pending.
# Env: DB_URL (jdbc:postgresql://host:5432/db), DB_USERNAME, DB_PASSWORD
set -euo pipefail
cd "$(dirname "$0")"
LIQUIBASE_IMAGE="liquibase/liquibase:{{liquibase-version}}@sha256:{{liquibase-digest}}"

target="${1:?usage: run-liquibase.sh admin|owner [command]}"; shift
command=("${@:-update}")
params=()
case "$target" in
  admin) changelog=admin/changelog.yaml
         params=(-Dmigration_user="${MIGRATION_USER:?}" -Dapp_user="${APP_USER:?}") ;;
  owner) changelog=owner/changelog.yaml ;;
  *)     echo "unknown target: $target" >&2; exit 2 ;;
esac

docker run --rm --network host -v "$PWD:/liquibase/changelog:ro" "$LIQUIBASE_IMAGE" \
  --search-path=/liquibase/changelog --changelog-file="$changelog" \
  --url="${DB_URL:?}" --username="${DB_USERNAME:?}" --password="${DB_PASSWORD:?}" \
  --liquibase-schema-name="{{schema}}" \
  "${command[@]}" "${params[@]}"
