#!/bin/bash
# s5-reader-restart.sh <seconds before> <seconds after> : the lab's own reader (app/tickets/reader.py, "fraud"), which
# counts sales in its memory, is restarted in the middle of a sale. Before and after: its own last line, and how many
# sales the topic holds (Kafka's own count of its records).
set -uo pipefail
cd "$(dirname "$0")/.."
say() { echo "$(tools/now.sh)  $*"; }
in_log() { docker exec pipelines-p-log-1 /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --topic sales 2>/dev/null | awk -F: '{s += $3} END {print s}'; }
last() { docker logs pipelines-p-reader-1 2>&1 | grep -v "^$" | tail -n 1; }
sleep "$1"
say "the reader says: $(last)"
say "the topic holds: $(in_log) sales"
say "the reader is restarted (docker restart)"
docker restart pipelines-p-reader-1 >/dev/null
sleep "$2"
say "the reader says: $(last)"
say "the topic holds: $(in_log) sales"
say "the reader's whole log since its restart:"
docker logs --since "$(( $2 + 2 ))s" pipelines-p-reader-1 2>&1 | grep -v "^$" | sed -n '1,4p;$p'
say "Kafka's account of the reader's group, 'fraud':"
docker exec pipelines-p-log-1 /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 --describe --group fraud 2>/dev/null | awk 'NF {print $2, $3, $4, $5, $6}'
