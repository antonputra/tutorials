#!/bin/bash
# s6-live-sale.sh : stage 6, one sale arriving live from the event log into the graph.
# Needs stage 6's own event log and app copy writing to it:
#   docker compose -f compose.data.yaml --profile log up -d s6-log
#   S6_APP_IMAGE=stage6-app:lab S6_SALES_FEED=log docker compose -f compose.data.yaml up -d s6-app s6-payments s6-mail
# The buyer pays with a card that a member of the 200-account ring (buyer 787547) has used: a staged purchase,
# to show what the graph then knows. Her device and address are new.
set -uo pipefail
cd "$(dirname "$0")/.."
dc="docker compose -f compose.data.yaml --profile log"
tmp="$(mktemp -d)"
email="${S6_EMAIL:-jordan.k@example.com}"
say() { echo "$(tools/now.sh)  $*"; }
card=$($dc exec -T s6-graph cypher-shell --format plain "MATCH (:Buyer {buyer: '787547'})-[:USES]->(c:Card) RETURN c.token ORDER BY c.token LIMIT 1" | tail -1 | tr -d '"')
say "the app copy writes sales to: $($dc exec -T s6-app printenv SALES_FEED LOG_SERVERS | tr '\n' ' ')"
say "before the sale, the graph:"
$dc run --rm -T s6-tools python /data/live_check.py "$email" --steps 1 2>&1 | grep -v Container
say "the reader starts: the topic 'sales', from its first record, for 25 s"
$dc run --rm -T s6-tools python /data/graph_reader.py --servers s6-log:9092 --seconds 25 > "$tmp/reader.txt" 2>&1 &
rpid=$!
sleep 8
say "a buyer pays for one arena seat, with card $card, device device_web_0000001, address addr_web_0000001:"
jar="$tmp/jar"
curl -s -o /dev/null -c "$jar" http://127.0.0.1:8090/events/3
curl -s -b "$jar" -H 'Content-Type: application/json' -d '{"seat": 501}' http://127.0.0.1:8090/events/3/hold; echo
body="{\"email\": \"$email\", \"card\": \"$card\", \"device\": \"device_web_0000001\", \"addr\": \"addr_web_0000001\"}"
curl -s -b "$jar" -H 'Content-Type: application/json' -d "$body" -w '  (HTTP %{http_code})' http://127.0.0.1:8090/checkout; echo
say "the record in the topic (kafka-console-consumer, its own group):"
$dc exec -T s6-log /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic sales \
  --from-beginning --max-messages 1 --timeout-ms 10000 --property print.timestamp=true --property print.offset=true 2>&1 \
  | grep -v "Processed a total"
wait $rpid
say "the reader's own lines:"
grep -v Container "$tmp/reader.txt"
say "after the sale, the graph:"
$dc run --rm -T s6-tools python /data/live_check.py "$email" --steps 1,2,4,12 2>&1 | grep -v Container
rm -rf "$tmp"
