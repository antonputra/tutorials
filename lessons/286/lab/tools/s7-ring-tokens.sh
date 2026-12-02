#!/bin/bash
# s7-ring-tokens.sh <buyer>...: the card, device and address tokens a buyer of stage 6's history used, read from
# stage 6's import files (data/import/, made by data/history.py --seed 25; read only). Prints: buyer kind token.
set -euo pipefail
cd "$(dirname "$0")/../data/import"
want=" $* "
awk -F, -v want="$want" '
  { sub(/\r$/, "") }       # the files end their lines with CR LF
  FILENAME == "uses.csv"   { if (index(want, " " $1 " ")) { used[$2] = used[$2] " " $1 }; next }
  FILENAME == "things.csv" { if ($1 in used) { n = split(used[$1], bs, " "); for (i = 1; i <= n; i++) if (bs[i] != "") print bs[i], $2, $3 } }
' uses.csv things.csv | sort -k1,1n -k2,2 -s
echo "rings.csv: the ring of each buyer asked (size, buyer):"
for b in "$@"; do awk -F, -v b="$b" '{ sub(/\r$/, "") } $2 == b {print "  " $0}' rings.csv; done
