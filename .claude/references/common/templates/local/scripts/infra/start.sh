#!/usr/bin/env bash
# Starts local infrastructure and applies the database changelogs (admin, then owner).
source "$(dirname "$0")/../lib/env.sh"
"${COMPOSE[@]}" up -d --wait
"${COMPOSE[@]}" run --rm --no-deps db-admin
"${COMPOSE[@]}" run --rm --no-deps db-migrate
"${COMPOSE[@]}" ps
