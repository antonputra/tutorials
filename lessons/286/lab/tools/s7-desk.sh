#!/bin/bash
# s7-desk.sh <command> [args...]: run a command in stage 7's desk container (project "agents", compose.agents.yaml).
#   tools/s7-desk.sh python -m desk.support counts long-1
# S7_ENV="-e MODEL_NAME=... -e ..." passes extra variables for one command.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck disable=SC2086
exec docker compose -f compose.agents.yaml exec -T ${S7_ENV:-} ag-desk "$@"
