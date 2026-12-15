#!/usr/bin/env python3
"""The table of the evidence folder's README, made from the captures themselves.

    evidence_table.py <evidence folder>     prints the table, then the numbers, as Markdown

For every capture it quotes the command (the file's first line) and the one line that
matters. That line is found in the file by a pattern and copied, never typed. A pattern
that finds nothing stops the program: then a capture is not what this table says it is.
A quoted line loses the spaces at its ends, and a line over 200 characters is cut there
with "…". "…text…" is a part of a longer line.
"""
import glob
import os
import re
import sys

EMPTY = object()          # the command printed nothing
PART = "part"             # quote the match only, not the whole line

SPEC = [
    # step 0
    ("00-01", r"^Linux ", "The kernel, the system and every package, as installed in the image."),
    # step 1: two computers, one cable
    ("01-01", r"^eth0@", "The laptop's network card is up. It has a MAC address and nothing else."),
    ("01-02", r"^eth0@", "The server's card, with its own MAC address."),
    ("01-03", r"^eth0@", "The laptop has no IP address at all."),
    ("01-04", r"ethertype Unknown \(0x88b5\)", "The frame on the server's card: from the laptop's MAC to the server's MAC, a type, and the text in the bytes under it."),
    ("01-05", r"^a frame for ", "A program on the server reads the text out of the frame. No IP address was used."),
    ("01-06", r"^sent \d+ bytes", "The laptop sends one Ethernet frame built by hand: two MAC addresses, a type, the text."),
    # step 2: a third computer, a switch
    ("02-01", r"NO-CARRIER", "It breaks: the desktop's card has no cable. The card says NO-CARRIER."),
    ("02-02", r"^0 packets captured", "The server hears nothing."),
    ("02-03", r"^sent \d+ bytes", "The desktop's program reports no error: the frame left the program and went nowhere."),
    ("02-04", r"^port1@", "The fix: a switch with three ports, one cable to each computer."),
    ("02-05", EMPTY, "The switch's table of learned addresses is empty before the first frame."),
    ("02-06", r"^\d+ packets? captured", "The desktop saw frame 1 only, which was not for it: the switch did not know the server's port yet and sent the frame out of every port. Frames 2 and 3 never reached the desktop."),
    ("02-07", r"^\d+ packets? captured", "The server's card saw all three: frames 1 and 3 coming in, frame 2 going out."),
    ("02-08", r"^sent ", "Frame 1, laptop to server."),
    ("02-09", r"dev port1", "After frame 1 the switch knows one thing: the laptop's MAC is behind port 1."),
    ("02-10", r"^sent ", "Frame 2, server to laptop."),
    ("02-11", r"dev port2", "After frame 2 it also knows the server's MAC is behind port 2."),
    ("02-12", r"^sent ", "Frame 3, laptop to server again: now the switch sends it to port 2 only."),
    ("02-13", r"^00:00:5e:00:53:01 dev port1", "The whole table, with the switch's own permanent entries around the learned ones."),
    # step 3: another network, a router
    ("03-01", r"192\.168\.1\.10/24", "The laptop gets an IP address by hand."),
    ("03-02", r"bytes from 192\.168\.1\.11", "Same network: the laptop reaches the desktop with no router."),
    ("03-03", r"^192\.168\.1\.0/24 dev eth0", "The laptop's routing table has one line: its own network."),
    ("03-04", r"Network is unreachable", "It breaks: the server is on another network, and the laptop has no line for it."),
    ("03-05", r"^lan@", "The fix: a router, with one card in each network."),
    ("03-06", r"^default via 192\.168\.1\.1", "And one new line on the laptop: everything else goes to the router."),
    ("03-07", r"> 00:00:5e:00:53:11, ethertype IPv4.*203\.0\.113\.10: ICMP echo request", "After the ARP question and its answer: the frame goes to the router's MAC, the packet inside it to the server's IP."),
    ("03-08", r"bytes from 203\.0\.113\.10", "The same ping works. ttl=63: one router on the way."),
    ("03-09", r"^192\.168\.1\.1 dev eth0 lladdr", "The laptop's neighbor table: which MAC has which IP on its own network."),
    ("03-10", r"^203\.0\.113\.10 dev wan lladdr", "The router's neighbor table has neighbors on both sides."),
    ("03-11", r"^203\.0\.113\.0/24 dev wan", "The router's routes: the two networks it is plugged into."),
    ("03-12", r"Request who-has 192\.168\.1\.50", "A second error: the laptop asks who has an address nobody has, and nobody answers."),
    ("03-13", r"Destination Host Unreachable", "The error comes from the laptop itself (From 192.168.1.10): it could not find the MAC."),
    ("03-14", r"^192\.168\.1\.50 dev eth0 .*FAILED", "The neighbor table keeps the failure."),
    # step 4: DHCP
    ("04-01", r"^eth0@", "It breaks: a computer that just joined has no settings."),
    ("04-02", r"Network is unreachable", "So the same ping fails again."),
    ("04-03", r"Your-IP 192\.168\.1\.10", "The four messages on the home router's card, with every option: Discover, Offer, Request, ACK."),
    ("04-04", r"^udhcpc: lease of 192\.168\.1\.10 obtained", "The laptop asks, and gets an address, a mask, a router and a DNS server, for 12 hours."),
    ("04-05", r"192\.168\.1\.10/24", "The laptop's address, set by the answer."),
    ("04-06", r"^default via 192\.168\.1\.1", "Its default route, set by the answer."),
    ("04-07", r"^nameserver 192\.168\.1\.1", "Its DNS server, set by the answer (nothing answers there until step 6)."),
    ("04-08", r"192\.168\.1\.10 laptop", "The home router's list of leases: who has which address, and until when."),
    ("04-09", r"DHCPACK\(lan\) 192\.168\.1\.10", "The same four messages in the router's own log, for both computers."),
    ("04-10", r"bytes from 203\.0\.113\.10", "The ping works again."),
    # step 5: ports, loss, TCP
    ("05-01", r"^State", "Nothing listens on the server: the list is empty."),
    ("05-02", r"Flags \[R\.\]", "The laptop's SYN is answered at once by a reset (R)."),
    ("05-03", r"^curl: \(7\)", "It breaks. curl's own line does not say \"refused\"."),
    ("05-04", r"Connection refused", "curl -v does say it."),
    ("05-05", r"Connection refused", "So does nc."),
    ("05-06", r"^LISTEN .*:80 ", "The fix: a program listens on port 80."),
    ("05-07", r"^Served by: server", "The same curl gets the page."),
    ("05-08", r"^curl: \(7\)", "Another port on the same server is still closed."),
    ("05-09", r"^received 1000 of 1000 messages", "A whole cable: all 1,000 UDP messages arrive."),
    ("05-10", r"^sent 1000 messages", "The sender of that run."),
    ("05-11", r"loss 10%", "It breaks: the cable now loses one packet in ten, on the way out of the home router."),
    ("05-12", r"^received \d+ of 1000 messages", "UDP: what is lost stays lost, and nobody is told."),
    ("05-13", r"^sent 1000 messages", "The UDP sender saw nothing wrong."),
    ("05-14", r"^TcpRetransSegs", "The laptop's TCP counters before."),
    ("05-15", r"^received 1000 of 1000 messages", "TCP on the same cable: every message arrives, in order, the checksum equal."),
    ("05-16", r"^sent 1000 messages", "The TCP sender of that run."),
    ("05-17", r"^TcpRetransSegs", "The counters after: TCP sent the lost segments again."),
    ("05-18", r"^qdisc ", "The cable is whole again."),
    # step 6: DNS
    ("06-01", r"^curl: \(6\) Could not resolve host", "It breaks: the buyer types a name."),
    ("06-02", r"Temporary failure in name resolution", "ping says the same thing in other words."),
    ("06-03", r"status: REFUSED", "The home router is asked, and it has nobody to ask."),
    ("06-04", r"^203\.0\.113\.0/24 via 198\.18\.3\.2", "The network grew first: a provider between the home and the company."),
    ("06-05", r"^Served by: server", "By address the site still answers."),
    ("06-06", r"> 203\.0\.113\.2\.53: .*A\? tickets\.example\.com\.", "The provider's resolver asks its way down: the root, then \"com\", then the company's own name server."),
    ("06-07", r"^tickets\.example\.com\.\s+\d+\s+IN\s+A\s+203\.0\.113\.10", "The first answer, with the seconds it may be kept."),
    ("06-08", r"^0 packets captured", "The second question never reaches the resolver."),
    ("06-09", r"^tickets\.example\.com\.\s+\d+\s+IN\s+A\s+203\.0\.113\.10", "The second answer comes from the home router's memory: the seconds have gone down."),
    ("06-10", r"cached tickets\.example\.com is 203\.0\.113\.10", "The home router's log: forwarded the first time, cached the second."),
    ("06-11", r"Received \d+ bytes from 203\.0\.113\.2#53\(ns1\.example\.com\)", "dig +trace walks the same three steps from the laptop."),
    ("06-12", r"^com\.\s+\d+\s+IN\s+NS\s+com-dns\.example\.", "Asked directly, the root does not know the address: it names the server for \"com\"."),
    ("06-13", r"^example\.com\.\s+\d+\s+IN\s+NS\s+ns1\.example\.com\.", "The \"com\" server names the company's own server."),
    ("06-14", r"flags: qr aa", "The company's server answers with authority (aa)."),
    ("06-15", r"^Served by: server", "The fix: the same curl by name."),
    ("06-16", r"^PING tickets\.example\.com \(203\.0\.113\.10\)", "And the same ping by name."),
    # step 7: private addresses, NAT
    ("07-01", r"^198\.51\.100\.0/24 dev customers", "It breaks: provider A's routes have no line for 192.168.1.0/24, a private network."),
    ("07-02", r"ICMP net 192\.168\.1\.10 unreachable", "The server gets the ping and answers it. The answer dies at provider A, which says so to the server."),
    ("07-03", r"ICMP net 192\.168\.1\.10 unreachable", "The same three packets on provider A's card."),
    ("07-04", r"100% packet loss", "The laptop only sees silence."),
    ("07-05", r"^curl: \(28\)", "curl waits, then gives up."),
    ("07-06", r"masquerade", "The fix: one rule on the home router."),
    ("07-07", r"192\.168\.1\.10 > 203\.0\.113\.10: ICMP echo request", "Inside the home: the packet carries the laptop's private address."),
    ("07-08", r"198\.51\.100\.20 > 203\.0\.113\.10: ICMP echo request", "Outside: the same packet carries the home router's public address."),
    ("07-09", r"198\.51\.100\.20 > 203\.0\.113\.10: ICMP echo request", "The server only ever sees the public address."),
    ("07-10", r"bytes from 203\.0\.113\.10", "The ping is answered."),
    ("07-11", r"as this server sees it: 198\.51\.100\.20", "The page says which address the server saw."),
    ("07-12", r"src=192\.168\.1\.10 dst=203\.0\.113\.10 .*dst=198\.51\.100\.20", "The home router's table of connections: each line holds both versions, so the answer finds its way back."),
    ("07-13", r"^198\.51\.100\.20 - - ", "The server's log has the public address."),
    ("07-14", r"2001:db8:1::10/64", "IPv6 for one minute: the laptop gets an address of its own."),
    ("07-15", r"2001:db8:1::10 > 2001:db8:203::10: ICMP6, echo request", "The server sees the laptop's own address: no translation."),
    ("07-16", r"bytes from 2001:db8:203::10", "The IPv6 ping is answered."),
    ("07-17", r"^2001:db8:1::1 ", "IPv6 has a neighbor table too, in place of ARP."),
    ("07-18", r"^\s*\d+\s+2001:db8:203::10", "The IPv6 path, hop by hop."),
    # step 8: BGP
    ("08-01", r"Destination Net Unreachable", "It breaks: the company moved to provider B, and provider A has no route to it."),
    ("08-02", r"^198\.18\.0\.0/24 dev to-ispb", "Provider A's routes: only the networks it is plugged into."),
    ("08-03", r"^curl: \(7\)", "curl's line for the same break."),
    ("08-04", r"^198\.18\.0\.2\s+4\s+64501", "The fix: BGP. Provider A has two neighbors, each one up."),
    ("08-05", r"203\.0\.113\.0/24\s+198\.18\.0\.2.* 64501 i", "Provider A's BGP table: every network, the next hop, and the list of networks to cross (the path)."),
    ("08-06", r"^203\.0\.113\.0/24 .*via 198\.18\.0\.2 dev to-ispb proto bgp", "BGP wrote the line into the routing table."),
    ("08-07", r"198\.51\.100\.0/24\s+198\.18\.0\.1.* 64500 i", "Provider B's table."),
    ("08-08", r"203\.0\.113\.0/24\s+198\.18\.2\.2.* 64501 i", "Transit's table."),
    ("08-09", r"bytes from 203\.0\.113\.10", "The ping works."),
    ("08-10", r"^\s*5\s+203\.0\.113\.10", "The path: home router, provider A, provider B, the company's edge, the server."),
    ("08-11", r"^Served by: server", "The site answers."),
    ("08-12", r"^\[\d+\.\d+\] From 198\.51\.100\.1", "Provider B takes its announcement away while the laptop pings five times a second: the first error."),
    ("08-13", r"^\d{10}\.\d{9}$", "The command that takes the announcement away, with the time before and after it."),
    ("08-14", r"^Displayed\s+2 routes", "Provider A's BGP table without the company's network."),
    ("08-15", r"^192\.0\.2\.0/24 .*proto bgp", "Its routing table without it."),
    ("08-16", r"Destination Net Unreachable", "The same error as before the fix."),
    ("08-17", r"^curl: \(7\)", "The site is gone for the buyer."),
    ("08-18", r"^Displayed\s+2 routes", "Transit lost the network too: one announcement, gone everywhere."),
    ("08-19", r"bytes from 203\.0\.113\.10", "Provider B announces again: the first answer."),
    ("08-20", r"^\d{10}\.\d{9}$", "The command that announces again, with the time before and after it."),
    ("08-21", r"^\s*3\s+198\.18\.0\.2", "The path before the cut: straight from provider A to provider B."),
    ("08-22", r"ttl=59", "The cable between the two providers is cut: the first answer by the other way, one router more (ttl 59, not 60)."),
    ("08-23", r"^\d{10}\.\d{9}$", "The cut, with the time before and after it."),
    ("08-24", r"^198\.18\.0\.2\s+4\s+64501", "Provider A's neighbors after the cut: provider B is not up."),
    ("08-25", r"203\.0\.113\.0/24\s+198\.18\.1\.2.* 64502 64501 i", "The table after the cut: the company's network through transit, a longer path."),
    ("08-26", r"^\s*3\s+198\.18\.1\.2", "The path after the cut: one hop more, through transit."),
    ("08-27", r"^Served by: server", "The site still answers."),
    ("08-28", r"^\d{10}\.\d{9}$", "The cable is mended, with the time before and after it."),
    ("08-29", r"^198\.18\.0\.2\s+4\s+64501", "Provider B is a neighbor again (the first line is the time of this capture)."),
    ("08-30", r"^\s*3\s+198\.18\.0\.2", "The path is the short one again."),
    ("08-31", r"icmp_ratelimit = ", "Why a fast ping gets so few errors: a Linux router limits how often it sends them."),
    # step 9: TLS
    ("09-01", r"password=friday-seat-42", "It breaks: provider A reads the login as it passes."),
    ("09-02", r"^Welcome back, buyer@example\.com\.", "The login the buyer sent, over plain HTTP."),
    ("09-03", r"^issuer=", "The fix, part 1: a certificate for the site's name, signed by the lab's authority."),
    ("09-04", r"^issuer=", "The authority signed its own certificate: subject and issuer are the same."),
    ("09-05", r"^LISTEN .*:443 ", "The server listens on 443 with TLS, and no longer on 80."),
    ("09-06", r"^curl: \(60\)", "A second break: the laptop does not know the authority, so it trusts nothing it signed."),
    ("09-07", r"no request:", "The server's side of that: the laptop hung up during the handshake."),
    ("09-08", r"^curl: \(7\)", "Port 80 is closed now."),
    ("09-09", r"^Served by: server", "The fix, part 2: the laptop trusts the authority, and the same curl works."),
    ("09-10", r"SSL connection using TLSv1\.3", "The handshake step by step, then the certificate's subject and issuer."),
    ("09-11", r"tickets\.example\.com", "Provider A captures the same login again. The one readable thing is the site's name in the first packet.", PART),
    ("09-12", r"^Welcome back, buyer@example\.com\.", "The login the buyer sent, over HTTPS."),
    ("09-13", r"^Verification: OK", "openssl's short report of the same handshake."),
    # step 10: firewall
    ("10-01", r"^LISTEN .*0\.0\.0\.0:5432 ", "The database listens on every address of a machine on the public network."),
    ("10-02", r"dana\.whitfield@example\.com", "It breaks: a stranger on another network reads the orders, with no password."),
    ("10-03", r"Connection refused", "Before the firewall, a closed port on that machine answers at once: refused."),
    ("10-04", r"policy drop", "The fix: the edge router drops what comes in from outside, but for the site and the name server."),
    ("10-05", r"tcp_syn_retries = ", "How many times this Linux tries to open a connection."),
    ("10-06", r"^\d+ packets captured", "The stranger's SYN arrives at the edge again and again. The time at the start of each line is the gap since the line before."),
    ("10-07", r"^0 packets captured", "The database's card sees none of them."),
    ("10-08", r"Connection timed out", "The stranger's error now: no answer at all, so it waits and gives up (the line \"real\" is how long)."),
    ("10-09", r"timed out", "nc, told to wait 5 seconds."),
    ("10-10", r"^curl: \(28\)", "curl, told to wait 5 seconds."),
    ("10-11", r"as this server sees it: 192\.0\.2\.66", "The site still answers the stranger: port 443 is open."),
    ("10-12", r"^Served by: server", "And it still answers the buyer."),
    ("10-13", r"100% packet loss", "Ping is dropped too: no answer and no error."),
    ("10-14", r"counter packets \d+ bytes \d+", "The firewall counted what it dropped."),
    ("10-15", r"^\s*3\s*$", "A machine inside the company still reads the database."),
    # step 11: load balancer
    ("11-01", r"^Served by: server", "One buyer, one server: fine."),
    ("11-02", r"^Non-2xx responses:", "It breaks: 240 buyers at a time on one server. Requests that got an error, out of 6,000."),
    ("11-03", r'"GET / HTTP/1\.0" 503', "The server's log: the count of 200 lines, the count of 503 lines, and one of them."),
    ("11-04", r"^apps,app1,\d+,UP,L7OK", "The fix: a load balancer and two servers. Its table: both up, checked every second."),
    ("11-05", r"^Served by: app2", "Four requests: the two servers take turns."),
    ("11-06", r"^The balancer says it forwards for: 198\.51\.100\.20", "The app server sees the balancer's address; the buyer's address comes in a header."),
    ("11-07", r"^LISTEN .*203\.0\.113\.10:443 ", "The balancer holds the site's address and port 443. TLS ends here."),
    ("11-08", r"^LISTEN .*10\.0\.1\.11:8080 ", "An app server listens on the private network only."),
    ("11-09", r"^Failed requests:", "The same load on two servers."),
    ("11-10", r"^apps,BACKEND,", "The balancer's counters after that run: requests per server, errors, retries."),
    ("11-11", r"^Failed requests:", "100 buyers at a time while one of the two servers is killed."),
    ("11-12", r"^\d\d:\d\d:\d\d\.\d+$", "The kill, with the time before and after it."),
    ("11-13", r"^apps,app1,\d+,DOWN", "The balancer's table: app1 is down."),
    ("11-14", r"^apps,BACKEND,", "Its counters: connection errors, tries again (wretr) and requests moved to the other server (wredis)."),
    ("11-15", r"^\d+ apps \d+ app1 10\.0\.1\.11 0 ", "show servers state: app1's state is 0 (stopped), app2's is 2 (running)."),
    ("11-16", r"^Served by: app2", "Every request now goes to the server that is left."),
    ("11-17", r"^apps,app1,\d+,UP,L7OK", "app1 is started again, and the balancer takes it back by itself."),
    # step 12: the whole trip
    ("12-01", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 1, the laptop's card: to the home router's MAC, ttl 64."),
    ("12-02", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 2, the home router's inside card: the same frame."),
    ("12-03", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 3, its outside card: new MACs, ttl one less, and (next line) a new source address."),
    ("12-04", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 4, provider A, toward provider B."),
    ("12-05", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 5, provider B, toward the company."),
    ("12-06", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 6, the edge router's public side."),
    ("12-07", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 7, the load balancer's outside card: the same frame as at stop 6."),
    ("12-08", r"x-forwarded-for: 198\.51\.100\.20", "Stop 8, the load balancer's inside card: a new connection of its own, in plain HTTP, with the buyer's address in a header (and its health checks)."),
    ("12-09", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 9, app1's card: the balancer's health checks, and the request if this server got it."),
    ("12-10", r"ethertype IPv4 \(0x0800\).*ttl \d+", "Stop 9, app2's card: the same for the other server."),
    ("12-11", r"^Served by: app\d", "The one request all of those captures followed."),
    ("12-12", r"^home router, outside", "ONE table from those captures: the first packet of the request at every stop."),
    ("12-13", r"^home router, inside", "The first packet of the answer on its way back, from the same captures."),
    ("12-14", r"^\s*5\s+\* \* \*", "traceroute: four routers answer, then the firewall drops the probes."),
    ("12-15", r"^\s*5\s+203\.0\.113\.10", "traceroute over TCP to port 443, the one open door: all five hops."),
    ("12-20", r"^00:00:5e:00:53:01 dev port1", "The card. Behind \"no cable\": the switch's table."),
    ("12-21", r"^default via 192\.168\.1\.1", "Behind \"Network is unreachable\": the routing table."),
    ("12-22", r"^192\.168\.1\.1 dev eth0 lladdr", "Behind \"Destination Host Unreachable\": the neighbor table."),
    ("12-23", r"192\.168\.1\.10 laptop", "Behind \"no settings\": the leases."),
    ("12-24", r"^LISTEN .*203\.0\.113\.10:443 ", "Behind \"Connection refused\": the list of listening ports."),
    ("12-25", r"^tickets\.example\.com\.\s+\d+\s+IN\s+A\s+203\.0\.113\.10", "Behind \"Could not resolve host\": the DNS answer."),
    ("12-26", r"src=192\.168\.1\.10 ", "Behind a ping with no answer: the home router's table of connections."),
    ("12-27", r"203\.0\.113\.0/24\s+198\.18\.0\.2.* 64501 i", "Behind \"Destination Net Unreachable\": the BGP table."),
    ("12-28", r"^203\.0\.113\.0/24 .*proto bgp", "And the route BGP wrote."),
    ("12-29", r"^Verification: OK", "Behind curl's error 60: the certificate check."),
    ("12-30", r"policy drop", "Behind \"timed out\": the firewall's rules."),
    ("12-31", r"^apps,app1,\d+,UP,L7OK", "Behind \"503\": the balancer's list of servers."),
]


def path_of(folder, prefix):
    found = sorted(glob.glob(os.path.join(folder, prefix + "-*.txt")))
    if len(found) != 1:
        sys.exit(f"evidence_table.py: {len(found)} files start with {prefix}-")
    return found[0]


def body_of(folder, prefix):
    """A capture's lines: the command, and what it printed (without the [exit N] line)."""
    lines = open(path_of(folder, prefix), errors="replace").read().splitlines()
    return lines[0][2:], [l for l in lines[1:] if not re.match(r"^\[exit \d+\]$", l)]


def cell(text):
    return "`" + text.replace("|", "\\|") + "`"


def table(folder):
    rows, wrong = [], []
    for prefix, pattern, shows, *how in SPEC:
        command, lines = body_of(folder, prefix)
        if pattern is EMPTY:
            quote = "(prints nothing)" if not any(l.strip() for l in lines) else None
        else:
            hit = next((m for m in (re.search(pattern, l) for l in lines) if m), None)
            if hit is None:
                quote = None
            elif how == [PART]:
                quote = cell("…" + hit.group(0) + "…")
            else:
                line = hit.string.strip()
                quote = cell(line if len(line) <= 200 else line[:200] + "…")
        if quote is None:
            wrong.append(prefix)
            continue
        name = os.path.basename(path_of(folder, prefix))
        rows.append(f"| `{name}` | {int(prefix[:2])} | {cell(command)} | {quote} | {shows} |")
    listed = {p for p, *_ in SPEC}
    for f in sorted(glob.glob(os.path.join(folder, "[0-9][0-9]-[0-9][0-9]-*.txt"))):
        if os.path.basename(f)[:5] not in listed:
            wrong.append(os.path.basename(f) + " (not in the table)")
    if wrong:
        sys.exit("evidence_table.py: the line that matters is not in: " + ", ".join(wrong))
    print("| file | step | the command | the line that matters | what it shows |")
    print("|---|---|---|---|---|")
    print("\n".join(rows))


# ---- the numbers, read from the captures

def grab(folder, prefix, pattern, default=None):
    _, lines = body_of(folder, prefix)
    for l in lines:
        m = re.search(pattern, l)
        if m:
            return m.group(1)
    return default


def stamps(folder, prefix, pattern):
    """The [seconds] stamps of ping -D lines that match."""
    _, lines = body_of(folder, prefix)
    return [float(m.group(1)) for m in (re.search(r"^\[(\d+\.\d+)\] .*" + pattern, l) for l in lines) if m]


def clock(folder, prefix, which=0):
    _, lines = body_of(folder, prefix)
    return [float(l) for l in lines if re.match(r"^\d{10}\.\d{9}$", l)][which]


def load(folder, prefix):
    g = lambda pattern, default="0": grab(folder, prefix, pattern, default)
    done, bad = int(g(r"^Complete requests:\s+(\d+)")), int(g(r"^Non-2xx responses:\s+(\d+)"))
    seconds = float(g(r"^Time taken for tests:\s+([\d.]+)"))
    return (f"{done} requests in {seconds:.1f} s; {bad} got an error (Non-2xx), {done - bad} got the page: "
            f"{(done - bad) / seconds:.0f} pages a second; ab's own \"Requests per second\" {g(r'^Requests per second:\s+([\d.]+)')} "
            f"counts the errors too; half within {g(r'^\s+50%\s+(\d+)')} ms, 99% within {g(r'^\s+99%\s+(\d+)')} ms, "
            f"the slowest {g(r'^\s+100%\s+(\d+)')} ms")


def numbers(folder):
    def udp():
        return (f"Step 5, UDP on the cable that loses 10%: {grab(folder, '05-12', r'^(received \d+ of 1000 messages)')}; "
                f"{grab(folder, '05-12', r'^never arrived: (\d+)')} never arrived.")

    def tcp():
        return (f"Step 5, TCP on the same cable: {grab(folder, '05-15', r'^(received \d+ of 1000 messages)')}; "
                f"TcpRetransSegs went from {grab(folder, '05-14', r'^TcpRetransSegs\s+(\d+)')} "
                f"to {grab(folder, '05-17', r'^TcpRetransSegs\s+(\d+)')}.")

    def kept():
        return (f"Step 6, the seconds the answer may be kept: {grab(folder, '06-07', r'^tickets\.example\.com\.\s+(\d+)')} "
                f"on the first answer, {grab(folder, '06-09', r'^tickets\.example\.com\.\s+(\d+)')} on the second.")

    def gone():
        first = stamps(folder, "08-12", "From ")[0] - clock(folder, "08-13")
        return (f"Step 8, the announcement taken away: the first error came {first:.2f} s after the command started "
                f"({grab(folder, '08-12', r'^(\d+ packets transmitted.*)$')}).")

    def back():
        first = stamps(folder, "08-19", "bytes from")[0] - clock(folder, "08-20")
        return f"Step 8, announced again: the first answer came {first:.2f} s after the command started."

    def cut():
        first = stamps(folder, "08-22", r"ttl=59")[0] - clock(folder, "08-23")
        return (f"Step 8, the cable cut: the first answer by the other way came {first:.2f} s after the cut "
                f"({grab(folder, '08-22', r'^(\d+ packets transmitted.*)$')}).")

    def mended():
        return (f"Step 8, the cable mended: provider B was a neighbor again and the short path was back at most "
                f"{clock(folder, '08-29') - clock(folder, '08-28'):.1f} s later (the time of the next capture).")

    def tries():
        _, lines = body_of(folder, "10-06")
        gaps = [m.group(1) for m in (re.match(r"^ (\d\d:\d\d:\d\d\.\d+) IP ", l) for l in lines) if m]
        secs = [int(g[:2]) * 3600 + int(g[3:5]) * 60 + float(g[6:]) for g in gaps]
        return (f"Step 10, the stranger's SYN at the edge: {len(secs)} times; the gaps in seconds: "
                f"{', '.join(f'{s:.1f}' for s in secs[1:])}. psql gave up after {grab(folder, '10-08', r'^real\s+(\S+)')}.")

    def dropped():
        return f"Step 10, the firewall's count of what it dropped: {grab(folder, '10-14', r'counter (packets \d+ bytes \d+)')}."

    def one():
        return f"Step 11, one server, 240 at a time: {load(folder, '11-02')}."

    def two():
        return f"Step 11, two servers behind the balancer, the same load: {load(folder, '11-09')}."

    def dies():
        return f"Step 11, 100 at a time while one server is killed: {load(folder, '11-11')}."

    for number in (udp, tcp, kept, gone, back, cut, mended, tries, dropped, one, two, dies):
        try:
            print("- " + number())
        except (IndexError, TypeError, ValueError) as error:      # say so, never guess
            print(f"- ({number.__name__}: not in the captures as expected: {error})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    table(sys.argv[1])
    print()
    numbers(sys.argv[1])
