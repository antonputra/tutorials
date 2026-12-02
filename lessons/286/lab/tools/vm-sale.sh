#!/bin/bash
# vm-sale.sh <label> [none | memory <MB a second> | pile "<MB> <copies a second> <seconds>" | cpu <seconds> |
# disk <MB a second>]: the theater sale on the
# virtual machines, with or without a second program running beside it (vm/sales-report, a stand-in).
# 3,000 buyers arrive within 30 seconds for 2,000 seats.
#
#   SERVER  the machine with the app            tickets1
#   DBVM    the machine with the database       the same as SERVER
#   JOBVM   the machine the second program runs on   the same as SERVER
#   CROWD   the machine the buyers come from    crowd1
#   JOB_AT  the second program starts this many seconds after the sale   3
#   FREE_AT with "disk": the file the second program wrote is deleted this many seconds after it started,
#           as a person would once they found it (150). The timer is set before the disk fills.
#
# It starts three watchers on every machine it uses (vmstat, watch-memory.sh, and from the crowd's machine two
# probes of the site), starts the sale, starts the second program, waits for the sale to end, and prints the
# crowd tool's summary. Everything a watcher wrote stays in ~/runs/<label>-* on its machine.
set -uo pipefail
cd "$(dirname "$0")/.."
label="$1"; job="${2:-none}"; amount="${3:-}"
server="${SERVER:-tickets1}"; dbvm="${DBVM:-$server}"; jobvm="${JOBVM:-$server}"; crowd="${CROWD:-crowd1}"
job_at="${JOB_AT:-3}"
ip() { multipass info "$1" --format json | python3 -c 'import json, sys; print(list(json.load(sys.stdin)["info"].values())[0]["ipv4"][0])'; }
server_ip="$(ip "$server")"
machines="$server"
for m in "$dbvm" "$jobvm"; do case " $machines " in *" $m "*) ;; *) machines="$machines $m" ;; esac; done
say() { echo "$(tools/now.sh)  $*"; }
# Start a program in a machine and leave it running after the command that started it has ended.
detach() { tools/vm.sh "$1" "mkdir -p ~/runs; setsid nohup $3 > ~/runs/$2 2>&1 < /dev/null & sleep 0.3"; }

say "the app is on $server ($server_ip), the database on $dbvm, the crowd on $crowd; the second program: $job $amount$([ "$job" = none ] || echo " on $jobvm, $job_at s after the sale starts")"
for m in $machines; do
  tools/vm.sh "$m" "mkdir -p ~/runs; date '+%Y-%m-%d %H:%M:%S' > ~/runs/$label.start; sudo systemctl reset-failed sales-report 2> /dev/null; true"
  detach "$m" "$label-vmstat.txt" "vmstat -t -w 1"
  detach "$m" "$label-memory.txt" "watch-memory.sh"
done
if [ "$job" = disk ]; then   # the room left on the disk, a line a second, kept in memory: a full disk takes no more lines
  tools/vm.sh "$jobvm" "setsid nohup bash -c 'while :; do echo \"\$(date +%T)  \$(df -m --output=avail / | tail -1 | tr -d \" \") MB free on the disk\"; sleep 1; done' > /dev/shm/$label-disk.txt 2>&1 < /dev/null & sleep 0.3"
fi
detach "$crowd" "$label-probe-app.txt" "bash ~/repro4/probe.sh http://$server_ip/healthz"
detach "$crowd" "$label-probe-app-and-database.txt" "bash ~/repro4/probe.sh http://$server_ip/events/1/seats"
sleep 2

sale="sudo docker run --rm --network host -v ~/repro4:/load -e BASE=http://$server_ip -e EVENT=2 -e BUYERS=3000 -e ARRIVE=30 grafana/k6:2.4.0 run --quiet --no-color --log-output=none /load/sale.js"
say "on $crowd, the sale starts:  $sale"
detach "$crowd" "$label-k6.txt" "$sale"
if [ "$job" != none ]; then
  sleep "$job_at"
  start="sudo systemd-run --unit=sales-report --uid=tickets /usr/local/bin/sales-report $job $amount"
  if [ "$job" = disk ]; then
    free="sudo systemd-run --unit=free-the-disk --on-active=${FREE_AT:-150} /bin/rm -f /var/tmp/sales-report.export"
    say "on $jobvm, a timer is set to delete the program's file ${FREE_AT:-150} s from now:  $free"
    VM_TIMEOUT=20 tools/vm.sh "$jobvm" "sudo systemctl reset-failed free-the-disk 2> /dev/null; $free 2>&1" | sed 's/^/                 /'
  fi
  say "on $jobvm, the second program starts:  $start"
  VM_TIMEOUT=20 tools/vm.sh "$jobvm" "$start 2>&1" | sed 's/^/                 /'
fi
# The sale is over when the crowd tool's container is gone. The crowd's machine is asked, not the server:
# a server that is out of memory may not answer.
sleep 20
while :; do
  left="$(VM_TIMEOUT=20 tools/vm.sh "$crowd" 'sudo docker ps -q --filter ancestor=grafana/k6:2.4.0 | wc -l' 2> /dev/null | tr -d '[:space:]')"
  [ "$left" = 0 ] && break
  sleep 5
done
say "the sale is over"
if [ "$job" = disk ]; then
  while [ "$(VM_TIMEOUT=20 tools/vm.sh "$jobvm" 'systemctl is-active free-the-disk.timer' 2> /dev/null | tr -d '[:space:]')" = active ]; do sleep 5; done
  say "on $jobvm, the timer has deleted the program's file"
  VM_TIMEOUT=30 tools/vm.sh "$jobvm" "pkill -f '^bash -c while :; do echo'; cp /dev/shm/$label-disk.txt ~/runs/; true"
fi
sleep 3
for m in $machines; do VM_TIMEOUT=30 tools/vm.sh "$m" "date '+%Y-%m-%d %H:%M:%S' > ~/runs/$label.end; pkill -x vmstat; pkill -f '^/bin/bash /usr/local/bin/watch-memory.sh'; true"; done
VM_TIMEOUT=30 tools/vm.sh "$crowd" "pkill -f '^bash [^ ]*repro4/probe.sh'; true"
echo
echo "the crowd tool's summary (~/runs/$label-k6.txt on $crowd):"
tools/vm.sh "$crowd" "sed -n '/TOTAL RESULTS/,\$p' ~/runs/$label-k6.txt"
