#!/bin/bash
# Put every seat back on sale, forget every order, and zero the stand-ins' counts. Run between two sales.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T "${DB_SERVICE:-db}" psql -U tickets -d tickets -q -f /lab-db/reset.sql
if docker compose ps --status running --services 2>/dev/null | grep -qx queue; then   # forget the jobs of the orders just removed
  docker compose exec -T queue rabbitmqctl -q purge_queue tickets > /dev/null 2>&1 || true
  docker compose exec -T queue rabbitmqctl -q purge_queue sales > /dev/null 2>&1 || true
fi
tools/standin.sh payments POST /reset > /dev/null
tools/standin.sh mail POST /reset > /dev/null
echo "reset: every seat is free, no orders, the stand-ins count from zero"
