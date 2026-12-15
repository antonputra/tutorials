#!/bin/bash
# captures.sh: one pass through the twelve steps, from nothing to the last capture.
# It builds each step with the scripts in steps/, runs every command whose output the
# video shows through cap.sh, and leaves the finished small internet running.
#
#   EVIDENCE=<an empty folder> ./captures.sh        the whole pass
#   FROM=6 TO=7 EVIDENCE=<folder> ./captures.sh     a trial: build up to step 5, capture 6 and 7
. "$(dirname "$0")/lib.sh"

export EVIDENCE="${EVIDENCE:-$LAB_REAL/out/evidence-$(date +%Y%m%d-%H%M%S)}"
FROM=${FROM:-1}; TO=${TO:-12}
mkdir -p "$EVIDENCE"
if ls "$EVIDENCE"/[0-9][0-9]-*.txt > /dev/null 2>&1; then
  echo "captures.sh: $EVIDENCE holds captures already. A capture is never written over: name an empty folder." >&2
  exit 1
fi

step() { local s=$1; shift; "$LAB"/steps/"$s"-*.sh "$@"; }

# cap <file> '<command>': run one command and keep what it prints.
cap() { "$LAB/cap.sh" "$1" "$2" > /dev/null || true; echo "  kept $1"; }

# tap <file> '<command>' [ready]: start a command that listens (tcpdump, a receiver) next to
# the commands that follow, as in a second terminal. It waits until the command says it is ready.
TAPS=()
tap() {
  local ready=${3:-listening on} i
  "$LAB/cap.sh" "$1" "$2" > /dev/null &
  TAPS+=("$!")
  for i in $(seq 100); do grep -q "$ready" "$EVIDENCE/$1" 2>/dev/null && return 0; sleep 0.1; done
  echo "captures.sh: $1 never said '$ready'" >&2; exit 1
}

# untap [seconds]: let the listeners finish (tcpdump -c N stops by itself), wait at most
# that long, then stop the tcpdumps that are still running, as Ctrl-C would.
untap() {
  local until=$((SECONDS + ${1:-3})) pid alive
  while [ "$SECONDS" -lt "$until" ]; do
    alive=0; for pid in "${TAPS[@]}"; do kill -0 "$pid" 2>/dev/null && alive=1; done
    [ "$alive" = 1 ] || break
    sleep 0.2
  done
  pkill -INT -x tcpdump 2>/dev/null || true
  wait "${TAPS[@]}" 2>/dev/null || true
  TAPS=()
}

LAPTOP=00:00:5e:00:53:01
SERVER=00:00:5e:00:53:03

captures_00() {
  cap 00-01-versions.txt 'uname -sr; . /etc/os-release; echo "$PRETTY_NAME"; dpkg-query -W -f "\${Package} \${Version}\n" iproute2 iputils-ping tcpdump traceroute python3 curl openssl dnsmasq-base udhcpc bind9 bind9-dnsutils nftables conntrack frr haproxy apache2-utils postgresql-18 socat netcat-openbsd'
}

captures_01() {
  step 01 build
  cap 01-01-laptop-card.txt 'ip netns exec laptop ip -br link show type veth'
  cap 01-02-server-card.txt 'ip netns exec server ip -br link show type veth'
  cap 01-03-laptop-no-ip-address.txt 'ip netns exec laptop ip -br addr show dev eth0'
  tap 01-04-server-tcpdump.txt 'ip netns exec server tcpdump -i eth0 -e -n -XX -c 1'
  tap 01-05-server-reads-the-frame.txt 'ip netns exec server python3 src/recv_frame.py eth0' 'waiting on'
  cap 01-06-laptop-sends-one-frame.txt "ip netns exec laptop python3 src/send_frame.py eth0 $SERVER 'Hello, server. This is the laptop, on one cable.'"
  untap
}

captures_02() {
  step 02 break
  cap 02-01-desktop-card-no-cable.txt 'ip netns exec desktop ip -br link show type veth'
  tap 02-02-server-hears-nothing.txt 'ip netns exec server tcpdump -i eth0 -e -n ether proto 0x88b5'
  cap 02-03-desktop-sends-into-nothing.txt "ip netns exec desktop python3 src/send_frame.py eth0 $SERVER 'Hello, server. This is the desktop.'"
  untap 2
  step 02 fix
  cap 02-04-switch-ports.txt 'ip netns exec switch ip -br link show master br0'
  cap 02-05-switch-table-empty.txt 'ip netns exec switch bridge fdb show br br0 dynamic'
  tap 02-06-desktop-tcpdump.txt 'ip netns exec desktop tcpdump -i eth0 -e -n ether proto 0x88b5'
  tap 02-07-server-tcpdump.txt 'ip netns exec server tcpdump -i eth0 -e -n ether proto 0x88b5'
  cap 02-08-frame-1-laptop-to-server.txt "ip netns exec laptop python3 src/send_frame.py eth0 $SERVER 'Frame 1, from the laptop to the server.'"
  sleep 0.3
  cap 02-09-switch-table-after-frame-1.txt 'ip netns exec switch bridge fdb show br br0 dynamic'
  cap 02-10-frame-2-server-to-laptop.txt "ip netns exec server python3 src/send_frame.py eth0 $LAPTOP 'Frame 2, from the server back to the laptop.'"
  sleep 0.3
  cap 02-11-switch-table-after-frame-2.txt 'ip netns exec switch bridge fdb show br br0 dynamic'
  cap 02-12-frame-3-laptop-to-server.txt "ip netns exec laptop python3 src/send_frame.py eth0 $SERVER 'Frame 3, from the laptop to the server again.'"
  untap 2
  cap 02-13-switch-table-whole.txt 'ip netns exec switch bridge fdb show br br0'
}

captures_03() {
  step 03 break
  cap 03-01-laptop-address.txt 'ip netns exec laptop ip -br addr show dev eth0'
  cap 03-02-ping-desktop-same-network.txt 'ip netns exec laptop ping -c 2 192.168.1.11'
  cap 03-03-laptop-routes-before.txt 'ip netns exec laptop ip route'
  cap 03-04-ping-server-network-unreachable.txt 'ip netns exec laptop ping -c 2 203.0.113.10'
  step 03 fix
  cap 03-05-router-cards.txt 'ip netns exec home ip -br addr show type veth'
  cap 03-06-laptop-routes-after.txt 'ip netns exec laptop ip route'
  tap 03-07-laptop-tcpdump-arp-then-ping.txt 'ip netns exec laptop tcpdump -i eth0 -e -n -c 4 "arp or icmp"'
  cap 03-08-ping-server.txt 'ip netns exec laptop ping -c 2 203.0.113.10'
  untap
  cap 03-09-laptop-neighbors.txt 'ip netns exec laptop ip neigh'
  cap 03-10-router-neighbors.txt 'ip netns exec home ip neigh'
  cap 03-11-router-routes.txt 'ip netns exec home ip route'
  tap 03-12-laptop-tcpdump-nobody-answers.txt 'ip netns exec laptop tcpdump -i eth0 -e -n -c 3 arp'
  cap 03-13-ping-host-unreachable.txt 'ip netns exec laptop ping -c 3 192.168.1.50'
  untap
  cap 03-14-laptop-neighbors-failed.txt 'ip netns exec laptop ip neigh'
}

captures_04() {
  step 04 break
  cap 04-01-laptop-no-settings.txt 'ip netns exec laptop ip -br addr show dev eth0'
  cap 04-02-ping-network-unreachable.txt 'ip netns exec laptop ping -c 1 203.0.113.10'
  step 04 dnsmasq
  tap 04-03-router-tcpdump-dhcp.txt 'ip netns exec home tcpdump -i lan -e -n -vvv -K -c 4 "udp port 67 or udp port 68"'
  cap 04-04-laptop-asks.txt "ip netns exec laptop $DHCP_CLIENT -x hostname:laptop"
  untap
  cap 04-05-laptop-address.txt 'ip netns exec laptop ip -br addr show dev eth0'
  cap 04-06-laptop-routes.txt 'ip netns exec laptop ip route'
  cap 04-07-laptop-dns-server.txt 'ip netns exec laptop cat /etc/resolv.conf'
  step 04 desktop > /dev/null
  cap 04-08-router-leases.txt 'cat /run/netlab/home.leases'
  cap 04-09-router-dhcp-log.txt 'grep -E "DHCP(DISCOVER|OFFER|REQUEST|ACK)" out/logs/home-dnsmasq.log'
  cap 04-10-ping-server.txt 'ip netns exec laptop ping -c 2 203.0.113.10'
}

captures_05() {
  cap 05-01-server-listens-nothing.txt 'ip netns exec server ss -ltnp'
  tap 05-02-server-tcpdump-syn-rst.txt 'ip netns exec server tcpdump -i eth0 -n -c 2 "tcp port 80"'
  cap 05-03-curl-refused.txt 'ip netns exec laptop curl -sS http://203.0.113.10/'
  untap
  cap 05-04-curl-refused-verbose.txt 'ip netns exec laptop curl -sSv http://203.0.113.10/'
  cap 05-05-nc-refused.txt 'ip netns exec laptop nc -vz 203.0.113.10 80'
  step 05 web
  cap 05-06-server-listens.txt 'ip netns exec server ss -ltnp'
  cap 05-07-curl-answers.txt 'ip netns exec laptop curl -sS http://203.0.113.10/'
  cap 05-08-curl-another-port-refused.txt 'ip netns exec laptop curl -sS http://203.0.113.10:8080/'
  # a whole cable first: 1,000 messages over UDP
  tap 05-09-udp-whole-cable-received.txt 'ip netns exec server python3 src/numbered.py receive udp 9000' 'waiting for'
  cap 05-10-udp-whole-cable-sent.txt 'ip netns exec laptop python3 src/numbered.py send udp 203.0.113.10 9000 1000'
  untap 10
  # now the cable loses one packet in ten
  step 05 loss-on
  cap 05-11-loss-on-the-cable.txt 'ip netns exec home tc qdisc show dev wan'
  tap 05-12-udp-received.txt 'ip netns exec server python3 src/numbered.py receive udp 9000' 'waiting for'
  cap 05-13-udp-sent.txt 'ip netns exec laptop python3 src/numbered.py send udp 203.0.113.10 9000 1000'
  untap 10
  cap 05-14-tcp-counters-before.txt 'ip netns exec laptop nstat -asz TcpOutSegs TcpRetransSegs'
  tap 05-15-tcp-received.txt 'ip netns exec server python3 src/numbered.py receive tcp 9000' 'waiting for'
  cap 05-16-tcp-sent.txt 'ip netns exec laptop python3 src/numbered.py send tcp 203.0.113.10 9000 1000'
  untap 60
  cap 05-17-tcp-counters-after.txt 'ip netns exec laptop nstat -asz TcpOutSegs TcpRetransSegs'
  step 05 loss-off
  cap 05-18-cable-whole-again.txt 'ip netns exec home tc qdisc show dev wan'
}

captures_06() {
  cap 06-01-curl-could-not-resolve.txt 'ip netns exec laptop curl -sS http://tickets.example.com/'
  cap 06-02-ping-name-resolution-fails.txt 'ip netns exec laptop ping -c 1 tickets.example.com'
  cap 06-03-dig-refused.txt 'ip netns exec laptop dig tickets.example.com'
  step 06 network
  cap 06-04-provider-routes.txt 'ip netns exec ispa ip route'
  cap 06-05-curl-by-address-still-works.txt 'ip netns exec laptop curl -sS http://203.0.113.10/'
  step 06 dns
  tap 06-06-resolver-tcpdump-first-question.txt 'ip netns exec resolver tcpdump -i eth0 -n "udp port 53"'
  cap 06-07-dig-first-answer.txt 'ip netns exec laptop dig tickets.example.com'
  untap 2
  tap 06-08-resolver-tcpdump-second-question.txt 'ip netns exec resolver tcpdump -i eth0 -n "udp port 53"'
  sleep 2
  cap 06-09-dig-second-answer.txt 'ip netns exec laptop dig tickets.example.com'
  untap 2
  cap 06-10-home-router-dns-log.txt 'grep -E "tickets" out/logs/home-dnsmasq.log'
  cap 06-11-dig-trace.txt 'ip netns exec laptop dig +trace tickets.example.com'
  cap 06-12-ask-root-directly.txt 'ip netns exec laptop dig +norecurse @192.0.2.10 tickets.example.com'
  cap 06-13-ask-com-directly.txt 'ip netns exec laptop dig +norecurse @192.0.2.20 tickets.example.com'
  cap 06-14-ask-ns1-directly.txt 'ip netns exec laptop dig +norecurse @203.0.113.2 tickets.example.com'
  cap 06-15-curl-by-name.txt 'ip netns exec laptop curl -sS http://tickets.example.com/'
  cap 06-16-ping-by-name.txt 'ip netns exec laptop ping -c 1 tickets.example.com'
}

captures_07() {
  step 07 break
  cap 07-01-provider-routes.txt 'ip netns exec ispa ip route'
  tap 07-02-server-tcpdump.txt 'ip netns exec server tcpdump -i eth0 -n -c 3 icmp'
  tap 07-03-provider-tcpdump.txt 'ip netns exec ispa tcpdump -i to-edge -n -c 3 icmp'
  cap 07-04-ping-no-answer.txt 'ip netns exec laptop ping -c 1 -W 2 203.0.113.10'
  untap 2
  cap 07-05-curl-no-answer.txt 'ip netns exec laptop curl -sS --max-time 5 http://tickets.example.com/'
  step 07 fix
  cap 07-06-home-router-nat-rule.txt 'ip netns exec home nft list ruleset'
  tap 07-07-home-router-inside-tcpdump.txt 'ip netns exec home tcpdump -i lan -n -c 2 icmp'
  tap 07-08-home-router-outside-tcpdump.txt 'ip netns exec home tcpdump -i wan -n -c 2 icmp'
  tap 07-09-server-tcpdump.txt 'ip netns exec server tcpdump -i eth0 -n -c 2 icmp'
  cap 07-10-ping-answers.txt 'ip netns exec laptop ping -c 1 203.0.113.10'
  untap
  cap 07-11-curl-server-sees-public-address.txt 'ip netns exec laptop curl -sS http://tickets.example.com/'
  cap 07-12-home-router-nat-table.txt 'ip netns exec home conntrack -L'
  cap 07-13-server-log.txt 'tail -n 2 out/logs/server-site.log'
  # one minute of IPv6: the laptop's own address arrives at the server
  step 07 ipv6-on
  cap 07-14-ipv6-laptop-address.txt 'ip netns exec laptop ip -6 -br addr show dev eth0'
  tap 07-15-ipv6-server-tcpdump.txt 'ip netns exec server tcpdump -i eth0 -n -c 2 "icmp6 and (ip6[40] == 128 or ip6[40] == 129)"'
  cap 07-16-ipv6-ping.txt 'ip netns exec laptop ping -c 2 2001:db8:203::10'
  untap
  cap 07-17-ipv6-neighbors.txt 'ip netns exec laptop ip -6 neigh show dev eth0'
  cap 07-18-ipv6-traceroute.txt 'ip netns exec laptop traceroute -n 2001:db8:203::10'
  step 07 ipv6-off
}

captures_08() {
  step 08 break
  cap 08-01-ping-net-unreachable.txt 'ip netns exec laptop ping -c 2 203.0.113.10'
  cap 08-02-provider-a-routes-before.txt 'ip netns exec ispa ip route'
  cap 08-03-curl-before.txt 'ip netns exec laptop curl -sS --max-time 5 http://203.0.113.10/'
  step 08 fix
  cap 08-04-bgp-neighbors.txt 'vtysh -N ispa -c "show bgp summary"'
  cap 08-05-bgp-table.txt 'vtysh -N ispa -c "show ip bgp"'
  cap 08-06-provider-a-routes.txt 'ip netns exec ispa ip route'
  cap 08-07-provider-b-bgp-table.txt 'vtysh -N ispb -c "show ip bgp"'
  cap 08-08-transit-bgp-table.txt 'vtysh -N transit -c "show ip bgp"'
  cap 08-09-ping.txt 'ip netns exec laptop ping -c 2 203.0.113.10'
  cap 08-10-traceroute.txt 'ip netns exec laptop traceroute -n 203.0.113.10'
  cap 08-11-curl.txt 'ip netns exec laptop curl -sS http://tickets.example.com/'
  # provider B takes its announcement away, while the laptop pings five times a second
  tap 08-12-ping-while-the-route-goes.txt 'ip netns exec laptop ping -D -i 0.2 -c 30 203.0.113.10' 'bytes from'
  sleep 2
  cap 08-13-provider-b-withdraws.txt 'date +%s.%N; vtysh -N ispb -c "configure terminal" -c "router bgp 64501" -c "address-family ipv4 unicast" -c "no network 203.0.113.0/24"; date +%s.%N'
  untap 10
  step 08 withdrawn
  cap 08-14-bgp-table-without-the-prefix.txt 'vtysh -N ispa -c "show ip bgp"'
  cap 08-15-provider-a-routes-without.txt 'ip netns exec ispa ip route'
  sleep 8   # a router sends this error only so often; after a pause it says it again
  cap 08-16-ping-net-unreachable-again.txt 'ip netns exec laptop ping -c 2 203.0.113.10'
  cap 08-17-curl-site-gone.txt 'ip netns exec laptop curl -sS --max-time 5 http://tickets.example.com/'
  cap 08-18-transit-bgp-table-without.txt 'vtysh -N transit -c "show ip bgp"'
  # ping keeps its first line to itself until it has an answer to print, so wait for the command line only
  tap 08-19-ping-while-the-route-returns.txt 'ip netns exec laptop ping -D -i 0.2 -c 30 203.0.113.10' 'ping -D'
  sleep 2
  cap 08-20-provider-b-announces.txt 'date +%s.%N; vtysh -N ispb -c "configure terminal" -c "router bgp 64501" -c "address-family ipv4 unicast" -c "network 203.0.113.0/24"; date +%s.%N'
  untap 10
  step 08 announced
  # the cable between the two providers is cut
  cap 08-21-traceroute-direct.txt 'ip netns exec laptop traceroute -n 203.0.113.10'
  tap 08-22-ping-while-the-cable-is-cut.txt 'ip netns exec laptop ping -D -i 0.2 -c 30 203.0.113.10' 'bytes from'
  sleep 2
  cap 08-23-cable-cut.txt 'date +%s.%N; ip netns exec ispa ip link set to-ispb down; date +%s.%N'
  untap 10
  step 08 rerouted
  cap 08-24-bgp-neighbors-after-cut.txt 'vtysh -N ispa -c "show bgp summary"'
  cap 08-25-bgp-table-after-cut.txt 'vtysh -N ispa -c "show ip bgp"'
  cap 08-26-traceroute-through-transit.txt 'ip netns exec laptop traceroute -n 203.0.113.10'
  cap 08-27-curl-still-answers.txt 'ip netns exec laptop curl -sS http://tickets.example.com/'
  cap 08-28-cable-mended.txt 'date +%s.%N; ip netns exec ispa ip link set to-ispb up; date +%s.%N'
  step 08 direct
  cap 08-29-bgp-neighbors-after-mend.txt 'date +%s.%N; vtysh -N ispa -c "show bgp summary"'
  cap 08-30-traceroute-direct-again.txt 'ip netns exec laptop traceroute -n 203.0.113.10'
  cap 08-31-how-often-a-router-says-unreachable.txt 'ip netns exec ispa sysctl net.ipv4.icmp_ratelimit net.ipv4.icmp_ratemask'
}

captures_09() {
  tap 09-01-provider-a-reads-the-login.txt 'ip netns exec ispa tcpdump -i to-ispb -n -A -c 1 "tcp dst port 80 and greater 80"'
  cap 09-02-login-over-http.txt 'ip netns exec laptop curl -sS -d email=buyer@example.com -d password=friday-seat-42 http://tickets.example.com/login'
  untap
  step 09 ca
  cap 09-03-site-certificate.txt 'openssl x509 -in out/tls/tickets.example.com.crt -noout -subject -issuer -dates -ext subjectAltName'
  cap 09-04-authority-certificate.txt 'openssl x509 -in out/tls/ca.crt -noout -subject -issuer'
  step 09 https
  cap 09-05-server-listens.txt 'ip netns exec server ss -ltnp'
  cap 09-06-curl-authority-not-trusted.txt 'ip netns exec laptop curl -sS https://tickets.example.com/'
  cap 09-07-server-log-handshake-given-up.txt 'tail -n 1 out/logs/server-site.log'
  cap 09-08-curl-port-80-closed.txt 'ip netns exec laptop curl -sS http://tickets.example.com/'
  step 09 trust
  cap 09-09-curl-trusted.txt 'ip netns exec laptop curl -sS https://tickets.example.com/'
  cap 09-10-curl-handshake.txt 'ip netns exec laptop curl -sSv https://tickets.example.com/'
  tap 09-11-provider-a-cannot-read.txt 'ip netns exec ispa tcpdump -i to-ispb -n -A -c 4 "tcp dst port 443 and greater 80"'
  cap 09-12-login-over-https.txt 'ip netns exec laptop curl -sS -d email=buyer@example.com -d password=friday-seat-42 https://tickets.example.com/login'
  untap
  cap 09-13-openssl-handshake.txt 'ip netns exec laptop openssl s_client -connect tickets.example.com:443 -servername tickets.example.com -brief'
}

captures_10() {
  step 10 break
  cap 10-01-database-listens.txt 'ip netns exec db ss -ltnp'
  cap 10-02-stranger-reads-the-orders.txt 'ip netns exec stranger psql -h 203.0.113.20 -U postgres -d tickets -c "SELECT * FROM orders"'
  cap 10-03-stranger-closed-port-refused.txt 'ip netns exec stranger nc -vz 203.0.113.20 5433'
  step 10 fix
  cap 10-04-firewall-rules.txt 'ip netns exec edge nft list ruleset'
  cap 10-05-stranger-how-many-tries.txt 'ip netns exec stranger sysctl net.ipv4.tcp_syn_retries net.ipv4.tcp_syn_linear_timeouts'
  tap 10-06-edge-tcpdump-syn-again-and-again.txt 'ip netns exec edge tcpdump -i uplink -n -ttt -c 11 "tcp port 5432"'
  tap 10-07-database-hears-nothing.txt 'ip netns exec db tcpdump -i eth0 -n "tcp port 5432"'
  cap 10-08-stranger-timed-out.txt 'time ip netns exec stranger psql -h 203.0.113.20 -U postgres -d tickets -c "SELECT * FROM orders"'
  untap 5
  cap 10-09-stranger-nc-timed-out.txt 'ip netns exec stranger nc -vz -w 5 203.0.113.20 5432'
  cap 10-10-stranger-curl-timed-out.txt 'ip netns exec stranger curl -sS --connect-timeout 5 http://203.0.113.20:5432/'
  cap 10-11-stranger-site-still-answers.txt 'ip netns exec stranger curl -sS --resolve tickets.example.com:443:203.0.113.10 https://tickets.example.com/'
  cap 10-12-laptop-site-still-answers.txt 'ip netns exec laptop curl -sS https://tickets.example.com/'
  cap 10-13-stranger-ping-no-answer.txt 'ip netns exec stranger ping -c 2 -W 2 203.0.113.10'
  cap 10-14-firewall-counter.txt 'ip netns exec edge nft list chain inet firewall forward'
  cap 10-15-company-server-still-reads.txt 'ip netns exec server psql -h 203.0.113.20 -U postgres -d tickets -c "SELECT count(*) FROM orders"'
}

BALANCER_TABLE='echo "show stat" | socat stdio /run/netlab/haproxy.sock | cut -d, -f1,2,8,18,37'
BALANCER_ERRORS='echo "show stat" | socat stdio /run/netlab/haproxy.sock | cut -d, -f1,2,8,14,15,16,17,18,41,44'
LOAD='ip netns exec buyers ab -q -c 240 -n 6000 https://tickets.example.com/'

captures_11() {
  step 11 break
  cap 11-01-one-buyer.txt 'ip netns exec buyers curl -sS https://tickets.example.com/'
  cap 11-02-load-one-server.txt "$LOAD"
  cap 11-03-server-log-503.txt 'grep -c "\" 200 " out/logs/server-site.log; grep -c "\" 503 " out/logs/server-site.log; grep "\" 503 " out/logs/server-site.log | tail -n 1'
  step 11 fix
  cap 11-04-balancer-servers.txt "$BALANCER_TABLE"
  cap 11-05-four-requests.txt 'for i in 1 2 3 4; do ip netns exec laptop curl -sS https://tickets.example.com/ | grep Served; done'
  cap 11-06-what-the-app-server-sees.txt 'ip netns exec laptop curl -sS https://tickets.example.com/'
  cap 11-07-balancer-listens.txt 'ip netns exec lb ss -ltnp'
  cap 11-08-app-server-listens.txt 'ip netns exec app1 ss -ltnp'
  cap 11-09-load-two-servers.txt "$LOAD"
  cap 11-10-balancer-counters.txt "$BALANCER_ERRORS"
  # one of the two dies while 100 buyers are on the site
  tap 11-11-load-while-one-server-dies.txt 'ip netns exec buyers ab -q -c 100 -n 3000 https://tickets.example.com/' 'ApacheBench'
  sleep 4
  cap 11-12-app1-dies.txt 'date +%T.%N; kill -9 $(cat /run/netlab/app1-site.pid); date +%T.%N'
  untap 120
  step 11 stop-app1
  cap 11-13-balancer-servers-one-down.txt "$BALANCER_TABLE"
  cap 11-14-balancer-counters-one-down.txt "$BALANCER_ERRORS"
  cap 11-15-balancer-servers-state.txt 'echo "show servers state" | socat stdio /run/netlab/haproxy.sock'
  cap 11-16-four-requests-one-server.txt 'for i in 1 2 3 4; do ip netns exec laptop curl -sS https://tickets.example.com/ | grep Served; done'
  step 11 start-app1
  sleep 3
  cap 11-17-balancer-servers-both-up.txt "$BALANCER_TABLE"
}

captures_12() {
  step 12 check > /dev/null
  # the first packet of the connection going (SYN) and the first one coming back (SYN and ACK)
  local first='tcp port 443 and tcp[tcpflags] & tcp-syn != 0'
  tap 12-01-stop-laptop.txt "ip netns exec laptop tcpdump -i eth0 -e -n -v -K -c 2 '$first'"
  tap 12-02-stop-home-router-inside.txt "ip netns exec home tcpdump -i lan -e -n -v -K -c 2 '$first'"
  tap 12-03-stop-home-router-outside.txt "ip netns exec home tcpdump -i wan -e -n -v -K -c 2 '$first'"
  tap 12-04-stop-provider-a.txt "ip netns exec ispa tcpdump -i to-ispb -e -n -v -K -c 2 '$first'"
  tap 12-05-stop-provider-b.txt "ip netns exec ispb tcpdump -i to-edge -e -n -v -K -c 2 '$first'"
  tap 12-06-stop-edge-router.txt "ip netns exec edge tcpdump -i public -e -n -v -K -c 2 '$first'"
  tap 12-07-stop-balancer-outside.txt "ip netns exec lb tcpdump -i eth0 -e -n -v -K -c 2 '$first'"
  # behind the balancer the request is plain HTTP again, so the capture can show its text
  tap 12-08-stop-balancer-inside.txt 'ip netns exec lb tcpdump -i eth1 -e -n -v -K -A "tcp dst port 8080"'
  tap 12-09-stop-app1.txt 'ip netns exec app1 tcpdump -i eth0 -e -n -v -K -A "tcp dst port 8080"'
  tap 12-10-stop-app2.txt 'ip netns exec app2 tcpdump -i eth0 -e -n -v -K -A "tcp dst port 8080"'
  cap 12-11-the-request.txt 'ip netns exec laptop curl -sS https://tickets.example.com/'
  untap 2
  cap 12-12-the-trip-in-one-table.txt "python3 src/trip_table.py $EVIDENCE"
  cap 12-13-the-answer-coming-back.txt "python3 src/trip_table.py --answer $EVIDENCE"
  cap 12-14-traceroute.txt 'ip netns exec laptop traceroute -n -m 8 tickets.example.com'
  cap 12-15-traceroute-tcp-443.txt 'ip netns exec laptop traceroute -n -T -p 443 tickets.example.com'
  # the card to keep: for each error, the table behind it and the command that prints it
  cap 12-20-card-switch-table.txt 'ip netns exec switch bridge fdb show br br0 dynamic'
  cap 12-21-card-routes.txt 'ip netns exec laptop ip route'
  cap 12-22-card-neighbors.txt 'ip netns exec laptop ip neigh'
  cap 12-23-card-dhcp-leases.txt 'cat /run/netlab/home.leases'
  cap 12-24-card-listening-ports.txt 'ip netns exec lb ss -ltn'
  cap 12-25-card-dns-answer.txt 'ip netns exec laptop dig tickets.example.com'
  cap 12-26-card-nat-table.txt 'ip netns exec home conntrack -L'
  cap 12-27-card-bgp-table.txt 'vtysh -N ispa -c "show ip bgp"'
  cap 12-28-card-provider-routes.txt 'ip netns exec ispa ip route'
  cap 12-29-card-certificate.txt 'ip netns exec laptop openssl s_client -connect tickets.example.com:443 -servername tickets.example.com -brief'
  cap 12-30-card-firewall-rules.txt 'ip netns exec edge nft list ruleset'
  cap 12-31-card-balancer-servers.txt "$BALANCER_TABLE"
}

"$LAB/down.sh" > /dev/null
if [ "$FROM" -gt 1 ]; then "$LAB/up.sh" $((FROM - 1)); else captures_00; fi
for s in $(seq "$FROM" "$TO"); do
  s=$(printf '%02d' "$s")
  echo "step $s"
  "captures_$s"
done
if [ "$FROM" = 1 ] && [ "$TO" = 12 ]; then
  (cd "$EVIDENCE" && sha256sum [0-9][0-9]-*.txt > sha256sums.txt)
  echo "every capture is in $EVIDENCE"
fi
