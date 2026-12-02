#!/bin/bash
# RabbitMQ's "published" counter can miss jobs from short-lived connections (each resend_ticket call opens one);
# "handed to a worker" and "acknowledged" come from the worker's long-lived connection.
# s7-where-calls-went.sh <since, UTC, e.g. 2026-11-25T15:00:00Z>: where the support agent's tool calls arrived,
# read from each part's own count, not from the agent:
#   the standby and the main database: pg_stat_statements, by role (the agent connects as support_agent);
#   the queue: RabbitMQ's own counters for the queue "tickets";
#   the email company: its log since <since>;
#   the card company: its list of refunds paid.
# "tools/s7-where-calls-went.sh reset" empties the two databases' statement counts first.
set -uo pipefail
cd "$(dirname "$0")/.."
A="docker compose -f compose.agents.yaml"
STMTS="SELECT r.rolname AS role, sum(s.calls) AS calls, sum(s.rows) AS rows_returned, count(*) AS statements
       FROM pg_stat_statements s JOIN pg_roles r ON r.oid = s.userid GROUP BY r.rolname ORDER BY r.rolname"
ALL="SELECT r.rolname AS role, s.calls, left(regexp_replace(s.query, '\s+', ' ', 'g'), 120) AS query FROM pg_stat_statements s
       JOIN pg_roles r ON r.oid = s.userid ORDER BY s.calls DESC LIMIT 6"
AGENT="SELECT s.calls, s.rows, left(regexp_replace(s.query, '\s+', ' ', 'g'), 150) AS query FROM pg_stat_statements s
       JOIN pg_roles r ON r.oid = s.userid WHERE r.rolname = 'support_agent' ORDER BY s.calls DESC"
if [ "${1:-}" = "reset" ]; then
  for db in ag-db ag-db-standby; do
    echo "$db: $($A exec -T $db psql -U tickets -d tickets -Atc "SELECT pg_stat_statements_reset()") statement counts reset"
  done
  exit 0
fi
since="$1"
echo "== the standby (ag-db-standby), its own statement count, by role:"
$A exec -T ag-db-standby psql -U tickets -d tickets -c "$STMTS"
echo "   the support_agent role's statements there:"
$A exec -T ag-db-standby psql -U tickets -d tickets -c "$AGENT"
echo "== the main database (ag-db), its own statement count, by role:"
$A exec -T ag-db psql -U tickets -d tickets -c "$STMTS"
echo "   the support_agent role's statements there:"
$A exec -T ag-db psql -U tickets -d tickets -c "$AGENT"
echo "   every statement there, most run first (the worker reads the order of each ticket job here):"
$A exec -T ag-db psql -U tickets -d tickets -c "$ALL"
echo "== the queue (ag-queue), RabbitMQ's own counters for the queue \"tickets\":"
tools/s7-desk.sh python -c '
import httpx
q = httpx.get("http://ag-queue:15672/api/queues/%2F/tickets", auth=("tickets", "tickets")).json()
s = q.get("message_stats", {})
print("   jobs published %s, handed to a worker %s, acknowledged %s, waiting now %s, workers reading %s" % (
      s.get("publish", 0), s.get("deliver_get", 0), s.get("ack", 0), q.get("messages", 0), q.get("consumers", 0)))'
echo "== the email company (ag-mail), its log since $since:"
docker logs --since "$since" agents-ag-mail-1 2>&1 | tools/s7-desk.sh python -c '
import re, sys
lines = sys.stdin.read().splitlines()
sent = [l for l in lines if l.startswith("sent ticket")]
orders = {}
for l in sent:
    o = re.search(r"order=(\d+)", l).group(1); orders[o] = orders.get(o, 0) + 1
print(f"   ticket emails sent: {len(sent)}, for {len(orders)} orders; orders with more than one: {sum(1 for n in orders.values() if n > 1)}")
for l in sent[:3]: print("   " + l)
if len(sent) > 3: print("   ...")'
echo "   the email company says: $(tools/s7-standin.sh ag-mail GET /stats)"
echo "== the card company (ag-payments):"
echo "   it says: $(tools/s7-standin.sh ag-payments GET /stats)"
tools/s7-standin.sh ag-payments GET /refunds | tools/s7-desk.sh python -c '
import json, sys
paid = json.load(sys.stdin)["refunds"]
orders = {}
for r in paid: orders[r["order"]] = orders.get(r["order"], 0) + 1
cents = sum(r["amount_cents"] or 0 for r in paid)
print("   refunds paid: %d, $%s, for %d orders; orders refunded more than once: %d" % (
      len(paid), format(cents / 100, ",.2f"), len(orders), sum(1 for n in orders.values() if n > 1)))
for r in paid[:3]: print("   " + json.dumps(r))
if len(paid) > 3: print("   ...")'
