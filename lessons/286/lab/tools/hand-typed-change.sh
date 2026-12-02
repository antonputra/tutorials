#!/bin/bash
# A change typed by hand on the cluster: one letter is lost from the card company's address.
# Nothing happens, until new copies start.
set -uo pipefail
cd "$(dirname "$0")/.."
k() { tools/k "$@" 2>/dev/null; }
buy() {   # one purchase on the test event, through the load balancer; prints "HTTP <code> from <copy>: <answer>"
  local jar seat try out code
  jar="$(mktemp)"
  for try in 1 2 3 4 5 6; do
    seat=$(( (RANDOM * 32768 + RANDOM) % 1000 + 1 ))
    code="$(curl -sS -m 5 -o /dev/null -w '%{http_code}' -b "$jar" -c "$jar" -H 'Content-Type: application/json' -d "{\"seat\": $seat}" http://127.0.0.1:8080/events/9/hold)"
    [ "$code" = 200 ] || continue          # that seat is taken: pick another
    out="$(curl -sS -m 10 -D - -b "$jar" -c "$jar" -H 'Content-Type: application/json' -d "{\"email\": \"check-$RANDOM$RANDOM@example.com\"}" http://127.0.0.1:8080/checkout | tr -d '\r' | awk '/^HTTP/ {code=$2} /^x-served-by/ {copy=$2} END {print "HTTP " code " from " copy ": " $0}')"
    echo "$out"; rm -f "$jar"; return 0
  done
  echo "HTTP 409 from -: no free seat found"; rm -f "$jar"
}
first_failed() {   # the first test purchase that the card company's address broke
  local i a
  for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
    a="$(buy)"
    if [ "${a:0:8}" = "HTTP 402" ]; then echo "$a"; return 0; fi
  done
  echo "(none of twelve failed)"
}
tally() { for i in $(seq 1 "$1"); do buy | awk '{print $2}'; done | sort | uniq -c | awk '{printf "%s answers HTTP %s; ", $1, $2}'; echo; }

echo "the setting, as the copies were started with it: $(k get configmap tickets-config -o jsonpath='{.data.PAYMENTS_URL}')"
echo
patch='{"data":{"PAYMENTS_URL":"http://payment:9000"}}'
echo "$(tools/now.sh) typed by hand:  kubectl patch configmap tickets-config --type merge -p '$patch'"
k patch configmap tickets-config --type merge -p "$patch"
echo
echo "$(tools/now.sh) twelve test purchases: $(tally 12)"
echo "what a running copy still has: $(k exec deploy/tickets -- printenv PAYMENTS_URL)"
echo
echo "$(tools/now.sh) later, before the sale, someone asks for 12 copies:  kubectl scale deployment/tickets --replicas=12"
k scale deployment/tickets --replicas=12
k rollout status deployment/tickets --timeout=90s | tail -1
sleep 3
echo
echo "$(tools/now.sh) thirty test purchases: $(tally 30)"
echo "one that failed: $(first_failed)"
echo
echo "what changed, as the cluster can tell:"
echo "- kubectl rollout history deployment/tickets:"
k rollout history deployment/tickets | tail -4 | sed 's/^/    /'
echo "- the setting now: $(k get configmap tickets-config -o jsonpath='{.data.PAYMENTS_URL}')    (the value before is not kept anywhere)"
echo "- who wrote it last: $(k get configmap tickets-config -o jsonpath='{range .metadata.managedFields[*]}{.manager}{" at "}{.time}{"; "}{end}')"
echo "- copies by the address they were started with:"
for p in $(k get pods -l app=tickets -o name); do k exec "$p" -- printenv PAYMENTS_URL; done | sort | uniq -c | sed 's/^/    /'
