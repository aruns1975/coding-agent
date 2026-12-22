#!/usr/bin/env bash
# integration-tests/coverage.sh — lists requirement scenarios (SC-xx.y) that no feature covers (C-IT-02).
set -euo pipefail
cd "$(dirname "$0")"
summary=../documentation/requirement/summary.md
[[ -f "$summary" ]] || { echo "no $summary"; exit 0; }
required=$(grep -oE 'SC-[0-9]+\.[0-9]+' "$summary" | sort -u)
covered=$(grep -rhoE '@SC-[0-9]+\.[0-9]+' src/test/resources/features | tr -d '@' | sort -u)
missing=$(comm -23 <(echo "$required") <(echo "$covered"))
if [[ -n "$missing" ]]; then echo "scenarios without a feature scenario:"; echo "$missing"; exit 1; fi
echo "all $(echo "$required" | wc -l | tr -d ' ') scenarios covered"
