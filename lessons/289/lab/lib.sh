#!/bin/bash
# lib.sh: what every script of the lab shares. Scripts source it; nobody runs it.
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "the lab changes the network: run it as root (sudo $0)" >&2; exit 1; }

LAB_REAL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# The configuration files name each other by full path, /lab/..., so the lab answers at /lab.
[ -e /lab ] || ln -s "$LAB_REAL" /lab
[ "$(cd /lab && pwd -P)" = "$LAB_REAL" ] || { echo "/lab is another folder; move it away first" >&2; exit 1; }
LAB=/lab
OUT=$LAB/out            # made by the lab: keys, certificates, logs (not in Git)
RUN=/run/netlab         # process ids, sockets, the DHCP leases
STATE=/var/lib/netlab   # the database's files
mkdir -p "$OUT/logs" "$RUN"

# Every computer, switch and router of the small internet is one network namespace.
ALL_NS="laptop desktop server switch home ispa resolver root-dns com-dns ns1 edge ispb transit stranger db buyers lb app1 app2"

# The DHCP client, the same command for the laptop and the desktop.
DHCP_CLIENT="udhcpc -i eth0 -f -q -n -s /lab/src/dhcp-client.sh"

# MAC addresses come from the range reserved for documentation: 00:00:5e:00:53:00 to :ff.
mac() { printf '00:00:5e:00:53:%s' "$1"; }

# n <namespace> <command...>: run a command in one computer.
n() { local ns=$1; shift; ip netns exec "$ns" "$@"; }

has_ns() { ip netns list 2>/dev/null | awk '{print $1}' | grep -qx "$1"; }

# mkns <name>: a new computer, with the same known start on any kernel:
# no IPv6 (step 7 turns it on for a minute), no forwarding, no reverse-path filter.
mkns() {
  local ns=$1
  has_ns "$ns" && return 0
  ip netns add "$ns"
  mkdir -p "/etc/netns/$ns"; : > "/etc/netns/$ns/resolv.conf"    # its own, empty, DNS settings
  n "$ns" sysctl -qw net.ipv6.conf.all.disable_ipv6=1 net.ipv6.conf.default.disable_ipv6=1 \
     net.ipv4.ip_forward=0 net.ipv4.conf.all.rp_filter=0 net.ipv4.conf.default.rp_filter=0
  n "$ns" ip link set lo up
}

# rmns <name>: stop what runs in a computer, then take it away with its cables.
rmns() {
  local ns=$1 pids i
  has_ns "$ns" || { rm -rf "/etc/netns/$ns"; return 0; }
  pids=$(ip netns pids "$ns" 2>/dev/null || true)
  [ -z "$pids" ] || kill $pids 2>/dev/null || true
  for i in $(seq 30); do [ -z "$(ip netns pids "$ns" 2>/dev/null)" ] && break; sleep 0.1; done
  pids=$(ip netns pids "$ns" 2>/dev/null || true)
  [ -z "$pids" ] || kill -9 $pids 2>/dev/null || true
  ip netns del "$ns"; rm -rf "/etc/netns/$ns"
}

# cable <ns> <card> <mac> <ns> <card> <mac>: one cable, a card at each end, both switched on.
cable() {
  ip link add "$2" netns "$1" address "$(mac "$3")" type veth peer name "$5" netns "$4" address "$(mac "$6")"
  n "$1" ip link set "$2" up
  n "$4" ip link set "$5" up
  local i                                           # each card sees the cable a moment later,
  for i in $(seq 60); do                            # and one of the two up to a second after the other
    [ "$(n "$1" cat "/sys/class/net/$2/operstate")" = up ] &&
      [ "$(n "$4" cat "/sys/class/net/$5/operstate")" = up ] && break
    sleep 0.05
  done
}

# switch_in <ns> <name> <mac> [address/mask]: a switch inside a computer (a bridge).
switch_in() {
  n "$1" ip link add "$2" address "$(mac "$3")" type bridge
  n "$1" ip link set "$2" up
  [ -z "${4:-}" ] || n "$1" ip addr add "$4" dev "$2"
}

# plug <ns> <card> <switch>: put a card into a switch as one of its ports.
plug() { n "$1" ip link set "$2" master "$3"; }

routing_on() { n "$1" sysctl -qw net.ipv4.ip_forward=1; }

# start <name> <ns> <command...>: a program that keeps running in a computer.
# Its output goes to out/logs/<name>.log, its process id to /run/netlab/<name>.pid.
start() {
  local name=$1 ns=$2; shift 2
  stop "$name"
  ip netns exec "$ns" "$@" > "$OUT/logs/$name.log" 2>&1 < /dev/null &
  echo $! > "$RUN/$name.pid"
}

stop() {
  local f="$RUN/$1.pid" pid i
  [ -f "$f" ] || return 0
  pid=$(cat "$f"); rm -f "$f"
  kill "$pid" 2>/dev/null || return 0
  for i in $(seq 50); do kill -0 "$pid" 2>/dev/null || return 0; sleep 0.1; done
  kill -9 "$pid" 2>/dev/null || true
}

# wait_listen <ns> t|u <port>: wait until a program listens on a TCP or UDP port.
wait_listen() {
  local i
  for i in $(seq 150); do
    n "$1" ss -H -ln"$2" 2>/dev/null | grep -q ":$3 " && return 0
    sleep 0.1
  done
  echo "nothing listens in $1 on port $3" >&2; return 1
}

# wait_for <seconds> <command...>: wait until a command succeeds.
wait_for() {
  local s=$1 i; shift
  for i in $(seq $((s * 5))); do "$@" >/dev/null 2>&1 && return 0; sleep 0.2; done
  echo "gave up waiting for: $*" >&2; return 1
}

# run_phases "$@": a step's script names its phases in ALL; "all" runs them in order.
run_phases() {
  local p q
  [ $# -gt 0 ] || set -- all
  for p in "$@"; do
    if [ "$p" = all ]; then for q in $ALL; do "phase_${q//-/_}"; done
    elif declare -F "phase_${p//-/_}" >/dev/null; then "phase_${p//-/_}"
    else echo "$0: no phase '$p'" >&2; exit 2; fi
  done
}
