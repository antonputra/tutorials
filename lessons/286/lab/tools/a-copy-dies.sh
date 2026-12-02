#!/bin/bash
# a-copy-dies.sh: the site is asked five times a second for 24 seconds, and 5 seconds in, the copy app2 is killed.
# Then every answer around the kill, and all answers after it by status. Bring the copy back with: docker compose up -d --wait
set -uo pipefail
cd "$(dirname "$0")/.."
config="$(sed -n 's/^LB_CONFIG=//p' .env 2>/dev/null | tail -1)"; config="${config:-check}"
echo "the load balancer's settings (haproxy/$config.cfg): $(grep -c ' check' "haproxy/$config.cfg") lines that turn on a health check"
out="$(mktemp)"; trap 'rm -f "$out"' EXIT
python3 tools/probe.py http://127.0.0.1:8080/healthz 24 0.2 --all > "$out" &
sleep 5
killed="$(date +%T)"
echo "$killed docker compose kill app2"
docker compose kill app2 > /dev/null 2>&1
wait
echo
echo "the answers around the kill (time, status, copy, milliseconds):"
awk -v t="$killed" '$2 ~ /^[0-9]+$/ && $1 >= t' "$out" | head -16 | awk '{print "  ", $1, $2, $3, $4, $5}'
echo "   ..."
echo
echo "all answers after the kill, by status:"
awk -v t="$killed" '$2 ~ /^[0-9]+$/ && $1 >= t {c[$2 == "000" ? "no answer" : $2]++} END {for (k in c) print "  ", k, c[k]}' "$out" | sort
