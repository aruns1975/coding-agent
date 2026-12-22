#!/usr/bin/env bash
# Stops local infrastructure. Data is kept; pass --purge to delete the volumes as well.
source "$(dirname "$0")/../lib/env.sh"
if [[ "${1:-}" == "--purge" ]]; then
  "${COMPOSE[@]}" --profile migrate down --volumes --remove-orphans
else
  "${COMPOSE[@]}" --profile migrate down --remove-orphans
fi
