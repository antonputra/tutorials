#!/bin/sh
# Six requests through the load balancer, the way revision 2026-07-28 sends them: each one stands alone.
# For each answer it prints the status line and the copy that answered.
cd "$(dirname "$0")/.."
for n in 1 2 3 4 5 6; do
  TOKEN=finance-app-token sdk/call.sh http://127.0.0.1:8800/mcp tools/call find_orders '{"email": "leo.fischer@example.com"}' \
    | tr -d '\r' | grep -i '^HTTP\|^X-Answered-By' | paste -s -d ' ' -
done
