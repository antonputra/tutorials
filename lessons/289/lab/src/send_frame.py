#!/usr/bin/env python3
"""Send one Ethernet frame by hand: no IP address, no library, only a network card.

    send_frame.py <card> <destination MAC> "<text>"
"""
import socket
import sys

EXPERIMENT = 0x88B5  # the frame type the IEEE keeps free for local experiments

card_name, destination, text = sys.argv[1], sys.argv[2], sys.argv[3]

card = socket.socket(socket.AF_PACKET, socket.SOCK_RAW)
card.bind((card_name, 0))
source = card.getsockname()[4]                      # this card's own MAC address, 6 bytes

frame = (
    bytes.fromhex(destination.replace(":", ""))     # 6 bytes: the card this frame is for
    + source                                        # 6 bytes: the card it comes from
    + EXPERIMENT.to_bytes(2, "big")                 # 2 bytes: what kind of data follows
    + text.encode().ljust(46, b"\x00")              # the data, at least 46 bytes
)
card.send(frame)
print(f"sent {len(frame)} bytes from {source.hex(':')} to {destination}: {text!r}")
