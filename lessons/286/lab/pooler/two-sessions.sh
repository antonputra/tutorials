#!/bin/bash
# two-sessions.sh <host> <port> [database]: two people work at the same time, each in a session of their own.
# A prepares a statement, makes a temporary table and changes a setting, each for "her session".
# Then B opens a transaction and keeps it open for four seconds. Then A uses what she made.
# Run it against the database itself, then against the pooler: the difference is what stops working there.
#   docker compose exec -T pooler bash -s db 5432 < pooler/two-sessions.sh
#   docker compose exec -T pooler bash -s 127.0.0.1 6432 tickets-two < pooler/two-sessions.sh
# "tickets-two" is the same database behind a pool of two connections (pgbouncer.ini). Before the two start,
# the pooler is told to close the connections that pool still has, so every run begins the same way.
host="$1"; port="$2"; database="${3:-tickets}"
if [ "$port" = 6432 ]; then
  psql -h "$host" -p "$port" -U tickets -d pgbouncer -X -q -c "RECONNECT \"$database\"" > /dev/null 2>&1
  sleep 1
fi
ask() { psql -h "$host" -p "$port" -U tickets -d "$database" -X -q -At 2>&1 | sed "s/^/   $1: /"; }
{
  echo "SELECT 'my statements run in database process ' || pg_backend_pid();"
  echo "PREPARE my_seats AS SELECT count(*) || ' seats in the club' FROM seats WHERE event_id = 1;"
  echo "CREATE TEMP TABLE my_notes AS SELECT 'call the promoter' AS note;"
  echo "SET work_mem = '64MB';"
  echo "SELECT 'work_mem is ' || current_setting('work_mem');"
  sleep 3
  echo "SELECT 'three seconds later, my statements run in database process ' || pg_backend_pid();"
  echo "EXECUTE my_seats;"
  echo "SELECT 'my note: ' || note FROM my_notes;"
  echo "SELECT 'work_mem is ' || current_setting('work_mem');"
} | ask A &
sleep 1
{
  echo "BEGIN;"
  echo "SELECT 'I open a transaction; it runs in database process ' || pg_backend_pid();"
  echo "SELECT 'work_mem, which I never touched, is ' || current_setting('work_mem');"
  echo "SELECT pg_sleep(4);"
  echo "COMMIT;"
} | ask B | grep -v ': $' &
wait
