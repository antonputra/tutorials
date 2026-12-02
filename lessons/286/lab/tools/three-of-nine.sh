#!/bin/bash
# three-of-nine.sh: which parts have to handle a purchase? All nine run. Then the six that should not
# matter to a purchase are switched off together, and then each of the other three, one at a time.
# A purchase here is the request that pays: a seat of the test event goes into the cart, then Pay.
set -uo pipefail
cd "$(dirname "$0")/.."
pay() {
  local jar seat code out cart body
  jar="$(mktemp)"
  for try in 1 2 3 4 5 6; do
    seat=$(( (RANDOM * 32768 + RANDOM) % 1000 + 1 ))
    cart="{\"seat\": $seat}"
    code="$(curl -s -m 5 -o /dev/null -w '%{http_code}' -b "$jar" -c "$jar" -H 'Content-Type: application/json' -d "$cart" http://127.0.0.1:8080/events/9/hold)"
    [ "$code" = 409 ] && continue
    if [ "$code" != 200 ]; then echo "the cart: HTTP $code (the site did not take the seat)"; rm -f "$jar"; return; fi
    body="{\"email\": \"count-$RANDOM$RANDOM@example.com\"}"
    out="$(curl -s -m 20 -w ' HTTP %{http_code}' -b "$jar" -c "$jar" -H 'Content-Type: application/json' -d "$body" http://127.0.0.1:8080/checkout)"
    echo "Pay: $out"; rm -f "$jar"; return
  done
}
five() { for i in 1 2 3 4 5; do pay; done | sed -E 's/"order":[0-9]+/"order":N/; s/Seat [0-9]+/Seat N/; s/Row [A-Z]+/Row X/' | sort | uniq -c | sed 's/^ *//; s/^/   /'; }
after() {   # what happened to the work a purchase leaves behind
  sleep 6
  echo "   ticket emails sent so far: $(tools/standin.sh mail GET /stats | sed -E 's/.*"emails":([0-9]+).*/\1/'); sales the report has read from the log: $(docker compose logs report 2>&1 | grep 'sales,' | tail -1 | sed -E 's/.*: ([0-9,]+) sales.*/\1/')"
}
echo "== all nine parts are running"
docker compose ps --format '{{.Service}}' | sort | tr '\n' ' '; echo
tools/k get deployments --no-headers 2>/dev/null | awk '{print "in the cluster: " $1 " " $2}' | tr '\n' ';'; echo
echo "five purchases:"; five; after
echo
echo "== the six are switched off: the cache, the standby, the backups' folder, the machine of the cluster that decides, the monitoring. (The pipeline runs only on a push. The container cannot be switched off: it is how each copy is packed.)"
tools/k -n monitoring scale deployment prometheus --replicas=0 > /dev/null 2>&1
docker compose stop cache db-standby dashboard jaeger db-numbers cache-numbers > /dev/null 2>&1
docker compose exec -T -u root db chmod 000 /backups/wal
docker stop tickets-control-plane > /dev/null
sleep 5
echo "still running beside the cluster: $(docker compose ps --format '{{.Service}}' | sort | tr '\n' ' ')"
echo "the cluster's deciding machine: $(docker inspect -f '{{.State.Status}}' tickets-control-plane); kubectl: $(tools/k get pods 2>&1 | tail -1 | cut -c1-70)"
echo "five purchases:"; five; after
echo
echo "== and a copy crashes while the deciding machine is off"
node="tickets-worker"; cid="$(docker exec "$node" crictl ps --name app -q | head -1)"
pid="$(docker exec "$node" crictl inspect --output go-template --template '{{.info.pid}}' "$cid")"
echo "$(tools/now.sh) kill -9 $pid on $node (one copy of the app)"; docker exec "$node" kill -9 "$pid"
sleep 4
echo "$(tools/now.sh) the app's containers on $node now (state, attempt): $(docker exec "$node" crictl ps -a --name app -o json | python3 -c 'import sys,json; print(", ".join(sorted(c["state"].replace("CONTAINER_","").lower()+" attempt "+str(c["metadata"]["attempt"]) for c in json.load(sys.stdin)["containers"])))')"
echo "five purchases:"; five
echo
echo "== the six are switched on again"
docker start tickets-control-plane > /dev/null
docker compose exec -T -u root db chmod 755 /backups/wal
docker compose up -d > /dev/null 2>&1
sleep 45
tools/k -n monitoring scale deployment prometheus --replicas=1 > /dev/null 2>&1
echo "one purchase: $(pay)"
for part in lb queue log; do
  case "$part" in lb) name="the load balancer";; queue) name="the queue";; log) name="the event log";; esac
  echo
  echo "== only $name is switched off"
  docker compose stop "$part" > /dev/null 2>&1; sleep 3
  echo "one purchase: $(pay)"
  docker compose start "$part" > /dev/null 2>&1
  for i in $(seq 1 40); do [ "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}healthy{{end}}' "tickets-$part-1")" = healthy ] && break; sleep 2; done
  sleep 8
  echo "$name is back. one purchase: $(pay)"
done
