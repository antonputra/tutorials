#!/bin/bash
# The nightly backup: a full copy of the database's files, into the backups volume.
# From then on the database also copies every finished piece of its change log (WAL) there by itself.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T -u postgres db bash -c 'rm -rf /backups/base/night && pg_basebackup -U tickets -D /backups/base/night -c fast -X stream && echo "backup taken at $(date "+%Y-%m-%d %H:%M:%S %Z"): $(du -sh /backups/base/night | cut -f1) in /backups/base/night"'
