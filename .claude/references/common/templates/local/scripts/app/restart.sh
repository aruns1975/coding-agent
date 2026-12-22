#!/usr/bin/env bash
# Restarts the application.
"$(dirname "$0")/stop.sh"
"$(dirname "$0")/start.sh"
