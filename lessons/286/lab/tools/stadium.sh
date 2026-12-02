#!/bin/bash
# stadium.sh <file for the k6 summary>: the public sale of the stadium's first night, the last 15,000 of
# 60,000 seats. 18,000 buyers arrive at RATE a second (150), and people who only look ask for VIEWS seat
# maps a second (500). While it runs, the dashboard's numbers are read three times.
set -uo pipefail
cd "$(dirname "$0")/.."
out="$1"
rate="${RATE:-150}"; views="${VIEWS:-500}"
echo "the crowd: $rate new buyers a second, and $views seat maps a second asked by people who only look"
docker compose run --rm -T -e EVENT=4 -e BUYERS=18000 -e RATE="$rate" -e VIEWS="$views" -e WATCH=120 \
  crowd run --quiet --no-color --log-output=none /load/sale.js > "$out" 2>&1 &
for at in 30 60 90; do
  sleep 27
  echo "--- $(tools/now.sh), about $at seconds into the sale, the dashboard says:"
  tools/dashboard-numbers.sh
done
wait
echo
sed -n '/TOTAL RESULTS/,$p' "$out"
