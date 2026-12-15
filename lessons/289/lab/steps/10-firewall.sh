#!/bin/bash
# Step 10. It breaks: a stranger reaches the database. The fix: a firewall at the company's edge.
#   break   a database (PostgreSQL) on the company's public network, open to anybody;
#           and a stranger's computer on another network
#   fix     the edge router drops what comes in from outside, but for the site and the name server
. "$(dirname "$0")/../lib.sh"
ALL="break fix"
PGBIN=$(echo /usr/lib/postgresql/*/bin)
AS_POSTGRES="setpriv --reuid=postgres --regid=postgres --init-groups"

phase_break() {
  mkns stranger
  cable stranger eth0 47  transit to-stranger d3; plug transit to-stranger customers
  n stranger ip addr add 192.0.2.66/24 dev eth0
  n stranger ip route add default via 192.0.2.1

  mkns db
  cable db eth0 56  edge to-db c3; plug edge to-db public
  n db ip addr add 203.0.113.20/24 dev eth0
  n db ip route add default via 203.0.113.1

  install -d -o postgres -g postgres "$STATE" "$STATE/pgdata" "$RUN/pg"
  $AS_POSTGRES "$PGBIN/initdb" -D "$STATE/pgdata" -U postgres -A trust --locale=C.UTF-8 > "$OUT/logs/db-initdb.log" 2>&1
  start db-postgres db $AS_POSTGRES "$PGBIN/postgres" -D "$STATE/pgdata" \
    -c "listen_addresses=*" -c hba_file=/lab/conf/db/pg_hba.conf -c "unix_socket_directories=$RUN/pg"
  wait_listen db t 5432
  wait_for 20 psql -h "$RUN/pg" -U postgres -c "SELECT 1"
  psql -q -h "$RUN/pg" -U postgres -c "CREATE DATABASE tickets"
  psql -q -h "$RUN/pg" -U postgres -d tickets -f /lab/conf/db/orders.sql
}

phase_fix() { n edge nft -f /lab/conf/edge/firewall.nft; }

run_phases "$@"
