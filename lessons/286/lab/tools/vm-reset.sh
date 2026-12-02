#!/bin/bash
# vm-reset.sh: on the virtual machines, every seat back on sale, no orders, the stand-ins count from zero.
#   SERVER  the machine with the app and the stand-ins   tickets1
#   DBVM    the machine with the database                the same as SERVER
set -euo pipefail
cd "$(dirname "$0")/.."
server="${SERVER:-tickets1}"; dbvm="${DBVM:-$server}"
tools/vm.sh "$dbvm" 'PGPASSWORD=tickets psql -h 127.0.0.1 -U tickets -d tickets -X -q -f ~/unpack4/db/reset.sql'
tools/vm.sh "$server" 'curl -s -X POST http://127.0.0.1:9001/reset > /dev/null; curl -s -X POST http://127.0.0.1:9002/reset > /dev/null'
echo "reset: every seat is free, no orders, the stand-ins count from zero (the app on $server, the database on $dbvm)"
