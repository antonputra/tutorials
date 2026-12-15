#!/usr/bin/env python3
"""Wait for Ethernet frames of our experiment's type and print what each one says.

    recv_frame.py <card> [how many frames, default 1] [seconds to wait, default 10]
"""
import socket
import sys

EXPERIMENT = 0x88B5

card_name = sys.argv[1]
count = int(sys.argv[2]) if len(sys.argv) > 2 else 1
wait = float(sys.argv[3]) if len(sys.argv) > 3 else 10

card = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(EXPERIMENT))
card.bind((card_name, 0))
card.settimeout(wait)
print(f"waiting on {card_name} for {count} frame(s) of type 0x{EXPERIMENT:04x}", flush=True)

seen = 0
while seen < count:
    try:
        frame, about = card.recvfrom(2048)
    except socket.timeout:
        print(f"nothing more arrived in {wait:g} seconds")
        break
    if about[2] == socket.PACKET_OUTGOING:          # a frame this card sent itself
        continue
    seen += 1
    destination, source, kind = frame[0:6], frame[6:12], frame[12:14]
    text = frame[14:].rstrip(b"\x00").decode(errors="replace")
    print(f"a frame for {destination.hex(':')} from {source.hex(':')}, type 0x{kind.hex()}: {text!r}", flush=True)
