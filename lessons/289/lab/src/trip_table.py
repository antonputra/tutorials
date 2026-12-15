#!/usr/bin/env python3
"""One table from the tcpdump captures of step 12: the same connection at every stop.

    trip_table.py <folder with the captures 12-01-... to 12-10-...>     the request, going
    trip_table.py --answer <folder>                                     the answer, coming back

Each capture was made with "tcpdump -e -n -v". Up to the load balancer it holds the first
packet of the connection (the SYN) and the first packet of the answer (SYN and ACK).
Behind the load balancer it holds the packets to port 8080, with their text.
"""
import glob
import os
import re
import sys

STOPS = [                                   # capture, the machine, its card
    ("12-01", "laptop", "eth0"),
    ("12-02", "home router, inside", "lan"),
    ("12-03", "home router, outside", "wan"),
    ("12-04", "provider A, toward provider B", "to-ispb"),
    ("12-05", "provider B, toward the company", "to-edge"),
    ("12-06", "edge router, public side", "public"),
    ("12-07", "load balancer, outside", "eth0"),
    ("12-08", "load balancer, inside", "eth1"),
    ("12-09", "app1", "eth0"),
    ("12-10", "app2", "eth0"),
]
START = re.compile(r"^\d\d:\d\d:\d\d\.\d{6} ")
HEAD = re.compile(r"^(\S+) (\S+) > (\S+), ethertype IPv4 .*?ttl (\d+),")
ADDR = re.compile(r"^\s+(\d+\.\d+\.\d+\.\d+)\.(\d+) > (\d+\.\d+\.\d+\.\d+)\.(\d+): Flags \[([^\]]+)\]")


def packets(path):
    """Every packet of a capture: its header fields and the text it carried."""
    found, lines = [], []
    for line in open(path, errors="replace").read().splitlines() + ["00:00:00.000000 end"]:
        if START.match(line) and lines:
            head, addr = HEAD.match(lines[0]), ADDR.match(lines[1]) if len(lines) > 1 else None
            if head and addr:
                found.append(dict(time=head[1], src_mac=head[2], dst_mac=head[3], ttl=head[4],
                                  src=f"{addr[1]}:{addr[2]}", dst=f"{addr[3]}:{addr[4]}",
                                  port=addr[2], flags=addr[5], text="\n".join(lines[2:])))
            lines = []
        if START.match(line) or lines:
            lines.append(line)
    return found


answer = "--answer" in sys.argv
folder = [a for a in sys.argv[1:] if a != "--answer"][0]
rows = []
for prefix, where, card in (reversed(STOPS[:7]) if answer else STOPS):
    seen = packets(glob.glob(os.path.join(folder, prefix + "-*.txt"))[0])
    if answer:                              # the first packet back: SYN and ACK
        chosen = [p for p in seen if p["flags"] == "S."][:1]
    elif prefix < "12-08":                  # the first packet out: SYN
        chosen = [p for p in seen if p["flags"] == "S"][:1]
    else:                                   # behind the balancer: the connection with our request
        ours = {p["port"] for p in seen if "GET / HTTP" in p["text"]}
        chosen = [p for p in seen if p["port"] in ours and p["flags"] == "S"][:1]
    for p in chosen:
        rows.append((where, card, p["src_mac"], p["dst_mac"], p["src"], p["dst"], p["ttl"], p["time"]))

titles = ("stop", "card", "from MAC", "to MAC", "from IP:port", "to IP:port", "TTL", "time")
widths = [max(len(str(r[i])) for r in rows + [titles]) for i in range(len(titles))]
for r in [titles] + rows:
    print("  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip())
