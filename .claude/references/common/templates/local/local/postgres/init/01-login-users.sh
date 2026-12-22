#!/bin/bash
# Runs once, on the first start with an empty volume. Creates the two LOGIN users that the platform team
# creates in real environments; admin/changelog.yaml then grants them owner_role / app_role (C-SQL-12).
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
CREATE ROLE "${DB_MIGRATION_USERNAME}" LOGIN PASSWORD '${DB_MIGRATION_PASSWORD}';
CREATE ROLE "${DB_USERNAME}" LOGIN PASSWORD '${DB_PASSWORD}';
EOSQL
