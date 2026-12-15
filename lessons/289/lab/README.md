# The networking lab: a small internet on one machine

This is the lab behind the video "Networking Explained: From One Cable to the Internet".
It starts with two computers and one cable, and it ends with a buyer's laptop at home in
Austin, Texas, asking tickets.example.com for a page from the ticket seller's servers in
Northern Virginia. On the way it breaks ten times, and each break adds one part.

Everything runs on one Linux machine. Every "computer", "switch" and "router" is a Linux
network namespace, every cable is a veth pair, and a switch is a bridge. The programs are
the real ones: dnsmasq, BIND, nftables, FRRouting, OpenSSL, PostgreSQL, HAProxy.

The steps, one mission per step, are on the lab's page: https://antonputra.com/labs/networking/

## What you need

**Docker with Compose**: Docker Desktop on a Mac or Windows, or Docker Engine on Linux. The image
is about 455 MB. The container runs privileged, because the lab makes network namespaces, and
with no network of its own: nothing leaves the machine. With no Docker on your computer, put
Docker in a fresh Ubuntu 26.04 virtual machine (`sudo apt-get install -y docker.io
docker-compose-v2 git`) and run it there; the lab's page shows how.

```
docker compose up -d --build
docker compose exec netlab bash
```

Every command below runs in that shell. `docker compose down --rmi local` removes it all.

The packages, as the [Dockerfile](Dockerfile) installs them:

```
iproute2 iputils-ping tcpdump traceroute procps python3 curl ca-certificates openssl
dnsmasq-base udhcpc bind9 bind9-dnsutils nftables conntrack frr haproxy apache2-utils
socat netcat-openbsd postgresql postgresql-client
```

## All of it from nothing, with one command

On the computer that has Docker:

```
./run.sh
```

It builds the image `netlab:2026-12-13` when it is missing, starts one container named
`netlab` with this folder at `/lab`, and runs [captures.sh](captures.sh) in it: the twelve
steps built and broken in order, every command the video shows kept in a file. The pass
takes about five minutes, and more than two of them are step 10 waiting for a connection
to time out. The captures go to `out/evidence-<date and time>/`, or to the folder you name:
`./run.sh <an empty folder>`. A capture is never written over.

The container keeps running, with the finished small internet in it:

```
docker exec -it netlab bash        # look around
docker rm -f netlab                # remove it
```

## The commands, inside the container


| command | what it does |
|---|---|
| `./up.sh` | Removes what the lab made, then builds the finished small internet (about 10 seconds). |
| `./up.sh 3` | The same, as it stands after step 3. |
| `steps/04-dhcp.sh break` | One phase of one step. Each step's script lists its phases at its top; with no phase it runs the ones that make the step whole. |
| `./down.sh` | Removes everything the lab made: namespaces, programs, files. |
| `./cap.sh 99-01-my-own.txt 'ip netns exec laptop ip route'` | Runs one command and keeps what it prints in the evidence folder: `$ command` on line 1, the output, then `[exit N]`. It never writes over a file. |
| `EVIDENCE=<an empty folder> ./captures.sh` | The whole pass, from nothing to the last capture (by default into `out/evidence-<date and time>`). `FROM=6 TO=7` makes a trial of two steps. |
| `python3 src/evidence_table.py <folder>` | The table of the evidence folder's README, made from the captures. |

A command "on the laptop" is `ip netns exec laptop <command>`.

## The twelve steps

| step | script, and its phases in order | what breaks: the line on screen | what the fix adds |
|---|---|---|---|
| 1 | `01-one-cable.sh`: build | Nothing yet. Two computers, one cable, no IP address: an Ethernet frame built by hand arrives by MAC address alone. | |
| 2 | `02-switch.sh`: break, fix | The desktop's card says `NO-CARRIER`. Its frame is sent with no error and arrives nowhere. | A switch with three ports. Its table fills one frame at a time; the first frame goes out of every port. |
| 3 | `03-router.sh`: break, fix | `ping: connect: Network is unreachable` | A router and a default route. ARP finds the router's MAC. Also on screen: `Destination Host Unreachable`. |
| 4 | `04-dhcp.sh`: break, dnsmasq, laptop, desktop | A new computer has no address, so again `ping: connect: Network is unreachable` | DHCP on the home router: Discover, Offer, Request, ACK. |
| 5 | `05-ports-and-loss.sh`: web; then loss-on, loss-off | `curl: (7) Failed to connect to 203.0.113.10 port 80 after 0 ms: Could not connect to server` | A program that listens on a port. Then a cable that loses one packet in ten: UDP loses messages, TCP sends them again. |
| 6 | `06-dns.sh`: network, dns | `curl: (6) Could not resolve host: tickets.example.com` | A provider between the home and the company, a root server, a "com" server, the company's own name server, and the provider's resolver. |
| 7 | `07-nat.sh`: break, fix; then ipv6-on, ipv6-off | The ping gets no answer: `100% packet loss`. The answer dies at the provider. | NAT on the home router. One minute of IPv6 shows the other way. |
| 8 | `08-bgp.sh`: break, fix; then withdraw, announce, cut, mend | `From 198.51.100.1 icmp_seq=1 Destination Net Unreachable` | BGP between provider A, provider B and a transit network. An announcement is taken away and put back; a cable is cut and the traffic finds the other way. |
| 9 | `09-tls.sh`: ca, https, trust | Provider A reads `password=friday-seat-42` as it passes. Then `curl: (60) SSL certificate OpenSSL verify result: unable to get local issuer certificate (20)` | A certificate authority, a certificate, TLS 1.3 on port 443, and the authority in the laptop's list of trusted ones. |
| 10 | `10-firewall.sh`: break, fix | A stranger reads the orders from the database. | A firewall on the company's edge router. The stranger's error is now `Connection timed out`. |
| 11 | `11-load-balancer.sh`: break, fix; then stop-app1, start-app1 | One server and 240 buyers at a time: ab counts the `Non-2xx responses` (503). | A load balancer, two app servers on a private network, TLS at the balancer. One server is killed during a run. |
| 12 | `12-whole-trip.sh`: check | Nothing. One request followed at every stop, in one table. | |

In an error line the milliseconds differ from run to run. Take every line from the captures.

## The finished small internet

```
 HOME, Austin                      PROVIDER A, AS 64500               TRANSIT, AS 64502
 192.168.1.0/24                    198.51.100.0/24                    192.0.2.0/24

 laptop  .10 --+                   resolver .8  --+                   root-dns .10 --+
 desktop .11 --+-- switch          buyers   .30 --+                   com-dns  .20 --+
                     |                            |                   stranger .66 --+
                   home ------------------------ ispa -- 198.18.1.0/24 ----------- transit
          lan .1        wan 198.51.100.20     .1   |                                 |
          DHCP, DNS, NAT                           | 198.18.0.0/24                   | 198.18.2.0/24
                                                   |                                 |
                                                 ispb -------------------------------+
                                   PROVIDER B, AS 64501
                                   announces 203.0.113.0/24
                                                   |
                                                   | 198.18.3.0/24
 THE COMPANY, Northern Virginia                    |
                                                 edge   the firewall
 public  203.0.113.0/24, edge .1:    lb .10 (tickets.example.com)   ns1 .2   db .20
 private 10.0.1.0/24,    edge .1:    lb .10   app1 .11   app2 .12
```

| namespace | what it is | address | MAC, last byte |
|---|---|---|---|
| `laptop` | the buyer's laptop | 192.168.1.10, from DHCP | 01 |
| `desktop` | a second computer at home | 192.168.1.11, from DHCP | 02 |
| `switch` | the home switch: a bridge with three ports | none | a0, ports a1 to a3 |
| `home` | the home router: DHCP, DNS forwarder, NAT | lan 192.168.1.1, wan 198.51.100.20 | 11, 12 |
| `ispa` | provider A's router, AS 64500 | 198.51.100.1 | 21 to 24 |
| `resolver` | provider A's recursive resolver | 198.51.100.8 | 25 |
| `buyers` | where step 11's load comes from | 198.51.100.30 | 81 |
| `ispb` | provider B's router, AS 64501 | 198.18.0.2, 198.18.2.2, 198.18.3.1 | 31 to 33 |
| `transit` | the transit network's router, AS 64502 | 192.0.2.1 | 41 to 43 |
| `root-dns` | the root name server of the lab | 192.0.2.10 | 45 |
| `com-dns` | the name server for "com" | 192.0.2.20 | 46 |
| `stranger` | somebody else's computer | 192.0.2.66 | 47 |
| `edge` | the company's edge router and firewall | uplink 198.18.3.2, public 203.0.113.1, private 10.0.1.1 | 51 to 53 |
| `ns1` | the company's own name server | 203.0.113.2 | 55 |
| `db` | the database (PostgreSQL) | 203.0.113.20 | 56 |
| `lb` | the load balancer (HAProxy); holds the site's address | 203.0.113.10 and 10.0.1.10 | 61, 62 |
| `app1`, `app2` | the two app servers | 10.0.1.11, 10.0.1.12 | 71, 72 |
| `server` | the one server of steps 1 to 10; step 11 retires it | 203.0.113.10 | 03 |

Every address is from a range kept for examples: 192.0.2.0/24, 198.51.100.0/24 and
203.0.113.0/24 stand for public addresses, 198.18.0.0/15 for the links between routers,
2001:db8::/32 for IPv6. The MAC addresses are 00:00:5e:00:53:xx, and the networks are
AS 64500 to 64502. No real company's or server's name or address is in the lab.

## The files

| file | what it is |
|---|---|
| `Dockerfile` | Ubuntu 26.04 and the packages. |
| `run.sh` | From the computer with Docker: the image, the container, the whole pass. |
| `up.sh`, `down.sh` | Build the small internet up to a step; remove it. |
| `steps/` | One script per step, with phases: the break, then the fix. |
| `captures.sh`, `cap.sh` | The whole pass, and the one way a capture is written. |
| `lib.sh` | What the scripts share: a namespace, a cable, a switch, a program started in a namespace. |
| `conf/` | The config of every program, one folder per machine. |
| `src/` | Small programs, Python's standard library only: `send_frame.py` and `recv_frame.py` (step 1), `numbered.py` (step 5), `site.py` (the ticket seller's web program, with a real limit), `dhcp-client.sh` (what the laptop does with a DHCP answer), `trip_table.py` (step 12's table), `evidence_table.py`. |
| `out/` | Made by a run and not kept in Git: logs in `out/logs/`, the lab's keys and certificates in `out/tls/`. |

## Things to know before you change it

- **A new namespace starts the same way everywhere.** `mkns` in `lib.sh` turns IPv6 off and
  forwarding off in every namespace it makes, because Docker Desktop's kernel starts a new
  namespace with forwarding on. A router gets forwarding from `routing_on`. Step 7 turns
  IPv6 on for one minute, on the machines on the laptop's path only.
- **Docker Desktop puts nine tunnel devices in every namespace** (`tunl0`, `gre0`, `sit0`
  and others) and they cannot be removed. So the captures ask for what they show:
  `ip -br link show type veth`, `ip -br addr show dev eth0`. A plain `ip link` on a
  virtual machine does not have them.
- **`/lab`.** The configs name their files as `/lab/conf/...`. When `/lab` does not exist,
  `lib.sh` makes it a link to this folder.
- **Step 6 cheats on purpose.** It gives provider A a route to the home's private network,
  so the laptop's address can cross the provider. No real provider has that route. Step 7
  removes it, and that is step 7's break.
- **The cable of step 5 loses packets one way only**: out of the home router, toward the server.
- **The database trusts everybody**: `conf/db/pg_hba.conf` lets any address in as any user
  with no password. That is the story's mistake, not a setting to copy.
- **The laptop's trust is the machine's.** All namespaces share one file system, so step 9
  adds the lab's authority to the machine's own list
  (`/usr/local/share/ca-certificates/small-internet-lab.crt`). `down.sh` takes it out.
- **The keys are the lab's only.** Each run makes a new authority and a new certificate in
  `out/tls/`, good for 30 days. The login's password is made up.
- **A program's log** is `out/logs/<name>.log`; its process id is `/run/netlab/<name>.pid`.

## Docker on Linux, and AppArmor

Ubuntu's AppArmor profile for bgpd lets it write only in `/run/frr`, not in one router's folder
among several (`-N ispa`: `/run/frr/ispa`). On a Linux machine with AppArmor, that profile applies
to the bgpd in the container too, and stops it. So step 8 runs a copy of bgpd from
`/usr/local/lib/netlab/bgpd`, a path the profile doesn't name. Docker Desktop's Linux has no
AppArmor. Straight on Ubuntu, with no container, the profiles for named and bgpd refuse the
lab's files, so the lab runs in its container there too.

## What is left to do

1. **The database still sits on the company's public network.** Only the firewall protects
   it. Moving it to the private network, next to the app servers, is the next part.
2. **The times of step 8 are a lab's**: three routers on one machine, three networks in the
   table. They show the order of things, not how long the real internet takes.
3. **IPv6 is one minute of step 7**, with addresses set by hand. The rest of the lab is IPv4.
